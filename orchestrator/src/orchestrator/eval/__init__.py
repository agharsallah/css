"""`orchestrator eval`: the Evals cases through the whole chain (run_turn), scored per layer, saved per run.

    orchestrator eval --sample-per-type 2            # 2 cases per type in dev and in holdout
    orchestrator eval --split dev --limit 20         # work on dev only
    orchestrator eval --split holdout                # once per step, at its end: read the scores only
    orchestrator eval --audio --split dev            # evals50 clips through Speech-in, then the chain (+ Speech-out)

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
from ..pipeline import Pipeline
from ..sessions import SessionHistory
from ..settings import ROOT, Settings
from ..trace import TraceStore
from ..voice import VoiceService
from . import audio as audio_layer
from . import speech_out as speech_out_layer
from .cases import counts, load_cases, select
from .heard import Checker
from .report import compare, previous_run, save_run, write_jsonl
from .runner import CALLS_PER_TURN_MAX, CALLS_PER_TURN_TYPICAL, run_cases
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
    audio: bool = False  # the evals50 clips through Speech-in instead of the cases' text (layer speech_in)
    audio_dir: Path = audio_layer.DEFAULT_AUDIO_DIR
    speech_out: int | None = None  # round trips per split (layer speech_out); default: 10 with --audio, else 0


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
    scorer = options.scorer or options.data.parent / "score.py"
    check_turn = load_check_turn(scorer)  # fails before any call
    checker = Checker(scorer.parent)  # Evals/: build.py (mentions) and rules.json (emergency numbers)
    speech_out_k = options.speech_out if options.speech_out is not None else (10 if options.audio else 0)
    clips: audio_layer.AudioRun | None = None
    if options.audio:
        clips = audio_layer.select_clips(options.audio_dir, load_cases(options.data), options.split,
                                   options.sample_per_type, options.limit, options.ids)
        if clips.skipped:
            echo(f"skipped {len(clips.skipped)} clips whose case is not in {options.data.name} (few-shot cases)")
        cases = [c.as_case() for c in clips.clips]
    else:
        cases = select(load_cases(options.data), options.split, options.sample_per_type, options.limit, options.ids)
    if not cases:
        raise ValueError("no case selected" + (f" (no clips in {options.audio_dir})" if options.audio else ""))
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
    pipeline = Pipeline(services, store, SessionHistory(settings.history_messages, settings.max_sessions,
                                                        settings.session_ttl_seconds), settings)
    voice = VoiceService(services, store, settings, pipeline)
    clip_outcomes: list[audio_layer.ClipOutcome] = []
    trips: list[speech_out_layer.RoundTrip] = []
    started = time.perf_counter()
    try:
        health = await services.health()
        down = [name for name, h in health.items() if h.status == "down"]
        if down:
            echo(f"warning: down before the run: {', '.join(down)}")
        if clips is not None:
            outcomes, clip_outcomes, state = await audio_layer.run_clips(
                pipeline, voice, clips.clips, checker, stamp, options.concurrency, options.max_failures, echo)
        else:
            outcomes, state = await run_cases(pipeline, cases, stamp, options.concurrency, options.max_failures,
                                              echo)
        if speech_out_k and not state.stopped:
            trips = await speech_out_layer.run(voice, checker, outcomes, speech_out_k, options.concurrency, echo)
    finally:
        await store.flush()
        await services.aclose()

    scores, scored = score_run(outcomes, check_turn)
    if clips is not None:
        audio_layer.add_scores(scores, clip_outcomes)
    if speech_out_k:
        speech_out_layer.add_scores(scores, trips)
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
            "audio": {"dir": str(options.audio_dir), "clips": len(clips.clips), "skipped": clips.skipped}
            if clips is not None else None, "speech_out_per_split": speech_out_k,
            "apertus_calls": sum(t.apertus_calls for co in outcomes for t in co.turns)}
    report = save_run(run_dir, meta, scores, outcomes, scored, comparison)
    for split in ("dev", "holdout"):  # holdout rows: ids and trace ids only
        folder = run_dir if split == "dev" else run_dir / split
        if clips is not None:
            write_jsonl(folder / "speech_in_failures.jsonl", audio_layer.failure_rows(clip_outcomes, split))
        if speech_out_k:
            write_jsonl(folder / "speech_out_failures.jsonl", speech_out_layer.failure_rows(trips, split))
    return {"run_dir": run_dir, "scores": scores, "report": report, "meta": meta}


__all__ = ["EvalOptions", "run_eval"]
