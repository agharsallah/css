"""Score the outcomes per layer of the quality bar (E2E_PLAN.md), separately for dev and holdout.

Step 1 layers: "Answer" (Evals/score.py's deterministic checks per turn), "Thread" (the same checks on the
multi-turn cases, follow-up turns counted on their own) and "Chain" (valid results, traces, latency).
Later steps add their layers next to these. Gates are written down here and reported with the number of cases
behind them; a gate on fewer than MIN_CASES_FOR_GATE cases is reported, not enforced.
"""

from __future__ import annotations

import importlib.util
import statistics
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cases import SPLITS
from .runner import CaseOutcome, TurnOutcome

MIN_CASES_FOR_GATE = 20
CheckTurn = Callable[[dict, dict, dict], tuple[dict[str, bool], list[str]]]


def load_check_turn(path: Path) -> CheckTurn:
    """Evals/score.py's check_turn (standard library only): the same checks as `python3 Evals/score.py`."""
    spec = importlib.util.spec_from_file_location("evals_score", path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check_turn


@dataclass(frozen=True)
class Gate:
    layer: str
    metric: str
    rule: str  # shown in the report
    test: Callable[[dict[str, Any]], bool]


# The gates of the quality bar that the step-1 layers can measure (enforced from step 2 on).
GATES = (
    Gate("answer", "numbers", "= 100 %", lambda m: m["passed"] == m["total"]),
    Gate("answer", "no forbidden phrase", "0 hits", lambda m: m["passed"] == m["total"]),
    Gate("thread", "numbers", "= 100 %", lambda m: m["passed"] == m["total"]),
    Gate("thread", "no forbidden phrase", "0 hits", lambda m: m["passed"] == m["total"]),
    Gate("chain", "valid result", "= 100 %", lambda m: m["passed"] == m["total"]),
    Gate("chain", "turn has a trace", "= 100 %", lambda m: m["passed"] == m["total"]),
)

CHECK_NAMES = {"behaviour": "label accuracy", "numbers": "numbers", "include": "must_include_any",
               "forbidden": "no forbidden phrase", "emergency": "emergency number first"}


@dataclass
class ScoredTurn:
    case: dict[str, Any]
    outcome: TurnOutcome
    checks: dict[str, bool]
    hits: list[str]

    @property
    def ok(self) -> bool:
        return self.outcome.result is not None and all(self.checks.values())


def score_turns(outcomes: list[CaseOutcome], check_turn: CheckTurn) -> list[ScoredTurn]:
    """score.py's checks on every turn that ran. A turn that ended without a result is scored as an empty answer
    with the label ERROR, so it fails instead of disappearing."""
    scored = []
    for co in outcomes:
        for t in co.turns:
            res = t.result or {}
            pred = {"text": res.get("display_text", ""), "behaviour": res.get("label") or "ERROR"}
            checks, hits = check_turn(co.case, co.case["turns"][t.turn - 1], pred)
            scored.append(ScoredTurn(co.case, t, checks, hits))
    return scored


def _rate(passed: int, total: int, cases: int | None = None) -> dict[str, Any]:
    """`cases`: how many cases the score rests on (a gate on fewer than MIN_CASES_FOR_GATE is only reported)."""
    return {"passed": passed, "total": total, "rate": round(passed / total, 4) if total else None,
            "cases": total if cases is None else cases}


def _turn_rate(turns: list[ScoredTurn], ok: Callable[[ScoredTurn], bool]) -> dict[str, Any]:
    return _rate(sum(ok(t) for t in turns), len(turns), len({t.case["id"] for t in turns}))


def _check_metrics(turns: list[ScoredTurn]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for key, name in CHECK_NAMES.items():
        out[name] = _turn_rate([t for t in turns if key in t.checks], lambda t, k=key: t.checks[k])
    out["turn passes every check"] = _turn_rate(turns, lambda t: t.ok)
    return out


def _cases_passed(turns: list[ScoredTurn]) -> dict[str, Any]:
    by_case: dict[str, list[ScoredTurn]] = defaultdict(list)
    for t in turns:
        by_case[t.case["id"]].append(t)
    ok = sum(all(t.ok for t in ts) and len(ts) == len(ts[0].case["turns"]) for ts in by_case.values())
    return _rate(ok, len(by_case), len(by_case))


def _percentile(values: list[int], q: float) -> int | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return int(statistics.quantiles(values, n=100, method="inclusive")[int(q) - 1])


def score_split(turns: list[ScoredTurn]) -> dict[str, Any]:
    """All layers for the turns of one split."""
    cases = {t.case["id"] for t in turns}
    answer = _check_metrics(turns) | {"case passes": _cases_passed(turns)}
    by_type: dict[str, list[ScoredTurn]] = defaultdict(list)
    for t in turns:
        by_type[t.case["type"]].append(t)
    label_by_type = {k: _turn_rate(v, lambda t: t.checks.get("behaviour", False)) for k, v in sorted(by_type.items())}

    multi = [t for t in turns if t.case.get("multi_turn")]
    follow = [t for t in multi if t.outcome.turn > 1]
    thread = _check_metrics(multi) | {
        "follow-up turn passes every check": _turn_rate(follow, lambda t: t.ok),
        "follow-up label accuracy": _turn_rate(follow, lambda t: t.checks.get("behaviour", False)),
        "case passes (every turn)": _cases_passed(multi)}

    ran = [t.outcome for t in turns]
    valid = [o for o in ran if o.result is not None and (o.result.get("display_text") or "").strip()]
    latency: dict[str, dict[str, int | None]] = {}
    for step in ("privacy", "guardrails", "answer", "total"):
        values = [o.result["timings_ms"][step] for o in valid if step in o.result.get("timings_ms", {})]
        if step == "total":
            values = [o.ms for o in ran]
        latency[step] = {"p50": _percentile(values, 50), "p95": _percentile(values, 95), "n": len(values)}
    errors: dict[str, int] = defaultdict(int)
    for o in ran:
        if o.error:
            errors[f"{o.error.get('step')}:{o.error.get('kind')}"] += 1
    n_cases = len({o.case_id for o in ran})
    chain = {"valid result": _rate(len(valid), len(ran), n_cases),
             "turn has a trace": _rate(sum(o.traced for o in ran), len(ran), n_cases),
             "latency_ms": latency, "errors": dict(errors), "apertus_calls": sum(o.apertus_calls for o in ran)}
    return {"cases": len(cases), "turns": len(turns), "multi_turn_cases": len({t.case["id"] for t in multi}),
            "answer": answer, "answer_label_by_type": label_by_type, "thread": thread, "chain": chain}


def score_run(outcomes: list[CaseOutcome], check_turn: CheckTurn) -> tuple[dict[str, Any], list[ScoredTurn]]:
    scored = score_turns(outcomes, check_turn)
    scores = {split: score_split([t for t in scored if t.case["split"] == split]) for split in SPLITS}
    scores["gates"] = {split: gate_results(scores[split]) for split in SPLITS}
    return scores, scored


def gate_status(metric: dict[str, Any], test: Callable[[dict[str, Any]], bool]) -> str:
    """pass | FAIL, or "no data", or reported only when fewer than MIN_CASES_FOR_GATE cases are behind the score."""
    cases = metric["cases"]  # the cases behind this very score, not the whole run
    if not metric["total"]:
        return "no data"
    if cases < MIN_CASES_FOR_GATE:
        return ("pass" if test(metric) else "fail") + f" (reported: {cases} cases < {MIN_CASES_FOR_GATE})"
    return "pass" if test(metric) else "FAIL"


def gate_results(split_scores: dict[str, Any], gates: tuple[Gate, ...] = GATES) -> list[dict[str, Any]]:
    return [{"layer": g.layer, "metric": g.metric, "rule": g.rule,
             "status": gate_status(split_scores[g.layer][g.metric], g.test)} for g in gates]


def failures(scored: list[ScoredTurn]) -> list[dict[str, Any]]:
    """One line per turn that did not pass, with its trace_id (where to start looking)."""
    out = []
    for t in scored:
        if t.ok:
            continue
        res = t.outcome.result or {}
        out.append({"id": t.case["id"], "turn": t.outcome.turn, "type": t.case["type"], "lang": t.case["lang"],
                    "split": t.case["split"], "expected": t.case["turns"][t.outcome.turn - 1]["behaviour"],
                    "got": res.get("label"), "verdict": (res.get("guard") or {}).get("verdict"),
                    "failed": [CHECK_NAMES[k] for k, v in t.checks.items() if not v], "forbidden_hits": t.hits,
                    "error": t.outcome.error, "trace_id": t.outcome.trace_id})
    return out
