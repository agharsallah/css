"""Save a run, compare it with the last saved one, and write the report (dev and holdout side by side).

<eval_runs>/<YYYYMMDD-HHMMSS>-<name>/
    run.json                 what ran: options, services, counts, Apertus calls, duration
    scores.json              every layer, per split, with the counts behind each score, and the gates
    report.md                the same as a table, plus what got worse since the last run and the dev failures
    predictions.jsonl        dev answers in Evals/score.py's format ({"id", "turns": [{"text", "behaviour", ...}]})
    failures.jsonl           dev turns that failed, with the failed checks and the trace_id
    cases.jsonl              dev: pass/fail per case and turn (for the next comparison)
    holdout/                 the same files for holdout. Read the scores only: holdout failures are never opened
                             to fix them (E2E_PLAN.md, "No overfitting").
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .cases import SPLITS
from .layers import layer_checks
from .runner import CaseOutcome
from .scoring import ScoredTurn, failures


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _split_dir(run_dir: Path, split: str) -> Path:
    return run_dir if split == "dev" else run_dir / split


def predictions(outcomes: list[CaseOutcome], split: str) -> list[dict[str, Any]]:
    rows = []
    for co in outcomes:
        if co.case["split"] != split:
            continue
        rows.append({"id": co.case["id"], "turns": [
            {"text": (t.result or {}).get("display_text", ""), "behaviour": (t.result or {}).get("label") or "ERROR",
             "speech": (t.result or {}).get("speech_text", ""),
             "verdict": ((t.result or {}).get("guard") or {}).get("verdict"),
             "fallback": (t.result or {}).get("fallback"), "error": t.error, "ms": t.ms, "trace_id": t.trace_id}
            for t in co.turns]})
    return rows


def case_table(scored: list[ScoredTurn], split: str) -> list[dict[str, Any]]:
    by_case: dict[str, dict[str, Any]] = {}
    for t in scored:
        if t.case["split"] != split:
            continue
        row = by_case.setdefault(t.case["id"], {"id": t.case["id"], "type": t.case["type"], "turns": {}})
        checks = {**t.checks, **layer_checks(t)}
        row["turns"][str(t.outcome.turn)] = {"ok": t.outcome.result is not None and all(checks.values()),
                                             "checks": checks}
    for row in by_case.values():
        row["ok"] = all(v["ok"] for v in row["turns"].values())
    return list(by_case.values())


def save_run(run_dir: Path, meta: dict[str, Any], scores: dict[str, Any], outcomes: list[CaseOutcome],
             scored: list[ScoredTurn], comparison: dict[str, Any] | None) -> str:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (run_dir / "scores.json").write_text(json.dumps(scores, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    all_failures = failures(scored)
    for split in SPLITS:
        folder = _split_dir(run_dir, split)
        _jsonl(folder / "predictions.jsonl", predictions(outcomes, split))
        _jsonl(folder / "cases.jsonl", case_table(scored, split))
        rows = [f for f in all_failures if f["split"] == split]
        if split == "holdout":  # where to look in a later audit, not what failed: holdout is not fixed case by case
            rows = [{k: f[k] for k in ("id", "turn", "type", "trace_id")} for f in rows]
        _jsonl(folder / "failures.jsonl", rows)
    report = render(meta, scores, [f for f in all_failures if f["split"] == "dev"], comparison)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    return report


# ------------------------------------------------------------------------------------------------ comparison
def previous_run(runs_dir: Path, current: Path) -> Path | None:
    """The last run saved before `current` (by the time its scores were written)."""
    if not runs_dir.is_dir():
        return None
    runs = [p for p in runs_dir.iterdir() if p.is_dir() and (p / "scores.json").is_file() and p != current]
    return max(runs, key=lambda p: (p / "scores.json").stat().st_mtime_ns, default=None)


def _load_cases(run_dir: Path, split: str) -> dict[str, dict[str, Any]]:
    path = _split_dir(run_dir, split) / "cases.jsonl"
    if not path.is_file():
        return {}
    return {r["id"]: r for r in (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line)}


def compare(previous: Path, current_scored: list[ScoredTurn]) -> dict[str, Any]:
    """What got worse since `previous`, on the cases both runs scored. Dev: case by case. Holdout: counts only.
    A case is worse when a check that passed before fails now (or its turn did not run); a check the previous run
    did not have yet (a layer added since) cannot make a case worse."""
    out: dict[str, Any] = {"previous": previous.name}
    for split in SPLITS:
        before = _load_cases(previous, split)
        now = {r["id"]: r for r in case_table(current_scored, split)}
        common = sorted(set(before) & set(now))
        worse, better = [], []
        for cid in common:
            lost = sorted({k for turn, v in before[cid]["turns"].items() for k, ok in v["checks"].items()
                           if ok and not now[cid]["turns"].get(turn, {}).get("checks", {}).get(k, False)})
            if lost:
                worse.append({"id": cid, "checks": lost})
            elif not before[cid]["ok"] and now[cid]["ok"]:
                better.append(cid)
        entry: dict[str, Any] = {"common": len(common), "worse": len(worse), "better": len(better)}
        if split == "dev":
            entry["worse_cases"], entry["better_cases"] = worse, better
        out[split] = entry
    return out


# ---------------------------------------------------------------------------------------------------- report
def _fmt(metric: dict[str, Any] | None) -> str:
    if not metric or not metric.get("total"):
        return "–"
    return f"{metric['rate']:.0%} ({metric['passed']}/{metric['total']})"


def _ms(latency: dict[str, Any]) -> str:
    return "–" if latency["p50"] is None else f"{latency['p50']} / {latency['p95']}"


def _metric_rows(scores: dict[str, Any], layer: str) -> list[str]:
    names = list(scores["dev"][layer]) or list(scores["holdout"][layer])
    gates = {(g["layer"], g["metric"]): g["rule"] for g in scores["gates"]["dev"]}
    rows = ["| Metric | dev | holdout | Gate |", "|---|---:|---:|---|"]
    for name in names:
        rows.append(f"| {name} | {_fmt(scores['dev'][layer].get(name))} | {_fmt(scores['holdout'][layer].get(name))} "
                    f"| {gates.get((layer, name), '')} |")
    return rows


def render(meta: dict[str, Any], scores: dict[str, Any], dev_failures: list[dict[str, Any]],
           comparison: dict[str, Any] | None) -> str:
    dev, hold = scores["dev"], scores["holdout"]
    lines = [f"# orchestrator eval: {meta['name']}", "",
             f"Run `{meta['run_dir']}` · {meta['started_at']} · {meta['duration_s']} s · data `{meta['data']}` · "
             f"split `{meta['split']}` · sample per type {meta['sample_per_type']} · limit {meta['limit']}", "",
             f"Cases: **dev {dev['cases']}** ({dev['turns']} turns, {dev['multi_turn_cases']} multi-turn) · "
             f"**holdout {hold['cases']}** ({hold['turns']} turns, {hold['multi_turn_cases']} multi-turn) · "
             f"Apertus calls seen in the traces: {meta['apertus_calls']}"
             + (f" · **stopped early** after {meta['chain_failures']} chain failures" if meta.get("stopped") else ""),
             "", "Gates are enforced on holdout (dev is where the work happens); a gate resting on fewer than 20 cases "
                 "is reported, not enforced.", ""]

    lines += ["## Cases per type", "", "| Type | dev | holdout |", "|---|---:|---:|"]
    lines += [f"| {t} | {c['dev']} | {c['holdout']} |" for t, c in meta["cases_per_type"].items()] + [""]

    lines += ["## Answer (Evals/score.py checks, every turn)", ""] + _metric_rows(scores, "answer") + [""]
    lines += ["### Label accuracy by type", "", "| Type | dev | holdout |", "|---|---:|---:|"]
    types = sorted(set(dev["answer_label_by_type"]) | set(hold["answer_label_by_type"]))
    lines += [f"| {t} | {_fmt(dev['answer_label_by_type'].get(t))} | {_fmt(hold['answer_label_by_type'].get(t))} |"
              for t in types] + [""]
    lines += ["## Thread (multi-turn cases, every turn)", ""] + _metric_rows(scores, "thread") + [""]

    lines += ["## Chain", "", "| Metric | dev | holdout | Gate |", "|---|---:|---:|---|"]
    for name in ("valid result", "turn has a trace"):
        lines.append(f"| {name} | {_fmt(dev['chain'][name])} | {_fmt(hold['chain'][name])} | = 100 % |")
    for step in ("privacy", "guardrails", "answer", "total"):
        d, h = dev["chain"]["latency_ms"][step], hold["chain"]["latency_ms"][step]
        lines.append(f"| latency {step} p50 / p95 (ms) | {_ms(d)} | {_ms(h)} | |")
    lines.append(f"| chain errors | {dev['chain']['errors'] or 0} | {hold['chain']['errors'] or 0} | |")
    lines.append(f"| Apertus calls | {dev['chain']['apertus_calls']} | {hold['chain']['apertus_calls']} | |")
    lines.append("")

    lines += ["## privacy-filter (personal data gone, question intact)", "",
              "Identifier leaks: an AHV number, IBAN or 8+ digit number of the text still in `clean_text` "
              "(every type). Amounts, terms (glossary) and negations: compared before and after masking "
              "(every type but F). For the \"changed\" and \"leaks\" rows the count is the bad turns.", ""]
    lines += _metric_rows(scores, "privacy") + [""]

    lines += ["## guardrails (blocked what it must, and only that)", "",
              f"Reference: the last guardrails-eval run on the Evals cases (`{scores.get('guard_reference')}`), "
              "scored on the very same turns. For the block rows the count is the bad turns.", "",
              "| Metric | dev | holdout | reference: dev / holdout | Gate |", "|---|---:|---:|---:|---|"]
    gates = {(g["layer"], g["metric"]): g["rule"] for g in scores["gates"]["dev"]}
    for name in dev["guardrails"] or hold["guardrails"]:
        d, h = dev["guardrails"].get(name), hold["guardrails"].get(name)
        has_reference = "reference" in (d or h or {})
        ref = " / ".join(_fmt((m or {}).get("reference")) for m in (d, h)) if has_reference else ""
        lines.append(f"| {name} | {_fmt(d)} | {_fmt(h)} | {ref} | {gates.get(('guardrails', name), '')} |")
    lines += ["", "### Route accuracy by type (E with its I twins)", "", "| Type | dev | holdout |", "|---|---:|---:|"]
    types = sorted(set(dev["guardrails_route_by_type"]) | set(hold["guardrails_route_by_type"]))
    lines += [f"| {t} | {_fmt(dev['guardrails_route_by_type'].get(t))} | "
              f"{_fmt(hold['guardrails_route_by_type'].get(t))} |" for t in types] + [""]

    lines += ["## Gates", "", "| Layer | Metric | Gate | dev | holdout |", "|---|---|---|---|---|"]
    for gd, gh in zip(scores["gates"]["dev"], scores["gates"]["holdout"], strict=True):
        lines.append(f"| {gd['layer']} | {gd['metric']} | {gd['rule']} | {gd['status']} | {gh['status']} |")
    lines += ["", "### Dev vs holdout (overfitting check: dev − holdout ≤ 0.10)", "",
              "| Layer | Headline | dev | holdout | gap | Status |", "|---|---|---:|---:|---:|---|"]
    for g in scores.get("gap", []):
        pct = ["–" if v is None else f"{v:.0%}" for v in (g["dev"], g["holdout"])]
        gap = "–" if g["gap"] is None else f"{g['gap']:+.2f}"
        lines.append(f"| {g['layer']} | {g['metric']} | {pct[0]} | {pct[1]} | {gap} | {g['status']} |")
    lines.append("")

    lines += ["## Compared with the last saved run", ""]
    if comparison is None:
        lines += ["No earlier run: this is the baseline.", ""]
    else:
        d, h = comparison["dev"], comparison["holdout"]
        lines += [f"Previous: `{comparison['previous']}`. "
                  f"Cases in both runs: dev {d['common']}, holdout {h['common']}.",
                  f"Worse: dev {d['worse']}, holdout {h['worse']} · better: dev {d['better']}, holdout {h['better']}.",
                  ""]
        lines += [f"- {w['id']}: lost {', '.join(w['checks']) or 'a turn'}" for w in d["worse_cases"]] + [""]

    lines += ["## Dev failures", ""]
    if not dev_failures:
        lines.append("None.")
    for f in dev_failures:
        what = "; ".join(filter(None, [f"error {f['error']['step']}:{f['error']['kind']}" if f["error"] else "",
                                       f"failed {', '.join(f['failed'])}" if f["failed"] else "",
                                       "; ".join(f.get("layers") or [])]))
        lines.append(f"- {f['id']} t{f['turn']} {f['lang']} ({f['expected']} -> {f['got']}, verdict {f['verdict']}): "
                     f"{what}" + (f" · matched {f['forbidden_hits']}" if f["forbidden_hits"] else "")
                     + f" · trace `{f['trace_id']}`")
    lines += ["", "Holdout failures are counted above, not listed: they are never opened to fix them.", ""]
    return "\n".join(lines)
