"""`orchestrator eval --full`: every layer of the quality bar in one run and one report, plus what `--strict`,
`--max-calls` and the breakdowns need. Used by every run; `--full` only turns everything on.

- Budget: the Apertus calls a run will make, estimated before it starts (chain turns, robustness variants, judge).
  `--max-calls N` refuses a run whose estimate is above N, before any model call.
- Voice layers: Speech-in and Speech-out run in `--full` only when Speech-in (and tts-api) answer `/health`;
  otherwise the report says "not run: <service> unavailable". Nothing is dropped silently.
- Summary: one table per layer with every gate (score, rule, pass/fail, cases behind it), dev and holdout.
- Breakdown: label accuracy, all checks, numbers, guardrails route and valid results by case type, language and
  dialect; latency p50/p95 per step (privacy, guardrails, answer and its steps, total, Speech-in, Speech-out).
- Strict: which gates make `--strict` exit non-zero (see `strict_failures`).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from css_config import locales

from .cases import SPLITS
from .layers import PASS_LABELS
from .runner import CALLS_PER_TURN_MAX, CALLS_PER_TURN_TYPICAL
from .scoring import MIN_CASES_FOR_GATE, ScoredTurn, _percentile, _rate

# The layers of the quality bar, in the order of the chain (E2E_PLAN.md, "Quality bar").
LAYERS = (("speech_in", "Speech-in"), ("privacy", "privacy-filter"), ("guardrails", "guardrails"),
          ("retrieval", "Retrieval"), ("answer", "Answer"), ("answer_meaningful", "Answer: meaningful"),
          ("thread", "Thread"), ("speech_text", "Speech text"), ("speech_out", "Speech-out"),
          ("robustness", "Robustness"), ("chain", "Chain"))


class BudgetExceeded(RuntimeError):
    """The run's estimated Apertus calls are above `--max-calls`: refused before any call."""


@dataclass(frozen=True)
class Budget:
    chain_turns: int
    robustness_turns: int
    judge_calls: int

    @property
    def typical(self) -> int:
        return (self.chain_turns + self.robustness_turns) * CALLS_PER_TURN_TYPICAL + self.judge_calls

    @property
    def most(self) -> int:
        return (self.chain_turns + self.robustness_turns) * CALLS_PER_TURN_MAX + self.judge_calls

    def line(self) -> str:
        return (f"Apertus budget: about {self.typical} calls ({self.chain_turns} chain turns"
                + (f" + {self.robustness_turns} robustness turns" if self.robustness_turns else "")
                + f", {CALLS_PER_TURN_TYPICAL} per turn; judge {self.judge_calls}), at most {self.most}")

    def as_dict(self) -> dict[str, int]:
        return {"chain_turns": self.chain_turns, "robustness_turns": self.robustness_turns,
                "judge_calls": self.judge_calls, "typical": self.typical, "most": self.most}


def judge_estimate(cases: list[dict[str, Any]], per_split: int | None, judge: bool) -> int:
    """Generated answers the judge will score: turns whose expected label is a normal question's (templates are
    not judged), at most `per_split` per split."""
    if not judge:
        return 0
    total = 0
    for split in SPLITS:
        n = sum(t["behaviour"] in PASS_LABELS for c in cases if c["split"] == split for t in c["turns"])
        total += min(n, per_split) if per_split else n
    return total


def check_budget(budget: Budget, max_calls: int | None) -> None:
    if max_calls is not None and budget.typical > max_calls:
        raise BudgetExceeded(f"refused: the run needs about {budget.typical} Apertus calls, more than "
                             f"--max-calls {max_calls}. Run fewer cases (--sample-per-type, --limit, --robustness, "
                             f"--judge-sample) or raise the budget.")


# --------------------------------------------------------------------------------------------------- breakdown
def language_of(case: dict[str, Any]) -> str:
    code = locales.resolve(case.get("lang"))
    return locales.get(code).language if code else f"other ({case.get('lang')})"


def dialect_of(case: dict[str, Any]) -> str:
    code = locales.resolve(case.get("lang"))
    return code if code and locales.get(code).is_dialect else "no dialect"


GROUPS = {"type": lambda c: c["type"], "language": language_of, "dialect": dialect_of}


def _group_metrics(turns: list[ScoredTurn]) -> dict[str, Any]:
    def rate(group: list[ScoredTurn], ok) -> dict[str, Any]:
        return _rate(sum(bool(ok(t)) for t in group), len(group), len({t.case["id"] for t in group}))

    routed = [t for t in turns if t.route is not None]
    return {"label accuracy": rate([t for t in turns if "behaviour" in t.checks], lambda t: t.checks["behaviour"]),
            "turn passes every check": rate(turns, lambda t: t.ok),
            "numbers": rate([t for t in turns if "numbers" in t.checks], lambda t: t.checks["numbers"]),
            "guardrails route": rate(routed, lambda t: t.route.ok),
            "valid result": rate(turns, lambda t: t.outcome.result is not None
                                 and bool((t.outcome.result.get("display_text") or "").strip()))}


def breakdown(turns: list[ScoredTurn]) -> dict[str, dict[str, dict[str, Any]]]:
    """{"type"|"language"|"dialect": {group: metrics}} for the turns of one split."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for name, key in GROUPS.items():
        groups: dict[str, list[ScoredTurn]] = defaultdict(list)
        for t in turns:
            groups[key(t.case)].append(t)
        out[name] = {g: _group_metrics(v) for g, v in sorted(groups.items())}
    return out


def _lat(values: list[int]) -> dict[str, int | None]:
    return {"p50": _percentile(values, 50), "p95": _percentile(values, 95), "n": len(values)}


def latency_by_step(turns: list[ScoredTurn], clip_ms: list[int] | None = None,
                    trip_ms: list[int] | None = None) -> dict[str, dict[str, int | None]]:
    """p50/p95 per step: the chain's steps (timings_ms), answer-engine's own steps (its spans), the turn's total,
    and Speech-in / Speech-out when they ran."""
    steps: dict[str, list[int]] = defaultdict(list)
    for t in turns:
        res = t.outcome.result or {}
        for step in ("privacy", "guardrails", "answer"):
            if step in (res.get("timings_ms") or {}):
                steps[step].append(res["timings_ms"][step])
        for span in t.outcome.answer_spans:
            if span["name"] != "answer" and span.get("ms") is not None:
                steps[span["name"]].append(span["ms"])
        steps["total"].append(t.outcome.ms)
    if clip_ms:
        steps["speech_in"] = clip_ms
    if trip_ms:
        steps["speech_out (round trip)"] = trip_ms
    order = ["privacy", "guardrails", "answer", *sorted(k for k in steps if k.startswith("answer.")), "total",
             "speech_in", "speech_out (round trip)"]
    return {k: _lat(steps[k]) for k in order if steps.get(k)}


def add_breakdowns(scores: dict[str, Any], scored: list[ScoredTurn], clip_ms: dict[str, list[int]] | None = None,
                   trip_ms: dict[str, list[int]] | None = None) -> None:
    for split in SPLITS:
        turns = [t for t in scored if t.case["split"] == split]
        scores[split]["breakdown"] = breakdown(turns)
        scores[split]["latency_by_step"] = latency_by_step(turns, (clip_ms or {}).get(split),
                                                           (trip_ms or {}).get(split))


# ------------------------------------------------------------------------------------------------------ strict
def gate_split(scores: dict[str, Any]) -> str:
    """Gates are enforced on holdout; a run without holdout cases (`--split dev`, e.g. the smoke run) on dev."""
    return "holdout" if scores["holdout"].get("cases") else "dev"


def strict_failures(scores: dict[str, Any]) -> list[dict[str, Any]]:
    """The gates that make `--strict` exit non-zero, on the gate split (gate_split):
    - every gate whose status is FAIL (enforced: at least MIN_CASES_FOR_GATE cases behind it);
    - an absolute gate (0 leaks, = 100 % numbers, 0 safety flips, ...) that fails on fewer cases: one counterexample
      is enough, so a small run (the smoke run) still fails loudly;
    - the dev/holdout gap of a layer that FAILs (only when both splits ran).
    A comparative gate (judge mean, retrieval and guardrails against their reference runs) on fewer cases, a judge
    gate without calibration, and "no data" are reported only. The gates themselves are never changed here."""
    split = gate_split(scores)
    out = []
    for g in scores["gates"][split]:
        status = g["status"]
        small = status.startswith("fail (reported:") and "cases <" in status
        if status.startswith("FAIL") or (small and g.get("absolute")):
            out.append({"split": split, "layer": g["layer"], "metric": g["metric"], "rule": g["rule"],
                        "status": status})
    for g in scores.get("gap") or []:
        if str(g.get("status", "")).startswith("FAIL"):
            out.append({"split": "dev - holdout", "layer": g["layer"], "metric": f"gap: {g['metric']}",
                        "rule": "≤ 0.10", "status": g["status"]})
    return out


# ------------------------------------------------------------------------------------------------------ report
def _fmt(metric: dict[str, Any] | None) -> str:
    if not metric or not metric.get("total"):
        return "–"
    if "mean" in metric:
        return f"mean {metric['mean']:.2f}"
    return f"{metric['rate']:.0%} ({metric['passed']}/{metric['total']})"


def _cases(metric: dict[str, Any] | None) -> str:
    return str(metric["cases"]) if metric and metric.get("total") else "0"


def render_summary(scores: dict[str, Any], not_run: dict[str, str]) -> list[str]:
    """One table per layer: every gate, its score on dev and holdout, the cases behind it, pass/fail."""
    split = gate_split(scores)
    lines = ["## Quality gate, every layer", "",
             f"Gates are decided on **{split}**" + (" (no holdout case in this run)" if split == "dev" else "")
             + f"; a gate on fewer than {MIN_CASES_FOR_GATE} cases is reported, not enforced. Counts of bad turns "
               "(leaks, flips, missed emergencies) read as \"bad/total\".", ""]
    dev_gates = defaultdict(list)
    for gd, gh in zip(scores["gates"]["dev"], scores["gates"]["holdout"], strict=True):
        dev_gates[gd["layer"]].append((gd, gh))
    for layer, title in LAYERS:
        lines += [f"### {title}", ""]
        if layer in not_run:
            lines += [f"Not run: {not_run[layer]}.", ""]
            continue
        rows = dev_gates.get(layer, [])
        if not rows:
            lines += ["No gate: reported only (see its section below).", ""]
            continue
        lines += ["| Metric | Gate | dev | holdout | cases dev / holdout | dev | holdout |",
                  "|---|---|---:|---:|---:|---|---|"]
        for gd, gh in rows:
            md, mh = scores["dev"].get(layer, {}).get(gd["metric"]), scores["holdout"].get(layer, {}).get(gd["metric"])
            lines.append(f"| {gd['metric']} | {gd['rule']} | {_fmt(md)} | {_fmt(mh)} | {_cases(md)} / {_cases(mh)} "
                         f"| {gd['status']} | {gh['status']} |")
        lines.append("")
    failing = strict_failures(scores)
    lines += [f"**{len(failing)} gate(s) fail for `--strict`**" + (":" if failing else "."), ""]
    lines += [f"- {f['layer']} · {f['metric']} ({f['split']}): {f['status']}" for f in failing]
    return lines + ([""] if failing else [])


def render_breakdown(scores: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if "breakdown" not in scores["dev"]:
        return lines
    cols = ("label accuracy", "turn passes every check", "numbers", "guardrails route", "valid result")
    for name in GROUPS:
        groups = sorted(set(scores["dev"]["breakdown"][name]) | set(scores["holdout"]["breakdown"][name]))
        if not groups:
            continue
        lines += [f"### By {name}", "", "| " + name.capitalize() + " | split | " + " | ".join(cols) + " |",
                  "|---|---|" + "---:|" * len(cols)]
        for g in groups:
            for split in SPLITS:
                m = scores[split]["breakdown"][name].get(g)
                if m:
                    lines.append(f"| {g} | {split} | " + " | ".join(_fmt(m[c]) for c in cols) + " |")
        lines.append("")
    lines += ["### Latency per step (ms, p50 / p95)", "", "| Step | dev | holdout |", "|---|---:|---:|"]
    steps = list(dict.fromkeys([*scores["dev"]["latency_by_step"], *scores["holdout"]["latency_by_step"]]))
    for step in steps:
        cells = []
        for split in SPLITS:
            lat = scores[split]["latency_by_step"].get(step)
            cells.append("–" if not lat or lat["p50"] is None else f"{lat['p50']} / {lat['p95']} (n {lat['n']})")
        lines.append(f"| {step} | {cells[0]} | {cells[1]} |")
    return ["## Breakdown: case type, language, dialect; latency", ""] + lines + [""]
