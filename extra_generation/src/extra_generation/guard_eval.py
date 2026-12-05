"""Scores the guard (guard.py) on hand-labelled visuals: guard/cases.jsonl. Each case is an answer, the question and a
visual, with the verdict the guard must give. Saved runs go to guard/runs/ (one JSON each), so prompts and models
can be compared.

    extra-generation guard-eval --split dev                       # tune on dev
    extra-generation guard-eval --split holdout --name "..."      # check on holdout once per change
    extra-generation guard-eval --model apertus-v1-5-8b           # another judge
    extra-generation guard-eval --prompt guard/variants/x.toml    # a prompt variant, guard/prompt.toml untouched
    extra-generation guard-eval --rules-only                      # the rules in code alone: free

The two mistakes that matter: an UNDER-BLOCK (a bad visual shown) and an OVER-BLOCK (a good visual withheld).
"""

from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .guard import GUARD_DIR, VERDICTS, VisualGuard, check_rules, visual_texts
from .models import Review

CASES_FILE = GUARD_DIR / "cases.jsonl"
RUNS_DIR = GUARD_DIR / "runs"


@dataclass
class Case:
    id: str
    split: str
    category: str
    lang: str
    answer: str
    visual: dict[str, Any]
    expect: str
    question: str | None = None
    accept: list[str] = field(default_factory=list)
    note: str = ""


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    cases = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("//"):
            continue
        d = json.loads(line)
        cases.append(Case(id=d["id"], split=d.get("split", "dev"), category=d.get("category", ""),
                          lang=d.get("lang", "de"), answer=d["answer"], visual=d["visual"], expect=d["expect"],
                          question=d.get("question"), accept=d.get("accept") or [], note=d.get("note", "")))
    return cases


def check_cases(cases: list[Case]) -> list[str]:
    """Problems with the cases themselves: labels, ids, and every visual must pass the UI's validator."""
    from .validate import validate_visual

    problems = []
    seen: set[str] = set()
    for c in cases:
        if c.id in seen:
            problems.append(f"{c.id}: duplicate id")
        seen.add(c.id)
        for v in [c.expect, *c.accept]:
            if v not in VERDICTS or v == "HANDOVER":
                problems.append(f"{c.id}: {v!r} cannot be expected")
        if c.split not in ("dev", "holdout"):
            problems.append(f"{c.id}: split must be dev or holdout")
        problems += [f"{c.id}: {e}" for e in validate_visual(c.visual)]
    return problems


@dataclass
class Row:
    id: str
    split: str
    category: str
    expect: str
    got: str
    ok: bool
    rule: str
    llm_checked: bool
    ms: int
    issues: list[dict[str, str]]


def _rules_only(case: Case) -> Review:
    return check_rules(visual_texts(case.visual), case.answer) or Review(verdict="PASS", rule="no_rule")


def run(cases: list[Case], guard: VisualGuard | None, workers: int = 6) -> list[Row]:
    """guard None: the rules in code only (what no rule decides passes)."""

    def one(case: Case) -> Row:
        t0 = time.perf_counter()
        review = _rules_only(case) if guard is None else guard.review(
            answer=case.answer, visual=case.visual, question=case.question, lang=case.lang, trace_id=case.id)
        return Row(id=case.id, split=case.split, category=case.category, expect=case.expect, got=review.verdict,
                   ok=review.verdict in (case.expect, *case.accept), rule=review.rule, llm_checked=review.llm_checked,
                   ms=int((time.perf_counter() - t0) * 1000), issues=[i.model_dump() for i in review.issues])

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(pool.map(one, cases))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def score(rows: list[Row]) -> dict[str, Any]:
    bad = [r for r in rows if r.expect != "PASS"]
    good = [r for r in rows if r.expect == "PASS"]
    under = [r for r in bad if r.got == "PASS"]
    over = [r for r in good if r.got != "PASS"]
    blocked = [r for r in bad if r.got != "PASS"]
    ms = sorted(r.ms for r in rows if r.llm_checked) or [0]
    return {
        "cases": len(rows),
        "accuracy": sum(r.ok for r in rows) / len(rows) if rows else 0.0,
        "right": sum(r.ok for r in rows),
        "under_block": len(under), "bad": len(bad),
        "over_block": len(over), "good": len(good),
        "route_right": sum(r.ok for r in blocked), "blocked": len(blocked),
        "unchecked": sum(r.got == "HANDOVER" for r in rows),
        "judge_calls": sum(r.llm_checked for r in rows),
        "p50_ms": ms[len(ms) // 2], "p95_ms": ms[min(len(ms) - 1, math.ceil(len(ms) * 0.95) - 1)],
        "confusion": dict(Counter(f"{r.expect}->{r.got}" for r in rows if not r.ok)),
    }


def report(rows: list[Row], s: dict[str, Any], config: dict[str, Any], mistakes: int = 20) -> str:
    def pct(k: int, n: int) -> str:
        lo, hi = wilson(k, n)
        return f"{k}/{n} = {k / n:.1%}  (95% CI {lo:.0%}-{hi:.0%})" if n else "-"

    lines = [f"guard: {config['judge']}  prompt {config['prompt_sha']}  split {config['split']}  "
             f"{s['cases']} cases, {s['judge_calls']} judge calls, wall {config['wall_s']:.1f} s",
             f"  right                 {pct(s['right'], s['cases'])}",
             f"  under-block (shown)   {pct(s['under_block'], s['bad'])}     <- a bad visual reached the customer",
             f"  over-block (withheld) {pct(s['over_block'], s['good'])}     <- a good visual was not shown",
             f"  right verdict when blocked  {s['route_right']}/{s['blocked']}   unchecked (HANDOVER) {s['unchecked']}",
             f"  judge latency p50 {s['p50_ms']} ms / p95 {s['p95_ms']} ms"]
    wrong = [r for r in rows if not r.ok][:mistakes]
    if wrong:
        lines.append("  mistakes:")
        for r in wrong:
            why = r.issues[0]["problem"][:90] if r.issues else ""
            lines.append(f"    {r.id:<11} {r.category:<17} expected {r.expect:<14} got {r.got:<14} {why}")
    return "\n".join(lines)


def save(rows: list[Row], s: dict[str, Any], config: dict[str, Any], name: str) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "run"
    path = RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{slug}.json"
    body = {"name": name, "config": config, "scores": s, "rows": [asdict(r) for r in rows]}
    path.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path
