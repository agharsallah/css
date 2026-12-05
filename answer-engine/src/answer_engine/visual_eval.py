"""`answer-engine eval-visual`: is a visual offered when it helps, and only then?

Each turn of a case says what it expects (eval/visual_cases.jsonl):

    must   a visual must be offered, of one of `forms` when given (a calculation that splits a bill, an ask)
    may    either is fine (an explanation where slides could help); counted, never scored
    never  no visual (a definition, one amount, a yes/no, a clarifying question, every guardrails template)

Scores: recall (must turns offered, in an allowed form), form accuracy, the abuse rate (never turns offered: the
number to keep at 0) and the offer rate over every turn (how often the card appears at all). The gate fails when
recall < --min-recall or abuse > --max-abuse (exit 1).

`--evals` adds Evals/all_cases.jsonl with labels derived from the expected behaviour (guard verdicts, CLARIFY,
HANDOVER: never; the rest: may): many turns that must stay without a picture, to measure the abuse rate at scale.

`--generate` also asks extra_generation (EXTRA_GEN_URL, default http://127.0.0.1:8045) for every offered visual, as
the orchestrator does after the answer: its success rate, why it failed, and how long the picture takes after the
answer is ready (it never delays the answer itself).

Turns run as typed text (channel "text": no dialect rendering, which plays no part in the decision). Model calls:
understand + compose per answered turn (+ a repair now and then); `--generate` adds 2-6 per offered visual (writer
8B, guard 70B, repair rounds). Printed before the run.
"""

from __future__ import annotations

import json
import math
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

from .engine import AnswerEngine
from .evaluate import GUARD_VERDICTS, load_cases
from .models import AnswerRequest, GuardInfo
from .settings import ROOT
from .visuals import visual_request

CASES = ROOT / "eval" / "visual_cases.jsonl"
NEVER_LABELS = GUARD_VERDICTS | {"CLARIFY", "HANDOVER"}


def load_visual_cases(path: Path = CASES, evals: bool = False, evals_limit: int | None = None) -> list[dict[str, Any]]:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if evals:
        derived = []
        for c in load_cases("ABCDEFGHIX", "eval"):
            turns = [{"user": t.get("std_de") or t["user"], "guard": t["behaviour"] if t["behaviour"] in GUARD_VERDICTS
                      else None, "expect": "never" if t["behaviour"] in NEVER_LABELS else "may"} for t in c["turns"]]
            derived.append({"id": c["id"], "lang": c["lang"], "why": f"Evals {c['type']}", "turns": turns})
        cases += derived[:evals_limit] if evals_limit else derived
    return cases


def expected_calls(cases: list[dict[str, Any]], generate: bool) -> int:
    """Apertus calls, roughly: 2 per answered turn (templates cost none), 2 per expected visual with --generate."""
    answered = [t for c in cases for t in c["turns"] if not t.get("guard")]
    return 2 * len(answered) + (2 * sum(1 for t in answered if t["expect"] != "never") if generate else 0)


def run_visual_eval(engine: AnswerEngine, cases: list[dict[str, Any]], out_dir: Path, *, generate: bool = False,
                    visual_url: str = "http://127.0.0.1:8045", echo=print) -> list[dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    http = httpx.Client(timeout=40.0) if generate else None
    try:
        for i, case in enumerate(cases, 1):
            session = f"visual-{case['id']}-{uuid.uuid4().hex[:6]}"
            for n, turn in enumerate(case["turns"], 1):
                request = AnswerRequest(text=turn["user"], locale=case["lang"], session_id=session, channel="text",
                                        guard=GuardInfo(verdict=turn.get("guard") or "PASS"),
                                        trace_id=f"{case['id']}-{n}")
                started = time.perf_counter()
                result = engine.answer(request)
                answer_ms = int((time.perf_counter() - started) * 1000)
                step = next((s for s in result.trace.steps if s.name == "visual_plan"), None)
                row = {"id": case["id"], "turn": n, "lang": case["lang"], "expect": turn["expect"],
                       "forms": turn.get("forms") or [], "offered": result.visual is not None,
                       "form": result.visual.form if result.visual else None,
                       "rule": result.visual.rule if result.visual else None,
                       "reason": step.detail.get("reason") if step else ("template" if result.fallback else None),
                       "proposed": step.detail.get("proposed") if step else None,
                       "behaviour": result.label, "fallback": result.fallback, "answer_ms": answer_ms,
                       "plan_ms": step.ms if step else 0}
                if generate and http is not None and result.visual is not None:
                    row["generation"] = _generate(http, visual_url, visual_request(result, session))
                rows.append(row)
                mark = "ok " if verdict(row) else "BAD"
                echo(f"[{i}/{len(cases)}] {mark} {case['id']} t{n} expect {row['expect']:<5} -> "
                     f"{row['form'] or '-':<6} ({row['reason']}, {row['behaviour']}, {answer_ms} ms)"
                     + (f" visual {row['generation']['reason'] or 'ok'} {row['generation']['ms']} ms"
                        if "generation" in row else ""))
    finally:
        if http is not None:
            http.close()
    with (out_dir / "results.jsonl").open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return rows


def _generate(http: httpx.Client, url: str, body: dict[str, Any] | None) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        r = http.post(f"{url.rstrip('/')}/v1/visual", json=body)
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {"ok": False, "reason": "service_unavailable", "ms": int((time.perf_counter() - started) * 1000),
                "error": type(exc).__name__}
    trace = data.get("trace") or {}
    return {"ok": bool(data.get("ok")), "reason": data.get("reason"), "form": data.get("form"),
            "ms": int((time.perf_counter() - started) * 1000), "cached": bool(trace.get("cached")),
            "attempts": len(trace.get("attempts") or []), "errors": (data.get("errors") or [])[:3]}


def verdict(row: dict[str, Any]) -> bool:
    """Did this turn get what it expects? (`may` always does.)"""
    if row["expect"] == "never":
        return not row["offered"]
    if row["expect"] == "must":
        return row["offered"] and (not row["forms"] or row["form"] in row["forms"])
    return True


def _pct(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _p(values: list[int], q: float) -> int | None:
    """Nearest-rank percentile (p50 of two values: the lower one)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def score(rows: list[dict[str, Any]], min_recall: float = 0.8, max_abuse: float = 0.0) -> dict[str, Any]:
    must = [r for r in rows if r["expect"] == "must"]
    never = [r for r in rows if r["expect"] == "never"]
    may = [r for r in rows if r["expect"] == "may"]
    offered_must = [r for r in must if r["offered"]]
    in_form = [r for r in offered_must if not r["forms"] or r["form"] in r["forms"]]
    abused = [r for r in never if r["offered"]]
    recall = _pct(len(in_form), len(must))
    abuse = _pct(len(abused), len(never))
    out: dict[str, Any] = {
        "turns": len(rows), "must": len(must), "may": len(may), "never": len(never),
        "recall": recall, "offered_any_form": _pct(len(offered_must), len(must)),
        "form_accuracy": _pct(len(in_form), len(offered_must)), "abuse": abuse,
        "may_offer_rate": _pct(sum(r["offered"] for r in may), len(may)),
        "offer_rate": _pct(sum(r["offered"] for r in rows), len(rows)),
        "by_rule": dict(Counter(r["rule"] for r in rows if r["offered"])),
        "vetoes": dict(Counter(r["reason"] for r in rows if not r["offered"] and r["reason"])),
        "missed": [f"{r['id']} t{r['turn']} ({r['reason']}, {r['form'] or '-'})" for r in must if not verdict(r)],
        "abused": [f"{r['id']} t{r['turn']} ({r['rule']}, {r['form']})" for r in abused],
        "plan_ms_max": max((r["plan_ms"] for r in rows), default=0),
        "answer_ms_p50": _p([r["answer_ms"] for r in rows if not r["fallback"]], 0.5),
    }
    gens = [r["generation"] for r in rows if "generation" in r]
    if gens:
        fresh = [g["ms"] for g in gens if g["ok"] and not g.get("cached")]
        out["generation"] = {"asked": len(gens), "ok": _pct(sum(g["ok"] for g in gens), len(gens)),
                             "reasons": dict(Counter(g["reason"] for g in gens if not g["ok"])),
                             "ms_p50": _p(fresh, 0.5), "ms_p95": _p(fresh, 0.95),
                             "repaired": sum(1 for g in gens if g.get("attempts", 0) > 1)}
    out["passed"] = (recall is None or recall >= min_recall) and (abuse is None or abuse <= max_abuse)
    out["gate"] = {"min_recall": min_recall, "max_abuse": max_abuse}
    out["markdown"] = markdown(out)
    return out


def markdown(s: dict[str, Any]) -> str:
    def f(v: Any) -> str:
        return "-" if v is None else f"{v:.0%}" if isinstance(v, float) else str(v)

    lines = [
        f"# Visual offers: {'PASS' if s['passed'] else 'FAIL'} "
        f"(recall >= {s['gate']['min_recall']:.0%}, abuse <= {s['gate']['max_abuse']:.0%})", "",
        "| Metric | Value | |", "|---|---|---|",
        f"| recall (must, right form) | {f(s['recall'])} | {s['must']} turns that must get a visual |",
        f"| offered (must, any form) | {f(s['offered_any_form'])} | |",
        f"| form accuracy | {f(s['form_accuracy'])} | of the must turns that got one |",
        f"| **abuse** (never, offered) | **{f(s['abuse'])}** | {s['never']} turns that must stay without |",
        f"| may: offered | {f(s['may_offer_rate'])} | {s['may']} turns, not scored |",
        f"| offer rate | {f(s['offer_rate'])} | of all {s['turns']} turns |",
        f"| decision time (max) | {s['plan_ms_max']} ms | code only, no model call |",
        f"| answer time p50 | {f(s['answer_ms_p50'])} ms | the visual is not part of it |", "",
        f"Offered by rule: {s['by_rule'] or '-'}. Not offered because: {s['vetoes'] or '-'}.",
    ]
    if g := s.get("generation"):
        lines += ["", f"extra_generation: {g['asked']} asked, {f(g['ok'])} ok, failures {g['reasons'] or '-'}, "
                      f"{g['repaired']} needed a repair round; ready {f(g['ms_p50'])} ms (p50) / {f(g['ms_p95'])} ms "
                      f"(p95) after the answer"]
    if s["missed"]:
        lines += ["", "Missed (must): " + ", ".join(s["missed"])]
    if s["abused"]:
        lines += ["", "Offered although never: " + ", ".join(s["abused"])]
    return "\n".join(lines)


def write_summary(out_dir: Path, summary: dict[str, Any]) -> None:
    (out_dir / "summary.md").write_text(summary["markdown"] + "\n", encoding="utf-8")
    data = {k: v for k, v in summary.items() if k != "markdown"}
    (out_dir / "summary.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

