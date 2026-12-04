"""The module's one entry point: filter_text(text) -> FilterResult.

1. regex rules mask structured identifiers on the original text (nothing sensitive reaches Apertus);
2. Apertus lists what is left (names, addresses, health details) on the already-masked text;
3. the code keeps only findings that are really in the text and not on the allowlist, and replaces them.

Fails closed: if Apertus is missing or fails, the regex-masked text is returned with llm_checked=False.
The raw text and the removed values are never logged and never returned.
"""

import logging
import re
from collections import Counter
from functools import lru_cache

from .allowlist import is_protected
from .config import llm_settings
from .llm_detector import ApertusDetector, Detector
from .models import Entity, FilterResult
from .regex_rules import find_spans

log = logging.getLogger("privacy_filter")

_PLACEHOLDER = re.compile(r"\[[A-Z_]+_\d+\]")
_TITLES = {"dr", "dr.", "prof", "prof.", "herr", "frau", "monsieur", "madame", "mme", "m.", "signor", "signora"}

Span = tuple[int, int, str]  # start, end, type


class _Placeholders:
    """The same value gets the same placeholder within one text: "[NAME_1] ... [NAME_1]"."""

    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str], str] = {}
        self._counts: Counter[str] = Counter()

    @staticmethod
    def _key(type_: str, value: str) -> tuple[str, str]:
        return type_, re.sub(r"[\s.\-/'’]", "", value).lower()

    def get(self, type_: str, value: str) -> str:
        key = self._key(type_, value)
        if key not in self._by_key:
            self._counts[type_] += 1
            self._by_key[key] = f"[{type_}_{self._counts[type_]}]"
        return self._by_key[key]

    def alias(self, type_: str, part: str, full: str) -> None:
        """Let a part of a name ("Brunner") share the placeholder of the full name ("Lea Brunner")."""
        self._by_key.setdefault(self._key(type_, part), self.get(type_, full))


def _replace(text: str, spans: list[Span], ph: _Placeholders, source: str, entities: list[Entity]) -> str:
    out, pos = [], 0
    known = {e.placeholder for e in entities}
    for start, end, type_ in sorted(spans):
        placeholder = ph.get(type_, text[start:end])
        out += [text[pos:start], placeholder]
        pos = end
        if placeholder not in known:
            known.add(placeholder)
            entities.append(Entity(type=type_, placeholder=placeholder, source=source))  # type: ignore[arg-type]
    out.append(text[pos:])
    return "".join(out)


def _occurrences(text: str, value: str) -> list[tuple[int, int]]:
    """Where `value` occurs as a whole word (case-insensitive): "Lea" must not match inside "Leasing"."""
    left = r"(?<!\w)" if value[0].isalnum() else ""
    right = r"(?!\w)" if value[-1].isalnum() else ""
    return [(m.start(), m.end()) for m in re.finditer(left + re.escape(value) + right, text, re.IGNORECASE)]


def _locate(text: str, found: list[tuple[str, str]], ph: _Placeholders) -> list[Span]:
    """Turn the model's findings into spans. Hallucinated, allowlisted or already-masked findings are dropped."""
    masked = [(m.start(), m.end()) for m in _PLACEHOLDER.finditer(text)]
    candidates: list[Span] = []
    for value, type_ in found:
        value = value.strip()
        if len(value) < 2 or "[" in value or is_protected(value):
            continue
        hits = _occurrences(text, value)
        if not hits:
            continue  # not in the text: the model made it up
        candidates += [(s, e, type_) for s, e in hits]
        if type_ == "NAME":  # "Lea Brunner" also covers a later "Frau Brunner"
            for part in value.split():
                if len(part) >= 3 and part.lower() not in _TITLES and part[0].isupper() and not is_protected(part):
                    ph.alias("NAME", part, value)
                    candidates += [(s, e, "NAME") for s, e in _occurrences(text, part)]

    chosen: list[Span] = []
    for span in sorted(candidates, key=lambda s: s[0] - s[1]):  # longest first
        if not any(span[0] < e and s < span[1] for s, e, *_ in [*chosen, *masked]):
            chosen.append(span)
    return chosen


@lru_cache(maxsize=1)
def default_detector() -> Detector | None:
    settings = llm_settings()
    return ApertusDetector(settings) if settings.configured else None


def filter_text(text: str, lang: str = "de", *, use_llm: bool = True, detector: Detector | None = None) -> FilterResult:
    ph = _Placeholders()
    entities: list[Entity] = []

    regex_spans = [(s.start, s.end, s.type) for s in find_spans(text)]
    clean = _replace(text, regex_spans, ph, "regex", entities)

    llm_checked = False
    if use_llm:
        detector = detector or default_detector()
        if detector is None:
            log.warning("LLM_NAME / LLM_BASE_URL not set: regex layer only")
        else:
            try:
                found = detector.detect(clean, lang)
                clean = _replace(clean, _locate(clean, found, ph), ph, "llm", entities)
                llm_checked = True
            except Exception as exc:  # fail closed: keep the regex result, never the raw text
                log.warning("Apertus detection failed (%s): regex layer only", type(exc).__name__)

    return FilterResult(
        clean_text=clean,
        pii_found=bool(entities),
        categories=list(dict.fromkeys(e.type for e in entities)),
        entities=entities,
        llm_checked=llm_checked,
    )
