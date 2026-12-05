"""Layer "Speech text": does the spoken version say the same thing as the screen?

For every generated answer to a spoken turn in a Swiss German dialect (`gsw-<region>`, channel voice):

- counted from answer-engine: how many dialect renderings it made and how many failed its own check (numbers,
  protected terms, negations, foreign-dialect words); whether the answer fell back to Standard German speech;
- checked again here, independently: every number in the speech that was spoken in dialect is also on the screen
  (`display_text`). A number spoken but not shown is a mismatch.

Gate: 0 mismatches spoken. The fallback rate is reported.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from css_config import locales

from .runner import CaseOutcome

# 1'000 / 1’000 / 1 000 / 1000 / 2.50 / 2,50 / 10
NUMBER = re.compile(r"\d{1,3}(?:['’   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def numbers(text: str) -> set[float]:
    out = set()
    for match in NUMBER.findall(text or ""):
        clean = re.sub(r"['’   ]", "", match).replace(",", ".")
        try:
            out.add(round(float(clean), 2))
        except ValueError:
            continue
    return out


def is_dialect(code: str | None) -> bool:
    """A Swiss German region (gsw-BS ...): the voice is rendered in dialect. `gsw` alone (region unknown) is not."""
    resolved = locales.resolve(code) if code else None
    return bool(resolved and locales.get(resolved).is_dialect and resolved != "gsw")


def annotate(outcomes: list[CaseOutcome]) -> None:
    for co in outcomes:
        for t in co.turns:
            res = t.result
            turn = co.case["turns"][t.turn - 1]
            if res is None or res.get("fallback") or not turn.get("std_de") or not is_dialect(res.get("locale")):
                continue  # not a generated answer to a spoken dialect turn
            spoken_dialect = res.get("speech_locale_used") == res.get("locale")
            failed = [c for s in t.answer_spans if s["name"] == "answer"
                      for c in s["detail"].get("failed_checks") or []]
            attempts = sum(s["name"] == "answer.dialect" for s in t.answer_spans)
            extra = sorted(numbers(res.get("speech_text", "")) - numbers(res.get("display_text", ""))) \
                if spoken_dialect else []
            t.speech = {"case": co.case["id"], "locale": res.get("locale"), "spoken_dialect": spoken_dialect,
                        "fallback": not spoken_dialect,
                        "attempts": attempts, "check_failures": failed.count("dialect_parity"),
                        "mismatch": bool(extra), "numbers_not_on_screen": extra}


def metrics(rows: list[dict[str, Any]], rate: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    """rows: the `speech` annotations of one split (one per turn). `rate(passed, total, cases)` builds a metric."""
    n, cases = len(rows), len({r["case"] for r in rows})
    spoken = [r for r in rows if r["spoken_dialect"]]
    attempts = sum(r["attempts"] for r in rows)
    return {
        "spoken in dialect": rate(len(spoken), n, cases),
        "fell back to Standard German": rate(sum(r["fallback"] for r in rows), n, cases),
        "answer-engine dialect check passed (renderings)": rate(attempts - sum(r["check_failures"] for r in rows),
                                                                attempts, cases),
        "no mismatch spoken": rate(sum(not r["mismatch"] for r in spoken), len(spoken),
                                   len({r["case"] for r in spoken})),
    }
