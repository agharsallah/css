"""The module's entry point: filter_text(text) -> FilterResult.

How a text is cleaned, in three steps:

  1. Regex rules mask structured identifiers (AHV, IBAN, phone, ...) on the original text.
     So the most sensitive data never reaches Apertus.
  2. Apertus reads the already-masked text and lists what is left (names, addresses, health details).
  3. The code keeps only the findings that are really in the text and not on the allowlist,
     and replaces them with placeholders like [NAME_1].

Fail closed: if Apertus is not configured or fails, the result of step 1 is returned with llm_checked=False.
Never the raw text. The raw text and the removed values are never logged and never returned.
"""

import logging
import re
from collections import Counter
from functools import lru_cache
from typing import Any

from .allowlist import is_protected
from .llm_detector import ApertusDetector, Detector, Finding
from .models import Entity, FilterRequest, FilterResult
from .regex_rules import find_spans

log = logging.getLogger("privacy_filter")

Span = tuple[int, int, str]  # (start, end, type): a piece of the text to replace

PLACEHOLDER = re.compile(r"\[[A-Z_]+_\d+\]")  # [NAME_1], [AHV_2], ...
TITLES = {"dr", "dr.", "prof", "prof.", "herr", "frau", "monsieur", "madame", "mme", "m.", "signor", "signora"}


def filter_text(text: str, lang: str = "de", *, use_llm: bool = True, detector: Detector | None = None) -> FilterResult:
    """Remove personal data from `text`.

    lang:     de, fr, it or en: a hint for Apertus.
    use_llm:  False = regex rules only (no Apertus call).
    detector: replaces Apertus (tests pass a fake here). Default: Apertus, configured from .env.
    """
    placeholders = Placeholders()
    entities: list[Entity] = []  # one per placeholder, in order of appearance

    # Step 1: regex rules, on the original text
    regex_spans = [(s.start, s.end, s.type) for s in find_spans(text)]
    clean = replace_spans(text, regex_spans, placeholders, "regex", entities)

    # Steps 2 and 3: Apertus, on the masked text
    llm_checked = False
    if use_llm:
        detector = detector or default_detector()
        if detector is None:
            _warn_once("Apertus not configured (LLM_API_KEY missing): regex rules only")
        else:
            try:
                findings = detector.detect(clean, lang)
                llm_spans = locate_findings(clean, findings, placeholders)
                clean = replace_spans(clean, llm_spans, placeholders, "llm", entities)
                llm_checked = True
            except Exception as exc:  # fail closed: keep the regex result. Log the error type only, never text.
                log.warning("Apertus failed (%s): regex rules only", type(exc).__name__)

    return FilterResult(
        clean_text=clean,
        pii_found=bool(entities),
        categories=list(dict.fromkeys(e.type for e in entities)),  # distinct, in order
        entities=entities,
        llm_checked=llm_checked,
    )


def filter_request(request: FilterRequest | dict[str, Any]) -> FilterResult:
    """filter_text() for a whole request, e.g. the response of speech-to-text as it is.

    Reads "text" and "lang" (or "language"), passes "language" and "trace_id" on to the result, and writes one
    log line with the trace id and the types found: never the text.
    """
    if not isinstance(request, FilterRequest):
        request = FilterRequest.model_validate(request)
    result = filter_text(request.text, request.lang)
    result = result.model_copy(update={"language": request.lang, "trace_id": request.trace_id})
    log.info("trace_id=%s pii=%s categories=%s llm_checked=%s", request.trace_id, result.pii_found,
             ",".join(result.categories) or "-", result.llm_checked)
    return result


_warned: set[str] = set()


def _warn_once(message: str) -> None:
    """A configuration warning is worth one line, not one per request."""
    if message not in _warned:
        _warned.add(message)
        log.warning(message)


@lru_cache(maxsize=1)
def default_detector() -> Detector | None:
    """Apertus, created once and reused. None if there is no key."""
    detector = ApertusDetector()
    return detector if detector.configured else None


# ---------- placeholders ----------


class Placeholders:
    """Hands out placeholders: the same value always gets the same one within a text ("[NAME_1] ... [NAME_1]").

    The values are kept only in memory, for the duration of one filter_text() call.
    """

    def __init__(self) -> None:
        self._by_value: dict[tuple[str, str], str] = {}
        self._count_per_type: Counter[str] = Counter()

    @staticmethod
    def _key(type_: str, value: str) -> tuple[str, str]:
        # "756.9217.0769.85" and "756 9217 0769 85" are the same value
        return type_, re.sub(r"[\s.\-/'’]", "", value).lower()

    def get(self, type_: str, value: str) -> str:
        key = self._key(type_, value)
        if key not in self._by_value:
            self._count_per_type[type_] += 1
            self._by_value[key] = f"[{type_}_{self._count_per_type[type_]}]"
        return self._by_value[key]

    def share(self, type_: str, part: str, full: str) -> None:
        """Give a part of a name ("Brunner") the placeholder of the full name ("Lea Brunner")."""
        self._by_value.setdefault(self._key(type_, part), self.get(type_, full))


def replace_spans(
    text: str, spans: list[Span], placeholders: Placeholders, source: str, entities: list[Entity]
) -> str:
    """Replace each span with its placeholder, and record one Entity per new placeholder."""
    pieces, position = [], 0
    known = {e.placeholder for e in entities}
    for start, end, type_ in sorted(spans):
        placeholder = placeholders.get(type_, text[start:end])
        pieces += [text[position:start], placeholder]
        position = end
        if placeholder not in known:
            known.add(placeholder)
            entities.append(Entity(type=type_, placeholder=placeholder, source=source))  # type: ignore[arg-type]
    pieces.append(text[position:])
    return "".join(pieces)


# ---------- checking what Apertus found ----------


def locate_findings(text: str, findings: list[Finding], placeholders: Placeholders) -> list[Span]:
    """Turn Apertus's findings into spans of `text`, dropping the ones that cannot be trusted:

    - not in the text at all (the model made it up),
    - on the allowlist (amounts, Franchise, months, cantons... the next modules need them),
    - already a placeholder from step 1.
    """
    already_masked = [(m.start(), m.end()) for m in PLACEHOLDER.finditer(text)]
    candidates: list[Span] = []

    for value, type_ in findings:
        value = value.strip()
        if len(value) < 2 or "[" in value or is_protected(value):
            continue
        hits = find_whole_word(text, value)
        if not hits:
            continue  # not in the text: hallucinated
        candidates += [(start, end, type_) for start, end in hits]

        # "Lea Brunner" also covers a later "Frau Brunner": mask each part of a name on its own too
        if type_ == "NAME":
            for part in value.split():
                if len(part) >= 3 and part[0].isupper() and part.lower() not in TITLES and not is_protected(part):
                    placeholders.share("NAME", part, value)
                    candidates += [(start, end, "NAME") for start, end in find_whole_word(text, part)]

    # Overlaps: the longest span wins ("Lea Brunner" over "Brunner"), and placeholders are never touched
    chosen: list[Span] = []
    for span in sorted(candidates, key=lambda s: s[1] - s[0], reverse=True):
        start, end, _ = span
        if not any(start < taken_end and taken_start < end for taken_start, taken_end, *_ in chosen + already_masked):
            chosen.append(span)
    return chosen


def find_whole_word(text: str, value: str) -> list[tuple[int, int]]:
    """Where `value` occurs in `text` as a whole word, ignoring case ("Lea" must not match inside "Leasing")."""
    left = r"(?<!\w)" if value[0].isalnum() else ""
    right = r"(?!\w)" if value[-1].isalnum() else ""
    pattern = left + re.escape(value) + right
    return [(m.start(), m.end()) for m in re.finditer(pattern, text, re.IGNORECASE)]
