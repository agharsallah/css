"""Safety-out (step 10): check the Brain's draft against the sources, the calculator and the rules.

Deterministic, no model. The answer-engine has already run its own checks (numbers against its sources,
forbidden phrases, facts) and one repair round; these are the bill-specific ones on top:

- amounts:  every CHF amount in the answer is on the confirmed bill, in the calculator's result, a KVG
            parameter (cost_sharing.yaml) or the user's own words. A made-up amount fails.
- result:   a calculation states the calculator's result (what the person bears, or the payout).
- sources:  an explanation or calculation cites at least one source.
- privacy:  no masked placeholder ([NAME_1], [ID_NUMBER_BILL]) is read out or shown.

The orchestrator asks the Brain once more if a check fails. If it fails twice, the answer is replaced by
"I can't answer this reliably" and the advisor contact (archi-pt2, steps 10-11).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from answer_engine.models import AnswerResult
from answer_engine.textutil import numbers, values_in

_PLACEHOLDER = re.compile(r"\[[A-Z]+(?:_[A-Z]+)*_(?:\d+|BILL)\]")
NEEDS_SOURCE = ("ANSWER", "CALCULATE", "GUIDE")
# the answer judges the statement: "ist falsch / stimmt nicht" vs "ist korrekt / stimmt"
_WRONG = re.compile(r"\b(falsch|fehlerhaft|stimmt\s+nicht|nicht\s+korrekt|nicht\s+richtig|incorrecte?s?|erron[ée]e?s?|"
                    r"faux|fausse|errat[oa]|sbagliat[oa]|non\s+[èe]\s+corrett[oa]|wrong|incorrect|not\s+correct)\b",
                    re.IGNORECASE)
_RIGHT = re.compile(r"\b(korrekt|richtig|stimmt|correcte?s?|exacte?s?|corrett[oa]|giust[oa]|correct|right)\b",
                    re.IGNORECASE)


@dataclass
class Verdict:
    ok: bool
    failed: list[str] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "failed": self.failed, "detail": self.detail}


def allowed_amounts(*, fields: dict[str, Any], calculation: dict[str, Any] | None, slots: dict[str, Any],
                    params: dict[str, Any], user_texts: list[str]) -> set[float]:
    allowed = values_in(fields) | values_in(calculation or {}) | values_in(slots) | values_in(params)
    for text in user_texts:
        allowed |= {n.value for n in numbers(text)}
    return allowed


def check(answer: AnswerResult, *, allowed: set[float], calculation: dict[str, Any] | None,
          statement_totals: list[float], statement_matches: bool | None = None) -> Verdict:
    text = f"{answer.display_text}\n{answer.speech_text}"
    failed: list[str] = []
    detail: dict[str, Any] = {}

    leaked = sorted(set(_PLACEHOLDER.findall(text)))
    if leaked:
        failed.append("privacy")
        detail["privacy"] = leaked
    if answer.fallback or answer.behaviour in ("HANDOVER", "CLARIFY"):
        # a safe template or a question: no figures to check
        return Verdict(not failed, failed, detail)

    unknown = sorted({n.value for n in numbers(text) if n.kind == "amount" and n.value not in allowed})
    if unknown:
        failed.append("amounts")
        detail["amounts"] = unknown
    if answer.behaviour == "CALCULATE" and calculation:
        said = {n.value for n in numbers(answer.display_text)}
        expected = {round(calculation["customer"], 2), *statement_totals}
        if not said & expected:
            failed.append("result")
            detail["result"] = sorted(expected)
    if answer.behaviour in NEEDS_SOURCE and not answer.citations:
        failed.append("sources")
    if statement_matches is not None:
        says_wrong = bool(_WRONG.search(text))
        says_right = bool(_RIGHT.search(text)) and not says_wrong
        if (statement_matches and says_wrong) or (not statement_matches and says_right):
            failed.append("verdict")
            detail["verdict"] = "the answer contradicts the calculator's check of the statement"
    return Verdict(not failed, failed, detail)
