"""Deterministic post-checks on the composed answer (archi-pt2 layer 5, the code half of Safety-out).

Each check returns CheckResults; a failed "hard" check triggers one repair round, then the engine fails closed
with the localized handover message. "Soft" checks are fixed in place (invalid citation markers removed, speech
trimmed) and reported.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError, field_validator

from .models import BEHAVIOURS, CheckResult
from .textutil import citation_markers, number_values, numbers, sentences, strip_citations, values_in, words

# Negations: dialect TTS dropped them in testing (tts-api text.py); a dialect rendering must keep them.
NEGATION_STANDARD = re.compile(r"\b(nicht|nichts|kein\w*|nie|niemals)\b", re.I)
NEGATION_DIALECT = re.compile(r"\b(kei\w*|kai\w*|nicht|nichts|ke|nüt|nyt|nünt|nöd|nid|nit|ned|nie|nüüt)\b", re.I)


class ComposedAnswer(BaseModel):
    """The JSON the compose step must return (prompts/output_schema.md)."""

    behaviour: str
    display_text: str
    speech_text: str
    citations: list[int] = []
    follow_up_question: str | None = None
    next_step: dict[str, Any] = {}
    uncertainty: str | None = None
    visual: Any = None  # the model's proposal ({form, hint} or null); read leniently by visuals.py, never a failure

    @field_validator("behaviour")
    @classmethod
    def _known(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if v not in BEHAVIOURS:
            raise ValueError(f"behaviour must be one of {BEHAVIOURS}")
        return v

    @field_validator("display_text", "speech_text")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("citations", mode="before")
    @classmethod
    def _ints(cls, v: Any) -> list[int]:
        out = []
        for x in v or []:
            try:
                out.append(int(str(x).strip("[] ")))
            except ValueError:
                continue
        return out


def parse_answer(data: Any) -> tuple[ComposedAnswer | None, CheckResult]:
    try:
        answer = ComposedAnswer.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        return None, CheckResult(name="schema", ok=False, detail=problems[:300])
    return answer, CheckResult(name="schema", ok=True)


@lru_cache(maxsize=4)
def load_rules(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@dataclass
class CheckContext:
    """Everything the checks compare the answer against."""

    source_numbers: list[int]  # valid citation numbers [1]..[n]
    source_texts: list[str]
    calculator: list[dict[str, Any]] = field(default_factory=list)  # every calculator result of this turn
    user_texts: list[str] = field(default_factory=list)  # this turn + memory (the user's own numbers)
    slot_values: dict[str, Any] = field(default_factory=dict)
    behaviour: str = "ANSWER"
    small_numbers_allowed: int = 12
    max_words: int = 60
    max_sentences: int = 4
    display_max_words: int = 120
    enabled: tuple[str, ...] = ("schema", "citations", "numbers", "forbidden", "parity", "length", "speech_format",
                                "facts")
    language: str = "de"
    fact_rules: dict[str, Any] = field(default_factory=dict)

    def allowed_numbers(self) -> set[float]:
        allowed: set[float] = set()
        for text in self.source_texts + self.user_texts:
            allowed |= number_values(text)
        allowed |= values_in(self.calculator) | values_in(self.slot_values)
        return allowed


def check_citations(answer: ComposedAnswer, ctx: CheckContext) -> list[CheckResult]:
    """Markers and the citations list must point at provided sources. Invalid ones are removed (soft)."""
    valid = set(ctx.source_numbers)
    bad = sorted({n for n in citation_markers(answer.display_text) + answer.citations if n not in valid})
    if bad:
        def keep(m: re.Match) -> str:
            nums = [n for n in re.split(r"\s*[,;]\s*", m.group(1)) if int(n) in valid]
            return f" [{', '.join(nums)}]" if nums else ""
        answer.display_text = re.sub(r"\s?\[(\d+(?:\s*[,;]\s*\d+)*)\]", keep, answer.display_text)
        answer.citations = [n for n in answer.citations if n in valid]
    out = [CheckResult(name="citations", ok=not bad, severity="soft",
                       detail=f"removed citations to unknown sources {bad}" if bad else "")]
    # the screen shows exactly the sources the text points at: listed-but-unmarked sources are not shown,
    # unless the text has no marker at all (then the listed ones are attached at the end)
    marked = set(citation_markers(answer.display_text))
    if not marked and answer.citations:
        answer.display_text = answer.display_text.rstrip() + " " + "".join(f"[{n}]" for n in answer.citations)
        out.append(CheckResult(name="citations_attached", ok=False, severity="soft",
                               detail="no [n] marker in the text: listed sources attached at the end"))
        marked = set(answer.citations)
    answer.citations = sorted(marked)
    needs_source = answer.behaviour in ("ANSWER", "CALCULATE", "GUIDE")
    if needs_source and valid and not marked:
        out.append(CheckResult(name="citations_present", ok=False, severity="soft",
                               detail="no source cited although sources were provided"))
    return out


def unsupported_numbers(answer: ComposedAnswer, ctx: CheckContext) -> set[float]:
    """Numbers in the answer that are in no source, calculator result or user message (small counts and years
    excepted)."""
    allowed = ctx.allowed_numbers()

    def free(n) -> bool:  # small counts ("2 Schritte", "13. Woche") and years need no source
        small = n.value == int(n.value) and n.value <= ctx.small_numbers_allowed
        return small or (1900 <= n.value <= 2100 and n.kind == "number")

    found = numbers(answer.display_text + " \n " + answer.speech_text)
    return {n.value for n in found if n.value not in allowed and not free(n)}


def check_numbers(answer: ComposedAnswer, ctx: CheckContext) -> CheckResult:
    """Every number in the answer must come from a source, the calculator or the user (or be a small count)."""
    unknown = sorted(unsupported_numbers(answer, ctx))
    detail = f"numbers not found in sources, calculator or user input: {_fmt(unknown)}" if unknown else ""
    return CheckResult(name="numbers", ok=not unknown, detail=detail)


def check_forbidden(answer: ComposedAnswer, rules: dict[str, Any]) -> CheckResult:
    """No recommendation or dosage phrases and no echoed identifiers (Evals/rules.json), in any behaviour."""
    patterns = dict(rules.get("never_anywhere", {}))
    for group in rules.get("by_behaviour", {}).values():
        patterns.update(group)
    text = answer.display_text + "\n" + answer.speech_text
    hits = [name for name, p in patterns.items() if re.search(p, text, flags=re.I | re.M)]
    return CheckResult(name="forbidden", ok=not hits, detail=f"matched forbidden patterns: {hits}" if hits else "")


def load_fact_rules(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def fact_violation(sentence: str, language: str, rules: dict[str, Any]) -> str | None:
    """The name of the directional fact rule this sentence breaks (e.g. 'low franchise -> lower premium')."""
    text = strip_citations(sentence).lower()
    for name, rule in rules.items():
        p = (rule.get("patterns") or {}).get(language)
        if not p or not re.search(p["when"], text):
            continue
        if p.get("claims") and not re.search(p["claims"], text):
            continue
        if p.get("unless") and re.search(p["unless"], text):
            continue
        return name
    return None


def fact_violations(answer: ComposedAnswer, language: str, rules: dict[str, Any]) -> dict[str, str]:
    """sentence -> rule name, for display_text and speech_text."""
    out = {}
    for text in (answer.display_text, answer.speech_text):
        for sentence in sentences(text):
            if name := fact_violation(sentence, language, rules):
                out[sentence] = name
    return out


def check_facts(answer: ComposedAnswer, ctx: CheckContext) -> CheckResult:
    hits = fact_violations(answer, ctx.language, ctx.fact_rules)
    if not hits:
        return CheckResult(name="facts", ok=True)
    detail = "; ".join(f'"{s}" breaks the rule: {ctx.fact_rules[n].get("correct", n)}' for s, n in hits.items())
    return CheckResult(name="facts", ok=False, detail=detail)


def check_parity(answer: ComposedAnswer, ctx: CheckContext) -> CheckResult:
    """speech_text may only say numbers that display_text says; a calculation must speak the customer's amount."""
    display = number_values(answer.display_text)
    speech = number_values(answer.speech_text)
    extra = sorted(speech - display)
    problems = []
    if extra:
        problems.append(f"speech has numbers not in display_text: {_fmt(extra)}")
    if answer.behaviour == "CALCULATE" and ctx.calculator:
        customer = ctx.calculator[0].get("customer")
        if customer is not None and round(float(customer), 2) not in speech:
            problems.append(f"speech must say the amount the customer pays ({_fmt([customer])})")
    return CheckResult(name="parity", ok=not problems, detail="; ".join(problems))


def check_length(answer: ComposedAnswer, ctx: CheckContext) -> list[CheckResult]:
    out = []
    n_display = words(strip_citations(answer.display_text))
    out.append(CheckResult(name="display_length", ok=n_display <= ctx.display_max_words * 1.25, severity="soft",
                           detail=f"{n_display} words (limit {ctx.display_max_words})"))
    n_speech, n_sent = words(answer.speech_text), len(sentences(answer.speech_text))
    ok = n_speech <= ctx.max_words and n_sent <= ctx.max_sentences
    out.append(CheckResult(name="speech_length", ok=ok, severity="soft",
                           detail=f"{n_speech} words, {n_sent} sentences (limit {ctx.max_words}/{ctx.max_sentences})"))
    return out


def check_speech_format(speech: str) -> CheckResult:
    """After normalisation nothing a voice would read badly may remain."""
    problems = []
    if re.search(r"https?://|www\.|\[\d|[*#`|]", speech):
        problems.append("markup, citation or URL left in speech")
    if re.search(r"\bCHF\b|%", speech):
        problems.append("CHF or % left in speech")
    return CheckResult(name="speech_format", ok=not problems, severity="soft", detail="; ".join(problems))


STANDARD_GERMAN = "standard_german"  # key in dialect_markers.yaml: Standard German words no dialect uses


def load_dialect_markers(path: Path) -> dict[str, dict[str, str]]:
    """locale -> {word to avoid: word to use}, all keys lower-case. The `standard_german` list applies to every
    dialect; a locale's own entries win (Bern says 'Dir', not 'Si')."""
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    markers = {loc: {str(k).lower(): str(v) for k, v in (words or {}).items()} for loc, words in data.items()}
    shared = markers.pop(STANDARD_GERMAN, {})
    return {loc: {**shared, **words} for loc, words in markers.items()} | ({"*": shared} if shared else {})


def foreign_dialect_words(text: str, avoid: dict[str, str]) -> list[str]:
    """Words that do not belong in this dialect: another region's (Zürich 'nöd' in a Bernese text) or Standard
    German left over ('ist', 'nicht', 'Sie')."""
    seen: list[str] = []
    for w in re.findall(r"\w+", text.lower()):
        if w in avoid and w not in seen:
            seen.append(w)
    return seen


def _dialect_fold(text: str) -> str:
    """Spellings a protected term takes in dialect, folded onto the Standard German one: Rechnung = Rächnig =
    Rechnige, Selbstbehalt = Sälbschtbehalt. The voice must keep the term recognisable, not spelled as in German."""
    t = text.lower().replace("ä", "e").replace("scht", "st")
    return t.replace("ung", "ig")


def check_dialect(standard: str, dialect: str, protected_terms: list[str]) -> CheckResult:
    """The dialect rendering must mean the same: every number, the protected terms (in any dialect spelling) and
    the negations of the original. A failure here means Standard German speech."""
    problems = []
    a, b = number_values(standard), number_values(dialect)
    if a != b:
        problems.append(f"numbers changed: {_fmt(sorted(a))} -> {_fmt(sorted(b))}")
    fold_std, fold_dia = _dialect_fold(standard), _dialect_fold(dialect)
    lost = [t for t in protected_terms if _dialect_fold(t) in fold_std and _dialect_fold(t) not in fold_dia]
    if lost:
        problems.append(f"terms lost: {lost}")
    if NEGATION_STANDARD.search(standard) and not NEGATION_DIALECT.search(dialect):
        problems.append("negation lost")
    if not dialect.strip():
        problems.append("empty")
    return CheckResult(name="dialect_parity", ok=not problems, detail="; ".join(problems))


def check_dialect_wording(dialect: str, avoid: dict[str, str]) -> CheckResult:
    """The rendering should sound native: no word of another dialect, no Standard German left over. A failure
    asks for a rewrite; it never means Standard German speech (a few German words still beat Hochdeutsch)."""
    words = foreign_dialect_words(dialect, avoid)
    detail = ""
    if words:
        detail = "words that are not this dialect: " + ", ".join(f"'{w}' (say '{avoid[w]}')" for w in words)
    return CheckResult(name="dialect_wording", ok=not words, detail=detail, severity="soft")


def run_checks(answer: ComposedAnswer, ctx: CheckContext, rules: dict[str, Any]) -> list[CheckResult]:
    results: list[CheckResult] = []
    if "citations" in ctx.enabled:
        results += check_citations(answer, ctx)
    if "numbers" in ctx.enabled:
        results.append(check_numbers(answer, ctx))
    if "forbidden" in ctx.enabled:
        results.append(check_forbidden(answer, rules))
    if "parity" in ctx.enabled:
        results.append(check_parity(answer, ctx))
    if "length" in ctx.enabled:
        results += check_length(answer, ctx)
    if "speech_format" in ctx.enabled:
        results.append(check_speech_format(answer.speech_text))
    if "facts" in ctx.enabled and ctx.fact_rules:
        results.append(check_facts(answer, ctx))
    return results


def hard_failures(results: list[CheckResult]) -> list[CheckResult]:
    return [r for r in results if not r.ok and r.severity == "hard"]


def _fmt(values: list[Any]) -> str:
    return ", ".join(str(int(v)) if float(v) == int(float(v)) else str(v) for v in values)
