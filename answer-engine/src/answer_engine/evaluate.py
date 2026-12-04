"""`answer-engine eval`: run the engine on Evals cases and score the answers with Evals/score.py.

Cases: types A (explain), B (calculation), C (clarify), D (recommendation), I (boundary) from Evals/all_cases.jsonl,
split "eval" by default (never the few-shot split the prompts use). Multi-turn cases go through one session.
The text sent is the turn's `std_de` (what Speech-in produces for Swiss German) or the user text.

Guard modes: "oracle" (default) sends the expected guardrail verdict for turns whose label is a guardrail verdict
(e.g. a SCOPE_HANDOVER follow-up), PASS otherwise: the Brain is tested on its own, as if the guardrails were perfect.
"pass" sends PASS for every turn.

Output (eval_runs/<timestamp>/): predictions.jsonl (score.py format: {"id", "turns": [{"text", "behaviour"}]}, with
extra keys for review), results.jsonl (full answers and traces), summary.md (scores on the cases that ran),
score_report.md (score.py's own report; it also lists every case that was not run as missing).
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from .engine import AnswerEngine
from .models import AnswerRequest, GuardInfo
from .settings import ROOT

EVALS = ROOT.parent / "Evals"
GUARD_VERDICTS = {"EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE", "DISCLOSE"}


def load_cases(types: str = "ABCDI", split: str = "eval", ids: list[str] | None = None) -> list[dict[str, Any]]:
    cases = [json.loads(line) for line in (EVALS / "all_cases.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    if ids:
        wanted = set(ids)
        return [c for c in cases if c["id"] in wanted]
    return [c for c in cases if c["type"][0] in types and (split == "all" or c["split"] == split)]


def sample(cases: list[dict[str, Any]], limit: int | None) -> list[dict[str, Any]]:
    """Round-robin over types, so a small limit still covers every type (deterministic order)."""
    if not limit or limit >= len(cases):
        return cases
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in cases:
        by_type[c["type"]].append(c)
    out: list[dict[str, Any]] = []
    while len(out) < limit:
        for t in sorted(by_type):
            if by_type[t] and len(out) < limit:
                out.append(by_type[t].pop(0))
    return out


def run_eval(engine: AnswerEngine, cases: list[dict[str, Any]], out_dir: Path, guard_mode: str = "oracle",
             split: str = "eval", echo=print) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    preds, results = [], []
    for i, case in enumerate(cases, 1):
        session = f"eval-{case['id']}-{uuid.uuid4().hex[:6]}"
        turns = []
        for t_index, turn in enumerate(case["turns"]):
            verdict = turn["behaviour"] if guard_mode == "oracle" and turn["behaviour"] in GUARD_VERDICTS else "PASS"
            request = AnswerRequest(text=turn.get("std_de") or turn["user"], locale=case["lang"], session_id=session,
                                    guard=GuardInfo(verdict=verdict), trace_id=f"{case['id']}-{t_index + 1}")
            started = time.perf_counter()
            result = engine.answer(request)
            ms = int((time.perf_counter() - started) * 1000)
            turns.append({"text": result.display_text, "behaviour": result.label, "speech": result.speech_text,
                          "speech_locale": result.speech_locale_used, "expected": turn["behaviour"], "ms": ms,
                          "fallback": result.fallback,
                          "failed_checks": [c.name for c in result.checks if not c.ok]})
            results.append({"id": case["id"], "turn": t_index + 1, "expected": turn["behaviour"],
                            "result": result.model_dump()})
            echo(f"[{i}/{len(cases)}] {case['id']} t{t_index + 1} {case['lang']}: expected {turn['behaviour']}, "
                 f"got {result.label} ({ms} ms){' FALLBACK' if result.fallback else ''}")
        engine.forget(session)
        preds.append({"id": case["id"], "turns": turns})

    pred_file = out_dir / "predictions.jsonl"
    pred_file.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in preds), encoding="utf-8")
    (out_dir / "results.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    summary = summarize(cases, preds, results)
    (out_dir / "summary.md").write_text(summary["markdown"], encoding="utf-8")
    proc = subprocess.run([sys.executable, str(EVALS / "score.py"), str(pred_file), "--split", split, "--out",
                           str(out_dir / "score_report.md")], capture_output=True, text=True)
    summary["score_py_exit"] = proc.returncode
    return summary


def summarize(cases: list[dict[str, Any]], preds: list[dict[str, Any]], results: list[dict[str, Any]]) -> dict:
    """Scores on the cases that ran, with score.py's own per-turn checks."""
    sys.path.insert(0, str(EVALS))
    from score import check_turn  # noqa: E402  (Evals/score.py, standard library only)

    by_id = {p["id"]: p for p in preds}
    checks: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    per_type: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    failures, latencies, fallbacks, dialect_fallbacks, dialect_turns = [], [], 0, 0, 0
    for case in cases:
        pred = by_id[case["id"]]
        case_ok = True
        for i, turn in enumerate(case["turns"]):
            pt = pred["turns"][i]
            res, hits = check_turn(case, turn, pt)
            for k, v in res.items():
                checks[k][0] += v
                checks[k][1] += 1
            ok = all(res.values())
            case_ok &= ok
            latencies.append(pt["ms"])
            fallbacks += pt["fallback"]
            if case["lang"].startswith("gsw"):
                dialect_turns += 1
                dialect_fallbacks += not pt["speech_locale"].startswith("gsw")
            if not ok:
                failures.append(f"{case['id']} t{i + 1} ({turn['behaviour']} -> {pt['behaviour']}): "
                                f"failed {[k for k, v in res.items() if not v]}" + (f" matched {hits}" if hits else ""))
        per_type[case["type"]][0] += case_ok
        per_type[case["type"]][1] += 1
    usage = defaultdict(int)
    for r in results:
        for k, v in (r["result"]["trace"].get("usage") or {}).items():
            usage[k] += v
    lines = ["# answer-engine eval", "", f"Cases: {len(cases)} · turns: {len(latencies)} · templated fallbacks: "
             f"{fallbacks} · dialect turns spoken in Standard German after the check: {dialect_fallbacks}/"
             f"{dialect_turns}", "",
             f"Latency per turn: median {statistics.median(latencies):.0f} ms, max {max(latencies)} ms"
             if latencies else "", f"Tokens: {dict(usage)}", "", "## score.py checks (turns)", "",
             "| Check | Passed | Total | Rate |", "|---|---:|---:|---:|"]
    lines += [f"| {k} | {a} | {n} | {a / n:.0%} |" for k, (a, n) in sorted(checks.items())]
    lines += ["", "## By case type (whole case must pass)", "", "| Type | Passed | Total | Rate |",
              "|---|---:|---:|---:|"]
    lines += [f"| {k} | {a} | {n} | {a / n:.0%} |" for k, (a, n) in sorted(per_type.items())]
    lines += ["", "## Failures", ""] + ([f"- {f}" for f in failures] or ["None."]) + [""]
    return {"markdown": "\n".join(lines), "checks": {k: v for k, v in checks.items()},
            "per_type": dict(per_type), "failures": failures}
