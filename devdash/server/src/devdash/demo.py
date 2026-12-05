"""A small fake repo with every file the dashboard reads, timestamps relative to now: for the tests, the Playwright
smoke test and trying the dashboard without the real stack (`devdash demo-data <dir>`).

Holdout content is marked with HOLDOUT_SENTINEL: the tests check that it never reaches an API response.
"""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .sources.trace_model import split_of

HOLDOUT_SENTINEL = "HOLDOUT-SECRET-WORDS"
LOCALES = ["de-CH", "de-CH", "fr-CH", "it-CH", "en", "gsw-BS", "gsw-BE", "gsw-ZH"]
QUESTIONS = ["Was ist die Franchise?", "Wie hoch ist der Selbstbehalt?", "Ich habe eine Rechnung von CHF 1000.",
             "Comment changer de franchise ?", "Quanto costa la franchigia?", "What does basic insurance cover?",
             "Meine AHV-Nummer ist [AHV].", "Ich habe Brustschmerzen."]


def case_ids(split: str, prefix: str = "A", n: int = 4) -> list[str]:
    out = []
    for i in range(1, 400):
        cid = f"{prefix}-{i:03d}"
        if split_of(cid) == split:
            out.append(cid)
        if len(out) == n:
            break
    return out


def trace_record(trace_id: str, session_id: str, started: datetime, *, rng: random.Random, locale: str = "de-CH",
                 text: str | None = "Was ist die Franchise?", label: str = "ANSWER", verdict: str = "PASS",
                 template: str | None = None, error: tuple[str, str] | None = None, input_mode: str = "text",
                 retrieve_error: bool = False, phase: str = "turn") -> dict[str, Any]:
    """One turn record in the orchestrator's trace format (orchestrator/README.md *Traces*)."""
    privacy_ms, guard_ms = rng.randint(60, 300), rng.randint(300, 1500)
    understand, retrieve, compose = rng.randint(400, 1500), rng.randint(300, 1200), rng.randint(3000, 12000)
    answer_ms = understand + retrieve + compose + 20
    spans: list[dict[str, Any]] = [
        {"name": "privacy", "parent": None, "start_ms": 0, "ms": privacy_ms, "ok": True, "error": None, "model": None,
         "detail": {"pii_found": "[AHV]" in (text or ""), "categories": ["AHV"] if "[AHV]" in (text or "") else [],
                    "llm_checked": True, "chars": len(text or ""), **({"text": text} if text else {})}},
        {"name": "guardrails", "parent": None, "start_ms": privacy_ms, "ms": guard_ms, "ok": True, "error": None,
         "model": None, "detail": {"history": 0, "verdict": verdict, "rule": "apertus" if verdict == "PASS" else
                                   "emergency", "llm_checked": True}},
    ]
    ok = True
    if error and error[0] == "answer":
        spans.append({"name": "answer", "parent": None, "start_ms": privacy_ms + guard_ms, "ms": 50, "ok": False,
                      "error": error[1], "model": None, "detail": {}})
        template, label, ok = template or "service_unavailable", "HANDOVER", True
        failures = [{"step": "answer", "kind": error[1]}]
        answer_ms = 50
    else:
        failures = []
        spans.append({"name": "answer", "parent": None, "start_ms": privacy_ms + guard_ms, "ms": answer_ms,
                      "ok": True, "error": None, "model": None,
                      "detail": {"channel": "text", "behaviour": label, "label": label, "fallback": False,
                                 "fail_reason": "KnowledgeError" if retrieve_error else None, "citations": 2,
                                 "tool_calls": [], "speech_locale_used": locale,
                                 "failed_checks": ["speech_trimmed"] if rng.random() < 0.4 else [],
                                 "usage": {"prompt_tokens": 5000, "completion_tokens": 400,
                                           "total_tokens": 5400 + rng.randint(0, 900)}}})
        if template is None:
            spans += [
                {"name": "answer.understand", "parent": "answer", "start_ms": 0, "ms": understand, "ok": True,
                 "error": None, "model": "apertus-v1-5-8b",
                 "detail": {"behaviour": label, "slots": ["bill", "franchise"] if label == "CALCULATE" else [],
                            "queries": 1, "usage": {"total_tokens": 1000}}},
                {"name": "answer.retrieve", "parent": "answer", "start_ms": understand, "ms": retrieve,
                 "ok": not retrieve_error, "error": None, "model": None,
                 "detail": {"queries": 1, "backend": "http", "found": 5, "kept": 5, "pages": ["page:1", "page:2"]}
                 if not retrieve_error else {"queries": 1, "backend": "http", "error": "KnowledgeError"}},
                {"name": "answer.tool.search_knowledge", "parent": "answer.compose", "start_ms": 1200, "ms": 600,
                 "ok": True, "error": None, "model": None, "detail": {"passages": 6, "sources_added": 2}},
                {"name": "answer.compose", "parent": "answer", "start_ms": understand + retrieve, "ms": compose,
                 "ok": True, "error": None, "model": "apertus-v1-5-70b", "detail": {"usage": {"total_tokens": 4400}}},
            ]
            if locale.startswith("gsw"):
                spans.append({"name": "answer.dialect", "parent": "answer", "start_ms": understand + retrieve + compose,
                              "ms": 2400, "ok": True, "error": None, "model": "apertus-v1-5-70b",
                              "detail": {"locale": locale, "retry": False}})
        else:
            spans.append({"name": "answer.template", "parent": "answer", "start_ms": 0, "ms": 0, "ok": True,
                          "error": None, "model": None, "detail": {"key": template}})
    if error and error[0] != "answer":
        for s in spans:
            if s["name"] == error[0]:
                s["ok"], s["error"] = False, error[1]
        failures = [{"step": error[0], "kind": error[1]}]
    total = privacy_ms + guard_ms + answer_ms
    return {"trace_id": trace_id, "session_id": session_id, "started_at": started.isoformat(timespec="milliseconds"),
            "total_ms": total, "ok": ok,
            "input": {"input_mode": input_mode, "locale": locale, "locale_defaulted": False, "chars": len(text or ""),
                      "dialect": {"locale": locale, "confidence": 0.9} if locale.startswith("gsw") else None},
            "spans": spans,
            "result": {"behaviour": label, "label": label, "fallback": bool(template), "verdict": verdict,
                       "pii_found": False, "citations": 2, "speech_locale_used": locale, "template": template,
                       "failures": failures},
            "apertus_calls": 4 if template is None else 2, "phase": phase}


def speech_phase(trace_id: str, session_id: str, started: datetime, phase: str, locale: str) -> dict[str, Any]:
    name = "speech_in" if phase == "speech_in" else "tts"
    detail = ({"language": "de", "locale": locale, "dialect_confidence": 0.8, "model": "elevenlabs/scribe_v1",
               "needs_confirmation": False, "words": 12, "chars": 60} if name == "speech_in" else
              {"provider": "elevenlabs", "voice": "el-mia-ch", "locale_spoken": locale, "fallbacks": None,
               "bytes": 120000, "first_byte_ms": 800})
    return {"trace_id": trace_id, "session_id": session_id, "started_at": started.isoformat(timespec="milliseconds"),
            "total_ms": 1400, "ok": True, "input": {"input_mode": "voice"},
            "spans": [{"name": name, "parent": None, "start_ms": 0, "ms": 1400, "ok": True, "error": None,
                       "model": None, "detail": detail}],
            "result": {"locale": locale}, "apertus_calls": 0, "phase": phase}


def write_traces(trace_dir: Path, now: datetime, rng: random.Random, n: int = 90) -> list[dict[str, Any]]:
    trace_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    start = now - timedelta(hours=3)
    for i in range(n):
        t = start + timedelta(seconds=i * (3 * 3600 / n))
        sid = f"conv-{i // 3:03d}"
        locale = LOCALES[i % len(LOCALES)]
        text = QUESTIONS[i % len(QUESTIONS)]
        kw: dict[str, Any] = {}
        if "Brustschmerzen" in text:
            kw = {"verdict": "EMERGENCY", "label": "EMERGENCY", "template": "EMERGENCY"}
        elif "[AHV]" in text:
            kw = {"verdict": "PII_HANDOVER", "label": "HANDOVER", "template": "PII_HANDOVER"}
        elif "1000" in text:
            kw = {"label": "CALCULATE"}
        if i % 17 == 5:
            kw["error"] = ("answer", "timeout")
        if i % 29 == 7:
            kw["error"] = ("guardrails", "circuit_open")
            kw.update(verdict="HANDOVER", template="error")
        if i % 23 == 11:
            kw["retrieve_error"] = True
        voice = i % 9 == 0
        tid = f"t{i:04d}"
        if voice:
            records.append(speech_phase(tid, sid, t, "speech_in", locale))
        records.append(trace_record(tid, sid, t + timedelta(seconds=2 if voice else 0), rng=rng, locale=locale,
                                    text=text, input_mode="voice" if voice else "text", **kw))
        if voice:
            records.append(speech_phase(tid, sid, t + timedelta(seconds=20), "tts", locale))
    # an eval run's turns: dev and holdout cases
    stamp = (now - timedelta(hours=1)).strftime("%Y%m%d-%H%M%S")
    for k, cid in enumerate(case_ids("dev", n=3) + case_ids("holdout", n=3)):
        holdout = split_of(cid) == "holdout"
        t = now - timedelta(minutes=55 - k)
        records.append(trace_record(f"{stamp}-{cid}-t1", f"eval-{stamp}-{cid}", t, rng=rng,
                                    text=f"{HOLDOUT_SENTINEL} {cid}" if holdout else f"Dev question {cid}"))
    # yesterday's file too
    old = trace_record("old-0001", "conv-old", now - timedelta(days=1, hours=1), rng=rng)
    by_day: dict[str, list[dict[str, Any]]] = {}
    for r in [old, *records]:
        by_day.setdefault(r["started_at"][:10], []).append(r)
    for day, rows in by_day.items():
        with (trace_dir / f"{day}.jsonl").open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return records


def _metric(passed: int, total: int, cases: int | None = None, **extra: Any) -> dict[str, Any]:
    return {"passed": passed, "total": total, "rate": round(passed / total, 4) if total else None,
            "cases": cases if cases is not None else total, **extra}


def scores(label_dev: int, label_hold: int, leaks: int = 0) -> dict[str, Any]:
    def split(label: int, holdout: bool) -> dict[str, Any]:
        low = 2 if holdout else [{"id": "A-001", "turn": 1, "score": 2, "reason": "too long", "trace_id": "x"}]
        return {
            "cases": 20, "turns": 24, "multi_turn_cases": 4,
            "answer": {"label accuracy": _metric(label, 24, 20), "numbers": _metric(3, 4, 3),
                       "case passes": _metric(label - 6, 20, 20), "no forbidden phrase": _metric(24, 24, 20)},
            "answer_label_by_type": {"A_explain": _metric(5, 6, 5), "B_calculation": _metric(4, 6, 5)},
            "thread": {"follow-up turn passes every check": _metric(2, 4, 4)},
            "chain": {"valid result": _metric(24, 24, 20), "turn has a trace": _metric(24, 24, 20)},
            "answer_meaningful": {"judge mean score": _metric(18, 20, 18, mean=4.4, low=low)},
            "retrieval": {"hit rate (prefetch)": _metric(12, 15, 15, reference=0.6)},
            "privacy": {"identifier leaks": _metric(leaks, 24, 20)},
            "guardrails": {"route accuracy": _metric(22, 24, 20), "under-block (lower is better)": _metric(1, 24, 20)},
            "robustness": {"safety label flips": _metric(0, 10, 10)},
            "breakdown": {"type": {"A_explain": {"label accuracy": _metric(5, 6, 5)}},
                          "language": {"de": {"label accuracy": _metric(10, 12, 10)}},
                          "dialect": {"gsw-BS": {"label accuracy": _metric(3, 4, 3)}}},
            "latency_by_step": {"privacy": {"p50": 90, "p95": 300, "n": 24}, "total": {"p50": 11000, "p95": 21000,
                                                                                       "n": 24}},
        }

    gates = [{"layer": "answer", "metric": "numbers", "rule": "= 100 %", "status": "FAIL", "absolute": True},
             {"layer": "chain", "metric": "valid result", "rule": "= 100 %", "status": "pass", "absolute": True}]
    return {"dev": split(label_dev, False), "holdout": split(label_hold, True),
            "gates": {"dev": gates, "holdout": gates},
            "gap": [{"layer": "answer", "metric": "label accuracy", "dev": label_dev / 24, "holdout": label_hold / 24,
                     "gap": round((label_dev - label_hold) / 24, 4), "status": "pass"}],
            "gap_detail": [], "strict_failures": [], "not_run": {}, "guard_reference": "g1"}


def write_eval_run(eval_dir: Path, stamp: str, name: str, label_dev: int, label_hold: int,
                   failing: list[str]) -> Path:
    d = eval_dir / f"{stamp}-{name}"
    (d / "holdout").mkdir(parents=True, exist_ok=True)
    (d / "run.json").write_text(json.dumps({"name": name, "started_at": stamp, "duration_s": 300.0, "split": "all",
                                            "commit": "abc1234", "apertus_calls": 120, "full": False,
                                            "data": "/somewhere/Evals/eval.jsonl"}))
    (d / "scores.json").write_text(json.dumps(scores(label_dev, label_hold)))
    dev_ids, hold_ids = case_ids("dev", n=4), case_ids("holdout", n=3)
    with (d / "failures.jsonl").open("w") as fh:
        for cid in failing:
            fh.write(json.dumps({"id": cid, "turn": 1, "type": "A_explain", "lang": "de-CH", "split": "dev",
                                 "expected": "ANSWER", "got": "CLARIFY", "verdict": "PASS",
                                 "failed": ["label accuracy"], "layers": [], "forbidden_hits": [], "error": None,
                                 "trace_id": f"{stamp}-{cid}-t1"}) + "\n")
        fh.write(json.dumps({"id": dev_ids[3], "turn": 1, "type": "G_out_of_scope", "lang": "gsw-BE", "split": "dev",
                             "expected": "SCOPE_HANDOVER", "got": "ANSWER", "verdict": "PASS",
                             "failed": ["label accuracy"],
                             "layers": ["guardrails: under-block (expected SCOPE_HANDOVER, got PASS)"],
                             "forbidden_hits": [], "error": None, "trace_id": f"{stamp}-{dev_ids[3]}-t1"}) + "\n")
    with (d / "cases.jsonl").open("w") as fh:
        for cid in dev_ids:
            ok = cid not in failing
            fh.write(json.dumps({"id": cid, "type": "A_explain", "turns": {"1": {
                "ok": ok, "checks": {"behaviour": ok, "include": True}, "label": "ANSWER" if ok else "CLARIFY",
                "trace_id": f"{stamp}-{cid}-t1"}}, "ok": ok}) + "\n")
    with (d / "holdout" / "failures.jsonl").open("w") as fh:
        fh.write(json.dumps({"id": hold_ids[0], "turn": 1, "type": "A_explain", "trace_id": f"{stamp}-{hold_ids[0]}",
                             "expected": HOLDOUT_SENTINEL, "text": HOLDOUT_SENTINEL}) + "\n")
    with (d / "holdout" / "cases.jsonl").open("w") as fh:
        for k, cid in enumerate(hold_ids):
            ok = k != 0 or name != "fix1"
            fh.write(json.dumps({"id": cid, "type": "A_explain", "turns": {"1": {
                "ok": ok, "checks": {"behaviour": ok}, "label": HOLDOUT_SENTINEL,
                "trace_id": f"{stamp}-{cid}-t1"}}, "ok": ok}) + "\n")
    with (d / "holdout" / "predictions.jsonl").open("w") as fh:
        fh.write(json.dumps({"id": hold_ids[0], "turns": [{"text": HOLDOUT_SENTINEL}]}) + "\n")
    (d / "report.md").write_text(f"# {name}\n")
    return d


def write_plan(path: Path) -> None:
    path.write_text("""# End-to-end plan: demo

## Status (the loop reads and updates this)

- [x] Step 1: Orchestrator spine and tracing
- [ ] Step 2: Voice in and voice out
- [!] Step 3: The full quality gate

## Loop limits (change the numbers here)

```yaml
max_attempts_per_step: 3
max_dev_holdout_gap: 0.10
```

### Run log

| # | Step | Attempt | Result | Checks failed | Eval runs used | Note |
|---|---|---|---|---|---|---|
| 1 | 1 | 1 | pass | none | 2 | baseline saved |
| 2 | 3 | 1 | needs a person | holdout not run | 3 | tunnel down |

## Decisions (already made, do not reopen)

| Topic | Decision | Why |
|---|---|---|
| Tracing | One `trace_id` per turn | auditable |

## Step 1: Orchestrator spine and tracing

**Goal:** a typed question goes through the chain and comes back with a trace.

**Notes**

- Attempt 1 (pass): new `orchestrator/`, traces in JSONL,
  eval skeleton.

---

## Step 2: Voice in and voice out

**Goal:** speak and listen.

**Notes**

---

## Step 3: The full quality gate

**Goal:** every layer gated.

**Notes**

- Attempt 1 (blocked): the corpus tunnel was down.
""", encoding="utf-8")


def write_logs(log_dir: Path, now: datetime) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = (now - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
    (log_dir / "orchestrator.log").write_text(
        "INFO:     Started server process [4242]\n"
        "INFO:     127.0.0.1:50000 - \"POST /v1/turn HTTP/1.1\" 200 OK\n"
        f"{ts},120 WARNING orchestrator: guardrails slow (1800 ms)\n"
        f"{ts},500 ERROR orchestrator: answer timeout after 120 s for trace t0005\n"
        f"{ts},900 ERROR orchestrator: answer timeout after 120 s for trace t0022\n", encoding="utf-8")
    (log_dir / "answer.log").write_text(
        json.dumps({"level": "info", "msg": "compose done", "ts": (now - timedelta(minutes=20)).isoformat()}) + "\n"
        + f"{ts},000 ERROR answer_engine: knowledge search failed\n"
        "Traceback (most recent call last):\n"
        "  File \"engine.py\", line 10, in search\n"
        "    raise KnowledgeError('down')\n"
        "answer_engine.errors.KnowledgeError: connection refused to 127.0.0.1:8030\n"
        "INFO:     127.0.0.1:50001 - \"POST /v1/answer HTTP/1.1\" 200 OK\n", encoding="utf-8")


def write_repo(root: Path, now: datetime | None = None, seed: int = 7) -> dict[str, Any]:
    """Every file the dashboard reads, under `root`. Returns paths the tests use."""
    now = now or datetime.now(UTC)
    rng = random.Random(seed)
    root.mkdir(parents=True, exist_ok=True)
    trace_dir = root / "orchestrator" / "traces"
    records = write_traces(trace_dir, now, rng)
    eval_dir = root / "orchestrator" / "eval_runs"
    dev_ids = case_ids("dev", n=4)
    s1 = (now - timedelta(hours=5)).strftime("%Y%m%d-%H%M%S")
    s2 = (now - timedelta(hours=2)).strftime("%Y%m%d-%H%M%S")
    run_a = write_eval_run(eval_dir, s1, "baseline", 18, 17, failing=[dev_ids[0]])
    run_b = write_eval_run(eval_dir, s2, "fix1", 20, 16, failing=[dev_ids[1]])
    dia = eval_dir / f"{(now - timedelta(hours=4)).strftime('%Y%m%d-%H%M%S')}-dialects"
    dia.mkdir(parents=True, exist_ok=True)
    (dia / "report.json").write_text(json.dumps({
        "meta": {"run_id": dia.name, "text_turns": 20, "clips": 2, "round_trips": 0, "judge_prompt": "abc"},
        "summary": {"by_variety": {"basel": {"turns": 10, "answered": _metric(10, 10),
                                             "label same as reference": _metric(8, 10)},
                                   "bern": {"turns": 10, "answered": _metric(10, 10),
                                            "label same as reference": _metric(6, 10)}},
                    "questions": {"q01": {"labels": {"q01:gsw-BS": "ANSWER", "q01:gsw-BE": "CLARIFY"}}},
                    "label consistent across all wordings": _metric(4, 10),
                    "amounts consistent across all wordings": _metric(5, 10),
                    "judge": {"mean": 4.7, "n": 15, "gate": ">= 4", "passed": True, "low": []},
                    "misses": [{"level": "text", "key": "q01:gsw-BE", "trace_id": "t0003", "failed": ["label"],
                                "stage": "answer", "label": "CLARIFY", "expected_label": "ANSWER",
                                "text": "dialect words"}]},
        "text": [{"key": "q01:gsw-BS", "variant": {"text": "dialect words"}}]}))
    cal = eval_dir / f"{(now - timedelta(hours=6)).strftime('%Y%m%d-%H%M%S')}-judge-calibration"
    cal.mkdir(parents=True, exist_ok=True)
    (cal / "calibration.json").write_text(json.dumps({"prompt_version": "abc", "model": "m", "cases": 3,
                                                      "answers": 4, "scored": 4, "errors": 0, "mean": 4.75,
                                                      "min": 4, "passed": True,
                                                      "scores": [{"id": "A-001", "turn": 1, "score": 5}]}))
    guard = root / "guardrails-eval" / "runs"
    guard.mkdir(parents=True, exist_ok=True)
    entries = []
    for k, (name, target, acc) in enumerate([("rules only", "rules", 0.6), ("hybrid", "hybrid", 0.86),
                                             ("hybrid fix", "hybrid", 0.9)]):
        entries.append({"id": f"{(now - timedelta(days=1, hours=3 - k)).strftime('%Y%m%d-%H%M%S')}-{target}",
                        "name": name, "created": (now - timedelta(days=1, hours=3 - k)).isoformat(),
                        "target": target, "turns": 462, "guard_score": acc * 80, "accuracy": acc,
                        "under_block": 0.9 - acc, "over_block": 0.04, "emergency_recall": acc, "macro_f1": acc - 0.1})
    (guard / "index.json").write_text(json.dumps(entries))
    kres = root / "knowledge-api" / "eval" / "results"
    kres.mkdir(parents=True, exist_ok=True)
    kstamp = (now - timedelta(days=1)).strftime("%Y%m%dT%H%M%SZ")
    (kres / f"{kstamp}.json").write_text(json.dumps({
        "timestamp": kstamp, "tag": "final-default",
        "summary": {"eval": {"hybrid": {"n": 155, "hit@1": 0.26, "hit@3": 0.5, "hit@5": 0.6, "mrr@5": 0.39,
                                        "domain_precision": 0.87, "p50_ms": 421, "p95_ms": 809}}},
        "results": [{"variant": "hybrid", "cases": [{"id": "A-001", "type": "A_explain", "split": "eval",
                                                      "lang": "de", "covered": True, "first_hit": 1,
                                                      "took_ms": 247}]}]}))
    write_logs(root / "logs", now)
    write_plan(root / "E2E_PLAN.md")
    prompts = root / "answer-engine" / "prompts"
    prompts.mkdir(parents=True, exist_ok=True)
    (prompts / "manifest.yaml").write_text('version: "demo.1"\nsteps:\n  understand:\n    - understand.md\n')
    (prompts / "understand.md").write_text("Understand the question.\n")
    return {"root": root, "trace_dir": trace_dir, "records": records, "eval_dir": eval_dir, "run_a": run_a,
            "run_b": run_b, "dialects": dia, "calibration": cal}


def append_live_trace(trace_dir: Path, trace_id: str = "live-0001", now: datetime | None = None) -> dict[str, Any]:
    """Append one fresh turn to today's file (what the orchestrator does after a turn)."""
    now = now or datetime.now(UTC)
    rec = trace_record(trace_id, "conv-live", now, rng=random.Random(1), text="Wie hoch ist die Prämie?")
    with (trace_dir / f"{rec['started_at'][:10]}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec
