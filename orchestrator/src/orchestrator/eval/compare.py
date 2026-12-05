"""`orchestrator eval --compare <run>`: what got worse against a saved run, case by case and per layer metric.

Case by case: on the cases both runs scored, every check of every turn that passed in `<run>` and fails now (or whose
turn did not run now; a robustness variant this run did not make is skipped):
case id, turn, check, before -> now, and the trace_id to start from. For the label check, before -> now are the
labels. Holdout rows hold ids only (id, turn, trace_id): holdout is never opened to fix it.

Per layer metric: every metric measured in both runs (scores.json), per split, with its direction: most are "higher
is better"; the counts of bad things ("(lower is better)", leaks, changed amounts, missed emergencies, safety flips,
fallbacks) are "lower is better"; a few are neutral (shares that are neither good nor bad) and never "worse".

Works on two saved run folders (cases.jsonl, predictions.jsonl, scores.json), so a new run and an old one compare
the same way as two old ones (`--compare <old> --current <new>`, no new run).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .cases import SPLITS

CHECK_LABEL = "behaviour"
OPTIONAL_CHECK = "robustness "  # checks only some runs make (robustness.case_checks): absent now is not worse
# Metrics where a higher value is worse (counts of bad things), and metrics that are neither better nor worse.
LOWER_IS_BETTER = frozenset({
    "identifier leaks", "amounts changed by masking", "terms changed by masking", "negations changed by masking",
    "missed emergencies", "fail-closed verdicts (HANDOVER)", "fell back to Standard German", "safety label flips",
    "variant failed in the chain"})
NEUTRAL = frozenset({"needs_confirmation", "masked something (not type F)"})
SKIP_KEYS = frozenset({"cases", "turns", "multi_turn_cases", "clips", "variants run"})


def direction(metric: str) -> int:
    """+1: higher is better, -1: lower is better, 0: neutral."""
    if metric in NEUTRAL:
        return 0
    return -1 if metric in LOWER_IS_BETTER or "(lower is better)" in metric else 1


def _split_dir(run_dir: Path, split: str) -> Path:
    return run_dir if split == "dev" else run_dir / split


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _turns(run_dir: Path, split: str) -> dict[str, dict[str, dict[str, Any]]]:
    """case id -> turn -> {"checks", "label", "trace_id"}. Labels and trace ids come from cases.jsonl, or from
    predictions.jsonl for runs saved before they were written there."""
    folder = _split_dir(run_dir, split)
    preds = {p["id"]: p["turns"] for p in _jsonl(folder / "predictions.jsonl")}
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for row in _jsonl(folder / "cases.jsonl"):
        turns = {}
        for n, t in row["turns"].items():
            pred = (preds.get(row["id"]) or [])[int(n) - 1:int(n)]
            pred_turn = pred[0] if pred else {}
            turns[n] = {"checks": t.get("checks", {}), "label": t.get("label", pred_turn.get("behaviour")),
                        "trace_id": t.get("trace_id", pred_turn.get("trace_id"))}
        out[row["id"]] = turns
    return out


def _value(metric: Any) -> float | None:
    if not isinstance(metric, dict) or not metric.get("total"):
        return None
    return metric["mean"] if "mean" in metric else metric.get("rate")


def metric_rows(before: dict[str, Any], now: dict[str, Any]) -> list[dict[str, Any]]:
    """Every layer metric of `now` next to the same metric of `before` (both scores.json), per split."""
    rows = []
    for split in SPLITS:
        for layer, metrics in now.get(split, {}).items():
            if not isinstance(metrics, dict) or layer in SKIP_KEYS:
                continue
            for name, metric in metrics.items():
                value = _value(metric)
                if value is None or name in SKIP_KEYS:
                    continue
                then = _value(before.get(split, {}).get(layer, {}).get(name))
                way = direction(name)
                worse = then is not None and way != 0 and (value - then) * way < 0
                rows.append({"split": split, "layer": layer, "metric": name, "before": then, "now": value,
                             "direction": way, "worse": worse,
                             "total_before": (before.get(split, {}).get(layer, {}).get(name) or {}).get("total"),
                             "total_now": metric.get("total")})
    return rows


def compare_runs(before_dir: Path, now_dir: Path) -> dict[str, Any]:
    """What got worse in `now_dir` against `before_dir` (both saved run folders)."""
    out: dict[str, Any] = {"before": before_dir.name, "now": now_dir.name, "worse_turns": [], "splits": {}}
    for split in SPLITS:
        before, now = _turns(before_dir, split), _turns(now_dir, split)
        common = sorted(set(before) & set(now))
        worse, better = [], 0
        for cid in common:
            lost_any = False
            for n, then in sorted(before[cid].items(), key=lambda kv: int(kv[0])):
                cur = now[cid].get(n)
                for check, ok in sorted(then["checks"].items()):
                    if cur is not None and check.startswith(OPTIONAL_CHECK) and check not in cur["checks"]:
                        continue  # a robustness variant this run did not make: not worse
                    still = bool(cur and cur["checks"].get(check, False))
                    if not ok or still:
                        continue
                    lost_any = True
                    row: dict[str, Any] = {"split": split, "id": cid, "turn": int(n),
                                           "trace_id": (cur or {}).get("trace_id")}
                    if split == "dev":
                        if cur is None:
                            was, is_now = "pass", "not run"
                        elif check == CHECK_LABEL:
                            was, is_now = str(then["label"]), str(cur["label"])
                        else:
                            was, is_now = "pass", "fail"
                        row |= {"check": check, "before": was, "now": is_now,
                                "trace_id_before": then.get("trace_id")}
                    worse.append(row)
            if not lost_any and all(all(t["checks"].values()) for t in now[cid].values()) and not all(
                    all(t["checks"].values()) for t in before[cid].values()):
                better += 1
        if split == "holdout":  # ids only, one row per turn
            worse = list({(r["id"], r["turn"]): {k: r[k] for k in ("split", "id", "turn", "trace_id")}
                          for r in worse}.values())
        out["worse_turns"] += worse
        out["splits"][split] = {"common": len(common), "worse_rows": len(worse),
                                "worse_cases": len({r["id"] for r in worse}), "better_cases": better}
    scores_before, scores_now = before_dir / "scores.json", now_dir / "scores.json"
    rows = metric_rows(json.loads(scores_before.read_text(encoding="utf-8")),
                       json.loads(scores_now.read_text(encoding="utf-8"))) \
        if scores_before.is_file() and scores_now.is_file() else []
    out["metrics"] = rows
    out["worse_metrics"] = [r for r in rows if r["worse"]]
    out["worse"] = bool(out["worse_turns"] or out["worse_metrics"])
    return out


def _num(value: float | None, mean: bool) -> str:
    if value is None:
        return "–"
    return f"{value:.2f}" if mean else f"{value:.0%}"


def render(result: dict[str, Any]) -> list[str]:
    d, h = result["splits"]["dev"], result["splits"]["holdout"]
    lines = [f"## What got worse against `{result['before']}`", "",
             f"Cases in both runs: dev {d['common']}, holdout {h['common']}. Worse: dev {d['worse_cases']} cases "
             f"({d['worse_rows']} checks), holdout {h['worse_cases']} cases ({h['worse_rows']} turns) · better: dev "
             f"{d['better_cases']}, holdout {h['better_cases']} · layer metrics worse: "
             f"{len(result['worse_metrics'])} of {sum(r['before'] is not None for r in result['metrics'])}.", ""]
    dev_rows = [r for r in result["worse_turns"] if r["split"] == "dev"]
    if dev_rows:
        lines += ["| Case | Turn | Check | before → now | trace_id |", "|---|---:|---|---|---|"]
        lines += [f"| {r['id']} | {r['turn']} | {r['check']} | {r['before']} → {r['now']} | `{r['trace_id']}` |"
                  for r in dev_rows] + [""]
    hold_rows = [r for r in result["worse_turns"] if r["split"] == "holdout"]
    if hold_rows:
        lines += ["Holdout turns that got worse (ids only, never opened to fix them): "
                  + ", ".join(f"{r['id']} t{r['turn']}" for r in hold_rows), ""]
    if result["worse_metrics"]:
        lines += ["| Split | Layer | Metric | before | now |", "|---|---|---|---:|---:|"]
        for r in result["worse_metrics"]:
            mean = "mean" in r["metric"]
            lines.append(f"| {r['split']} | {r['layer']} | {r['metric']} | {_num(r['before'], mean)} "
                         f"({r['total_before']}) | **{_num(r['now'], mean)}** ({r['total_now']}) |")
        lines.append("")
    if not result["worse"]:
        lines += ["Nothing got worse.", ""]
    return lines
