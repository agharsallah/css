"""`orchestrator eval`: the Evals cases through the whole chain (run_turn), scored per layer, saved per run.

    orchestrator eval --sample-per-type 2            # 2 cases per type in dev and in holdout
    orchestrator eval --split dev --limit 20         # work on dev only
    orchestrator eval --split holdout                # once per step, at its end: read the scores only
    orchestrator judge-calibrate --sample-per-type 3 # score the reference answers; freezes the judge prompt
    orchestrator eval --audio --split dev            # evals50 clips through Speech-in, then the chain (+ Speech-out)
    orchestrator eval --full --strict                # every layer, one report; exit 1 when a gate fails
    orchestrator eval --split dev --compare eval_runs/<run> --fail-on-worse   # exit 3 when something got worse

full.py holds the budget (`--max-calls`), the per-layer gate summary, the breakdowns and what `--strict` fails on;
robustness.py (with noise.py) the Robustness layer; compare.py the case-by-case comparison (`--compare`).

After the chain ran, three layers annotate the turns: speech.py (no model call), retrieval.py (one knowledge-api
`GET /v1/documents/{id}` per retrieved page) and judge.py (one Apertus 70B call per generated answer, off with
`--no-judge`). See report.py for what a run folder holds and scoring.py for the layers and gates.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..clients import Services
from ..sessions import SessionHistory
from ..settings import ROOT, Settings
from ..trace import TraceStore
from ..voice import VoiceService
from . import audio as audio_layer
from . import full, retrieval, robustness, speech
from . import judge as judge_layer
from . import speech_out as speech_out_layer
from .cases import SPLITS, counts, load_cases, select
from .compare import compare_runs
from .compare import render as render_compare
from .heard import Checker
from .layers import load_guard_reference
from .report import compare, compare_metrics, previous_run, save_run, write_jsonl
from .runner import RecordingPipeline, run_cases
from .scoring import load_check_turn, score_run

DEFAULT_DATA = ROOT.parent / "Evals" / "eval.jsonl"
KNOWLEDGE_RESULTS = ROOT.parent / "knowledge-api" / "eval" / "results"


def _knowledge_url() -> str:
    return os.environ.get("ORCHESTRATOR_KNOWLEDGE_URL") or os.environ.get("KNOWLEDGE_API_URL") \
        or "http://127.0.0.1:8030"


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
    knowledge_url: str = field(default_factory=_knowledge_url)  # resolves retrieved pages to URLs
    knowledge_api_key: str | None = field(default_factory=lambda: os.environ.get("KNOWLEDGE_API_KEY") or None)
    knowledge_results: Path = KNOWLEDGE_RESULTS  # the last `knowledge-api eval` runs (the retrieval reference)
    judge: bool = True  # Answer: meaningful (one Apertus call per generated answer)
    judge_sample: int | None = None  # judge at most N answers per split
    compare_to: Path | None = None  # per layer metric comparison; default: the last saved run
    audio: bool = False  # the evals50 clips through Speech-in instead of the cases' text (layer speech_in)
    audio_dir: Path = audio_layer.DEFAULT_AUDIO_DIR
    speech_out: int | None = None  # round trips per split (layer speech_out); default: 10 with --audio, else 0
    audio_limit: int | None = None  # at most N Speech-in clips (each a paid Scribe call), spread over split/variety
    speech_out_limit: int | None = None  # at most M round trips in all (each a TTS + a Scribe call)
    full: bool = False  # every layer: robustness on every case, voice layers when their services answer /health
    robustness: int | None = None  # cases per split for the Robustness layer; default: all with --full, else 0
    noise_seed: int = 0  # the noisy-transcript variant's seed (eval/noise.py)
    max_calls: int | None = None  # refuse the run when its estimated Apertus calls are above this
    compare: Path | None = None  # what got worse against this saved run, case by case and per layer metric
    dry_run: bool = False  # print the selection and the budget, call nothing but /health, save nothing


def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                             timeout=5)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _is_run(path: Path) -> bool:
    return (path / "cases.jsonl").is_file() and (path / "scores.json").is_file()


def _up(health: dict[str, Any], name: str) -> bool:
    """The service answered /health (ok or degraded)."""
    return name in health and health[name].status != "down"


async def run_eval(options: EvalOptions, settings: Settings | None = None,
                   transports: dict[str, httpx.AsyncBaseTransport] | None = None,
                   echo: Callable[[str], None] = print,
                   judge: judge_layer.Judge | None = None) -> dict[str, Any]:
    """Run, score, compare with the last saved run (and `options.compare`), save. Returns {"run_dir", "scores",
    "report", "meta", "budget", "strict_failures", "compare"}. Raises full.BudgetExceeded before any model call
    when the estimate is above `options.max_calls`."""
    settings = settings or Settings()
    scorer = options.scorer or options.data.parent / "score.py"
    check_turn = load_check_turn(scorer)  # fails before any call
    checker = Checker(scorer.parent)  # Evals/: build.py (mentions) and rules.json (emergency numbers)
    if options.compare is not None and not _is_run(options.compare):
        raise ValueError(f"--compare {options.compare}: not a saved run (no cases.jsonl / scores.json)")
    all_cases = load_cases(options.data)
    text_run = options.full or not options.audio  # --audio alone: the clips replace the text cases
    clips: audio_layer.AudioRun | None = None
    if not text_run:
        clips = audio_layer.cap_clips(audio_layer.select_clips(options.audio_dir, all_cases, options.split,
                                                               options.sample_per_type, options.limit, options.ids),
                                      options.audio_limit)
        if clips.skipped:
            echo(f"skipped {len(clips.skipped)} clips whose case is not in {options.data.name} (few-shot cases)")
        cases = [c.as_case() for c in clips.clips]
    else:
        cases = select(all_cases, options.split, options.sample_per_type, options.limit, options.ids)
    if not cases:
        raise ValueError("no case selected" + (f" (no clips in {options.audio_dir})" if options.audio else ""))
    robust_k = options.robustness if options.robustness is not None else (None if options.full else 0)
    robust_cases = robustness.pick(cases, robust_k) if text_run else []
    turns = sum(len(c["turns"]) for c in cases)
    per_type = counts(cases)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_dir = settings.eval_runs_dir / f"{stamp}-{options.name}"
    suffix = 1
    while run_dir.exists():  # two runs in the same second never share a folder
        suffix += 1
        run_dir = settings.eval_runs_dir / f"{stamp}-{options.name}-{suffix}"
    echo(f"{len(cases)} cases ({sum(c['dev'] for c in per_type.values())} dev, "
         f"{sum(c['holdout'] for c in per_type.values())} holdout), {turns} turns -> "
         + ("dry run: nothing is saved" if options.dry_run else str(run_dir)))

    services = Services.open(settings, transports)
    store = TraceStore(settings.traces_dir, settings.trace_cache_size)
    pipeline = RecordingPipeline(services, store, SessionHistory(settings.history_messages, settings.max_sessions,
                                                        settings.session_ttl_seconds), settings)
    voice = VoiceService(services, store, settings, pipeline)
    clip_outcomes: list[audio_layer.ClipOutcome] = []
    trips: list[speech_out_layer.RoundTrip] = []
    variants: list[robustness.VariantOutcome] = []
    not_run: dict[str, str] = {}
    started = time.perf_counter()
    try:
        health = await services.health()
        down = [name for name, h in health.items() if h.status == "down"]
        if down:
            echo(f"warning: down before the run: {', '.join(down)}")
        speech_out_k = options.speech_out if options.speech_out is not None else (10 if options.audio else 0)
        if options.speech_out_limit == 0:
            speech_out_k = 0
        if options.full:  # the voice layers run only when their services answer, else they say why not
            if options.audio_limit == 0:
                not_run["speech_in"] = "--audio-limit 0"
            elif _up(health, "speech_in"):
                clips = audio_layer.cap_clips(audio_layer.select_clips(
                    options.audio_dir, all_cases, options.split, options.sample_per_type, options.limit, options.ids),
                    options.audio_limit)
                if not clips.clips:
                    not_run["speech_in"] = f"no clips in {options.audio_dir}"
            else:
                not_run["speech_in"] = "speech_in unavailable (no answer on /health)"
            if options.speech_out is None:
                speech_out_k = 10 if _up(health, "speech_in") and _up(health, "tts") else 0
            if options.speech_out_limit == 0:
                speech_out_k = 0
            if not speech_out_k:
                missing = [n for n in ("tts", "speech_in") if not _up(health, n)]
                not_run["speech_out"] = (f"{' and '.join(missing)} unavailable (no answer on /health)" if missing
                                         else "--speech-out-limit 0" if options.speech_out_limit == 0
                                         else "--speech-out 0")
        else:
            if clips is None:
                not_run["speech_in"] = "not requested (--audio or --full)"
            if not speech_out_k:
                not_run["speech_out"] = "not requested (--speech-out K, --audio or --full)"
        if not robust_cases:
            not_run["robustness"] = ("not with --audio (text runs only)" if not text_run
                                     else "not requested (--robustness K or --full)")
        if not options.judge:
            not_run["answer_meaningful"] = "the judge was off (--no-judge)"
        budget = full.Budget(turns, robustness.planned_turns(robust_cases, options.noise_seed),
                             full.judge_estimate(cases, options.judge_sample, options.judge))
        echo(budget.line())
        if (clips is not None and clips.clips) or speech_out_k:
            echo(voice_line(len(clips.clips) if clips is not None else 0, speech_out_k, options.speech_out_limit))
        full.check_budget(budget, options.max_calls)
        if options.dry_run:
            lines = ["dry run: only /health was called"] + [f"{layer}: not run: {why}" for layer, why in
                                                          not_run.items()]
            return {"run_dir": None, "scores": None, "report": "\n".join(lines), "meta": {"not_run": not_run},
                    "budget": budget.as_dict(), "strict_failures": [], "compare": None}
        if text_run:
            outcomes, state = await run_cases(pipeline, cases, stamp, options.concurrency, options.max_failures,
                                              echo)
            if robust_cases and not state.stopped:
                variants = await robustness.run(pipeline, robust_cases, outcomes, stamp, state, options.concurrency,
                                                options.noise_seed, echo)
            if clips is not None and clips.clips and not state.stopped:  # --full: hearing only, the chain ran above
                _, clip_outcomes, _ = await audio_layer.run_clips(
                    pipeline, voice, clips.clips, checker, stamp, options.concurrency, options.max_failures, echo,
                    chain=False)
        else:
            assert clips is not None
            outcomes, clip_outcomes, state = await audio_layer.run_clips(
                pipeline, voice, clips.clips, checker, stamp, options.concurrency, options.max_failures, echo)
        if speech_out_k and not state.stopped:
            trips = await speech_out_layer.run(voice, checker, outcomes, speech_out_k, options.concurrency, echo,
                                               total=options.speech_out_limit)
    finally:
        await store.flush()
        await services.aclose()

    layers = await annotate_layers(outcomes, options, transports or {}, judge, echo)
    calibration = judge_layer.last_calibration(settings.eval_runs_dir)
    calibrated = bool(layers["judge"]["ran"] and calibration and calibration["frozen"] and calibration["passed"])
    layers["judge"]["calibration"] = calibration
    reference = retrieval.reference(options.knowledge_results)
    scores, scored = score_run(outcomes, check_turn, retrieval_reference=reference, judge_calibrated=calibrated,
                               guard_reference=load_guard_reference(settings.guard_eval_runs_dir))
    if clip_outcomes:
        audio_layer.add_scores(scores, clip_outcomes)
    if speech_out_k:
        speech_out_layer.add_scores(scores, trips)
    if robust_cases:
        robustness.add_scores(scores, variants, check_turn, robustness.safety_labels(all_cases))
    full.add_breakdowns(scores, scored,
                        {s: [o.ms for o in clip_outcomes if o.clip.split == s and o.heard] for s in SPLITS},
                        {s: [t.ms for t in trips if t.split == s and t.check] for s in SPLITS})
    scores["not_run"] = not_run
    scores["strict_failures"] = strict = full.strict_failures(scores)
    previous = previous_run(settings.eval_runs_dir, run_dir)
    comparison = compare(previous, scored) if previous else None
    against = None if options.compare else options.compare_to or previous
    layer_changes = compare_metrics(against, scores) if against and (against / "scores.json").is_file() else None
    meta = {"name": options.name, "run_dir": str(run_dir.relative_to(ROOT) if run_dir.is_relative_to(ROOT)
                                                 else run_dir),
            "started_at": stamp, "duration_s": round(time.perf_counter() - started, 1),
            "data": str(options.data), "split": options.split, "sample_per_type": options.sample_per_type,
            "limit": options.limit, "ids": options.ids, "concurrency": options.concurrency,
            "max_failures": options.max_failures, "stopped": state.stopped, "chain_failures": state.chain_failures,
            "commit": _git_commit(), "services": {k: v.url for k, v in settings.services().items()},
            "service_health": {k: v.model_dump() for k, v in health.items()},
            "cases_per_type": per_type, "turns_selected": turns, "full": options.full,
            "audio": {"dir": str(options.audio_dir), "clips": len(clips.clips), "skipped": clips.skipped,
                      "limit": options.audio_limit} if clips is not None else None,
            "speech_out_per_split": speech_out_k, "speech_out_limit": options.speech_out_limit,
            "voice_calls": len(clip_outcomes) + 2 * len(trips),  # Speech-in + TTS calls made
            "robustness": {"per_split": robust_k, "cases": len(robust_cases), "variants": len(variants),
                           "noise_seed": options.noise_seed},
            "budget": budget.as_dict(), "max_calls": options.max_calls, "not_run": not_run,
            "apertus_calls": sum(t.apertus_calls for co in outcomes for t in co.turns)
            + sum(v.turn.apertus_calls for v in variants),
            "judge": layers["judge"], "retrieval": layers["retrieval"], "retrieval_reference": reference,
            "compare": str(options.compare) if options.compare else None}
    sections = {"top": full.render_summary(scores, not_run), "layers": full.render_breakdown(scores)}
    report = save_run(run_dir, meta, scores, outcomes, scored, comparison, layer_changes,
                      extra_checks=robustness.case_checks(variants), sections=sections)
    for split in ("dev", "holdout"):  # holdout rows: ids and trace ids only
        folder = run_dir if split == "dev" else run_dir / split
        if clip_outcomes:
            write_jsonl(folder / "speech_in_failures.jsonl", audio_layer.failure_rows(clip_outcomes, split))
        if speech_out_k:
            write_jsonl(folder / "speech_out_failures.jsonl", speech_out_layer.failure_rows(trips, split))
        if robust_cases:
            write_jsonl(folder / "robustness_failures.jsonl", robustness.failure_rows(variants, split))
    worse = None
    if options.compare is not None:  # needs this run's files: compared once they are written
        worse = compare_runs(options.compare, run_dir)
        (run_dir / "compare.json").write_text(json.dumps(worse, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8")
        report += "\n" + "\n".join(render_compare(worse))
        (run_dir / "report.md").write_text(report, encoding="utf-8")
    return {"run_dir": run_dir, "scores": scores, "report": report, "meta": meta, "budget": budget.as_dict(),
            "strict_failures": strict, "compare": worse}


def voice_line(clips: int, per_split: int, total: int | None) -> str:
    """The voice layers' paid calls, printed with the Apertus budget: one Speech-in call per clip, a TTS and a
    Speech-in call per round trip (ElevenLabs credits when tts-api and Speech-in use it)."""
    trips = min(per_split * len(SPLITS), total) if total is not None else per_split * len(SPLITS)
    return (f"voice: {clips} Speech-in clips + at most {trips} speech-out round trips -> at most {clips + 2 * trips} "
            f"TTS/Speech-in calls (ElevenLabs credits)")


def compare_saved(before: Path, now: Path) -> dict[str, Any]:
    """`--compare <before> --current <now>`: two saved runs, no new run. Returns compare_runs() plus "report"."""
    for path in (before, now):
        if not _is_run(path):
            raise ValueError(f"{path}: not a saved run (no cases.jsonl / scores.json)")
    result = compare_runs(before, now)
    result["report"] = "\n".join(render_compare(result))
    return result


async def annotate_layers(outcomes: list, options: EvalOptions, transports: dict[str, httpx.AsyncBaseTransport],
                          judge: judge_layer.Judge | None, echo: Callable[[str], None]) -> dict[str, Any]:
    """Speech text, Retrieval and (unless off) the judge on the finished turns. Returns run-level notes."""
    speech.annotate(outcomes)
    resolver = retrieval.PageResolver(options.knowledge_url, api_key=options.knowledge_api_key,
                                      transport=transports.get("knowledge"))
    try:
        notes = {"retrieval": await retrieval.annotate(outcomes, resolver) | {"knowledge_url": options.knowledge_url}}
    finally:
        await resolver.aclose()
    if notes["retrieval"]["unresolved_pages"]:
        echo(f"warning: {notes['retrieval']['unresolved_pages']} retrieved pages could not be resolved "
             f"at {options.knowledge_url}")
    if not options.judge:
        notes["judge"] = {"ran": False}
        return notes
    judge = judge or judge_layer.Judge(session=f"eval-judge-{options.name}")
    notes["judge"] = {"ran": True, **await judge_layer.annotate(outcomes, judge, options.judge_sample, echo)}
    return notes


async def calibrate_judge(data: Path = DEFAULT_DATA, sample_per_type: int | None = None,
                          settings: Settings | None = None, judge: judge_layer.Judge | None = None,
                          echo: Callable[[str], None] = print) -> dict[str, Any]:
    """Score the reference answers of the dev cases (the first K per type) and save the calibration."""
    settings = settings or Settings()
    cases = select(load_cases(data), "dev", sample_per_type)
    return await judge_layer.calibrate(cases, judge or judge_layer.Judge(session="eval-judge-calibration"),
                                       settings.eval_runs_dir, echo)


BudgetExceeded = full.BudgetExceeded

__all__ = ["BudgetExceeded", "EvalOptions", "calibrate_judge", "compare_saved", "run_eval"]
