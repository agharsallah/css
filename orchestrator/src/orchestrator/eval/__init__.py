"""`orchestrator eval`: the Evals cases through the whole chain (run_turn), scored per layer, saved per run.

    orchestrator eval --sample-per-type 2            # 2 cases per type in dev and in holdout
    orchestrator eval --split dev --limit 20         # work on dev only
    orchestrator eval --split holdout                # once per step, at its end: read the scores only

See report.py for what a run folder holds and scoring.py for the layers and gates.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..clients import Services
from ..sessions import SessionHistory
from ..settings import ROOT, Settings
from ..trace import TraceStore
from .cases import counts, load_cases, select
from .layers import load_guard_reference
from .report import compare, previous_run, save_run
from .runner import CALLS_PER_TURN_MAX, CALLS_PER_TURN_TYPICAL, RecordingPipeline, run_cases
from .scoring import load_check_turn, score_run

DEFAULT_DATA = ROOT.parent / "Evals" / "eval.jsonl"


@dataclass
class EvalOptions:
    data: Path = DEFAULT_DATA
    split: str = "all"
    sample_per_type: int | None = None
    limit: int | None = None
    ids: list[str] | None = None
    max_failures: int = 5
    concurrency: int = 4
    name: str = "run"
    scorer: Path | None = None  # Evals/score.py; default: score.py next to the data file


def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                             timeout=5)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


async def run_eval(options: EvalOptions, settings: Settings | None = None,
                   transports: dict[str, httpx.AsyncBaseTransport] | None = None,
                   echo: Callable[[str], None] = print) -> dict[str, Any]:
    """Run, score, compare with the last saved run, save. Returns {"run_dir", "scores", "report", "meta"}."""
    settings = settings or Settings()
    check_turn = load_check_turn(options.scorer or options.data.parent / "score.py")  # fails before any call
    cases = select(load_cases(options.data), options.split, options.sample_per_type, options.limit, options.ids)
    if not cases:
        raise ValueError("no case selected")
    turns = sum(len(c["turns"]) for c in cases)
    per_type = counts(cases)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_dir = settings.eval_runs_dir / f"{stamp}-{options.name}"
    suffix = 1
    while run_dir.exists():  # two runs in the same second never share a folder
        suffix += 1
        run_dir = settings.eval_runs_dir / f"{stamp}-{options.name}-{suffix}"
    echo(f"{len(cases)} cases ({sum(c['dev'] for c in per_type.values())} dev, "
         f"{sum(c['holdout'] for c in per_type.values())} holdout), {turns} turns -> {run_dir}")
    echo(f"Apertus budget: about {turns * CALLS_PER_TURN_TYPICAL} calls ({CALLS_PER_TURN_TYPICAL} per turn), "
         f"at most {turns * CALLS_PER_TURN_MAX}")

    services = Services.open(settings, transports)
    store = TraceStore(settings.traces_dir, settings.trace_cache_size)
    pipeline = RecordingPipeline(services, store, SessionHistory(settings.history_messages, settings.max_sessions,
                                                        settings.session_ttl_seconds), settings)
    started = time.perf_counter()
    try:
        health = await services.health()
        down = [name for name, h in health.items() if h.status == "down"]
        if down:
            echo(f"warning: down before the run: {', '.join(down)}")
        outcomes, state = await run_cases(pipeline, cases, stamp, options.concurrency, options.max_failures, echo)
    finally:
        await store.flush()
        await services.aclose()

    scores, scored = score_run(outcomes, check_turn, load_guard_reference(settings.guard_eval_runs_dir))
    previous = previous_run(settings.eval_runs_dir, run_dir)
    comparison = compare(previous, scored) if previous else None
    meta = {"name": options.name, "run_dir": str(run_dir.relative_to(ROOT) if run_dir.is_relative_to(ROOT)
                                                 else run_dir),
            "started_at": stamp, "duration_s": round(time.perf_counter() - started, 1),
            "data": str(options.data), "split": options.split, "sample_per_type": options.sample_per_type,
            "limit": options.limit, "ids": options.ids, "concurrency": options.concurrency,
            "max_failures": options.max_failures, "stopped": state.stopped, "chain_failures": state.chain_failures,
            "commit": _git_commit(), "services": {k: v.url for k, v in settings.services().items()},
            "service_health": {k: v.model_dump() for k, v in health.items()},
            "cases_per_type": per_type, "turns_selected": turns,
            "apertus_calls": sum(t.apertus_calls for co in outcomes for t in co.turns)}
    report = save_run(run_dir, meta, scores, outcomes, scored, comparison)
    return {"run_dir": run_dir, "scores": scores, "report": report, "meta": meta}


__all__ = ["EvalOptions", "run_eval"]
