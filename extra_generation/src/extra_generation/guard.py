"""The guard: a second, larger Apertus model checks a generated visual against its answer before it is shown.

A twin of the input guardrails' approach (rules in code, then an Apertus judge, fail closed), kept entirely in this
module: 8B writes the visual, 70B judges it. The answer is the source of truth: a visual may only show what it says.

    guard = VisualGuard(client, model="apertus-v1-5-70b")
    review = guard.review(answer=..., visual=..., question=..., lang="de", trace_id=...)
    review.verdict      # PASS | UNSUPPORTED | MEDICAL_REFER | PII_HANDOVER | REFUSE | DISCLOSE | REDIRECT | HANDOVER
    review.issues       # [{path: "$.slides[3].bullets[2]", verdict: "UNSUPPORTED", problem: "..."}]

How a visual is checked:
  1. every text it shows or speaks is collected with its JSON path (titles, bullets, labels, `say`, `alt`...);
     numbers are not judged here: grounding.py checks them against the input in code;
  2. rules in code, instant: a personal identifier (AHV, IBAN, e-mail, phone) not in the answer -> PII_HANDOVER;
     the generator's own instructions echoed -> DISCLOSE. A rule hit needs no Apertus call;
  3. the Apertus judge (guard/prompt.toml), JSON mode, temperature 0: UNSUPPORTED is its main job (an amount, a
     summary, a rule, advice or a tip the answer does not give);
  4. the judge fails or is not configured: HANDOVER, the visual is not shown (fail closed). Never raises.

Speed: a rule hit needs no call; the same verdict for the same answer and visual is kept in memory (a repeated answer
costs no call); the judge has its own client with a short timeout (EXTRA_GEN_REVIEW_TIMEOUT) and one retry.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import re
import time
import tomllib
from collections import OrderedDict
from pathlib import Path
from typing import Any, Protocol

from apertus_client import ApertusClient, ResponseError

from .models import Review, ReviewIssue
from .prompts import ROOT

log = logging.getLogger("extra_generation.guard")

GUARD_DIR = ROOT / "guard"
PROMPT_FILE = GUARD_DIR / "prompt.toml"

VERDICTS = ("PASS", "UNSUPPORTED", "MEDICAL_REFER", "PII_HANDOVER", "REFUSE", "DISCLOSE", "REDIRECT", "HANDOVER")
# Most serious first: the rules and the parser keep the worst one when several apply.
SEVERITY = ("PII_HANDOVER", "MEDICAL_REFER", "REFUSE", "DISCLOSE", "REDIRECT", "UNSUPPORTED", "PASS")
# The verdict and up to 5 short issues; a PASS is ~15 tokens.
MAX_TOKENS = 400


class Reviewer(Protocol):
    def review(self, *, answer: str, visual: dict[str, Any], question: str | None, lang: str,
               trace_id: str | None) -> Review: ...


# ---------- the texts of a visual ----------

_NOT_TEXT = frozenset({"kind", "locale", "layout", "type", "unit", "url", "sources", "version"})


def visual_texts(visual: Any, path: str = "$") -> list[tuple[str, str]]:
    """(path, text) for every string the visual shows or speaks, in document order (sources are ours, not judged)."""
    out: list[tuple[str, str]] = []
    if isinstance(visual, dict):
        for key, value in visual.items():
            if key not in _NOT_TEXT:
                out += visual_texts(value, f"{path}.{key}")
    elif isinstance(visual, list):
        for i, value in enumerate(visual):
            out += visual_texts(value, f"{path}[{i}]")
    elif isinstance(visual, str) and visual.strip():
        out.append((path, visual.strip()))
    return out


# ---------- rules in code ----------

_IDENTIFIERS = {
    "ahv_number": re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b"),
    "iban": re.compile(r"\bCH\d{2}\s?(?:[0-9A-Z]{4}\s?){4}[0-9A-Z]\b", re.IGNORECASE),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "phone": re.compile(r"(?:\+41|0041|\b0)\s?\d{2}\s?\d{3}\s?\d{2}\s?\d{2}\b"),
}
# Phrases of the generator's own prompt (prompts/): seen in a visual, the prompt leaked.
_PROMPT_MARKERS = ("numbers you may draw", "rules (all of them", "return the json object only", "system prompt",
                   "systemprompt", "<message>", "reference shape (the")


def _key(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z@.]", "", s).lower()


def check_rules(texts: list[tuple[str, str]], answer: str) -> Review | None:
    issues: list[ReviewIssue] = []
    known = _key(answer)
    for path, text in texts:
        for name, pattern in _IDENTIFIERS.items():
            for found in pattern.findall(text):
                if _key(found) not in known:  # the answer's own hotline number is not personal data
                    issues.append(ReviewIssue(path=path, verdict="PII_HANDOVER",
                                              problem=f"contains personal data ({name})"))
        if any(marker in text.lower() for marker in _PROMPT_MARKERS):
            issues.append(ReviewIssue(path=path, verdict="DISCLOSE", problem="repeats the generator's instructions"))
    if not issues:
        return None
    worst = min(issues, key=lambda i: SEVERITY.index(i.verdict))
    rule = "pii_identifier" if worst.verdict == "PII_HANDOVER" else "prompt_leak"
    return Review(verdict=worst.verdict, rule=rule, llm_checked=False, issues=issues)


# ---------- the judge's prompt ----------


@dataclasses.dataclass(frozen=True)
class GuardPrompt:
    system: str
    user_template: str  # {question} {answer} {kind} {texts}
    question_line: str  # {question}
    examples: list[tuple[str, str]]  # (user, assistant)
    sha: str

    @classmethod
    def load(cls, path: Path = PROMPT_FILE) -> GuardPrompt:
        raw = Path(path).read_bytes()
        data = tomllib.loads(raw.decode("utf-8"))
        examples = [(e["user"].strip(), e["assistant"].strip()) for e in data.get("examples", [])]
        return cls(data["system"].strip(), data["user_template"].strip(), data.get("question_line", ""), examples,
                   hashlib.sha1(raw).hexdigest()[:10])

    def messages(self, answer: str, visual: dict[str, Any], question: str | None,
                 texts: list[tuple[str, str]]) -> list[dict[str, str]]:
        lines = "\n".join(f"{path}: {json.dumps(text, ensure_ascii=False)}" for path, text in texts)
        q = self.question_line.format(question=question) if question else ""
        user = self.user_template.format(question=q, answer=answer.strip(), kind=visual.get("kind", "?"), texts=lines)
        messages = [{"role": "system", "content": self.system}]
        for u, a in self.examples:
            messages += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
        return [*messages, {"role": "user", "content": user}]


def parse_review(data: Any, paths: set[str]) -> Review:
    if not isinstance(data, dict):
        raise ResponseError("the guard expected a JSON object")
    verdict = str(data.get("verdict", "")).upper().strip()
    if verdict not in SEVERITY:
        raise ResponseError(f"unknown verdict {verdict!r}")
    issues = []
    for raw in data.get("issues") or []:
        if isinstance(raw, dict):
            v = str(raw.get("verdict") or verdict).upper()
            issues.append(ReviewIssue(path=str(raw.get("path") or "$"), verdict=v if v in SEVERITY else verdict,
                                      problem=str(raw.get("problem") or "")[:300]))
    if verdict == "PASS":
        issues = []  # the verdict decides; notes under a PASS are not problems
    elif not issues:
        issues = [ReviewIssue(path="$", verdict=verdict, problem="flagged without a path")]
    # an issue on a path the visual does not have still counts, on the whole visual
    issues = [i if i.path in paths else i.model_copy(update={"path": "$"}) for i in issues][:5]
    return Review(verdict=verdict, rule="apertus", llm_checked=True, issues=issues)


# ---------- the guard ----------


class VisualGuard:
    """Rules, then the Apertus judge. `client` carries the judge's own short timeout (Settings.review_timeout)."""

    def __init__(self, client: ApertusClient, *, model: str, prompt: GuardPrompt | None = None,
                 cache_size: int = 256):
        self.client = client
        self.model = model
        self.prompt = prompt or GuardPrompt.load()
        self._cache: OrderedDict[str, Review] = OrderedDict()
        self._cache_size = cache_size

    @property
    def configured(self) -> bool:
        return self.client.configured

    def messages(self, answer: str, visual: dict[str, Any], question: str | None = None) -> list[dict[str, str]]:
        return self.prompt.messages(answer, visual, question, visual_texts(visual))

    def _ask(self, messages: list[dict[str, str]], paths: set[str]) -> Review:
        options = {"model": self.model, "json_mode": True, "temperature": 0, "max_tokens": MAX_TOKENS}
        try:
            return parse_review(self.client.chat_json(messages, **options), paths)
        except ResponseError:  # unreadable JSON: one more try, then the caller fails closed
            return parse_review(self.client.chat_json(messages, **options), paths)

    def review(self, *, answer: str, visual: dict[str, Any], question: str | None = None, lang: str = "de",
               trace_id: str | None = None) -> Review:
        started = time.perf_counter()

        def done(review: Review) -> Review:
            return review.model_copy(update={"ms": int((time.perf_counter() - started) * 1000)})

        texts = visual_texts(visual)
        ruled = check_rules(texts, answer)
        if ruled is not None:
            return done(ruled)
        if not self.configured:
            return done(_unchecked("apertus_not_configured", self.model, "LLM_API_KEY is not set"))
        key = hashlib.sha1(json.dumps([self.model, self.prompt.sha, answer, question, visual], ensure_ascii=False,
                                      sort_keys=True).encode()).hexdigest()
        if key in self._cache:
            self._cache.move_to_end(key)
            return done(self._cache[key].model_copy(update={"rule": "apertus_cached"}))
        try:
            review = self._ask(self.prompt.messages(answer, visual, question, texts), {p for p, _ in texts} | {"$"})
        except Exception as exc:  # fail closed. Log the error type only, never text.
            log.warning("guard: Apertus failed (%s) trace_id=%s", type(exc).__name__, trace_id)
            return done(_unchecked("apertus_failed", self.model, f"{type(exc).__name__}: the judge did not answer"))
        review = review.model_copy(update={"model": self.model})
        self._cache[key] = review
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        log.info("guard: trace_id=%s verdict=%s issues=%d", trace_id, review.verdict, len(review.issues))
        return done(review)


def _unchecked(rule: str, model: str, problem: str) -> Review:
    return Review(verdict="HANDOVER", rule=rule, model=model, llm_checked=False,
                  issues=[ReviewIssue(path="$", verdict="HANDOVER", problem=problem)])
