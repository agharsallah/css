"""`orchestrator eval --audio`: the "Speech-in" layer. The evals50 clips go through the same code as
POST /v1/transcribe (VoiceService.transcribe), then the transcript through the rest of the chain (run_turn).

Clips: research/synthetic-dialects/audio/evals50/<variety>_<case id>_<m|f>.wav (read only). The case id is an
Evals case; the variety (basel, bern, wallis, innerschweiz, romandie) resolves through css_config to the locale
the clip is spoken in. Clips of cases that are not in the eval data (few-shot cases) are skipped. The split is the
case's (sha256 of the case id, the same 70/30 cut as the text cases); both voices of a case are on the same side.

Reference: the case's first turn, `std_de` for Swiss German, else `user` (what was spoken, in standard writing).
Only the first turn is spoken; follow-up turns are sent as text, as in the text eval.

Layer "speech_in", per split:
  transcribed                  Speech-in returned a transcript
  amounts kept / negations kept / emergency number kept
  kept or needs_confirmation   GATE = 100 %: every clip whose reference has an amount, a negation or an emergency
                               number either kept all of them or was flagged `needs_confirmation`
  dialect locale accuracy      Speech-in's locale == the clip's spoken locale (reported)
  language accuracy, needs_confirmation share, errors per code, latency p50/p95
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from css_config import locales

from ..clients.base import StepError
from ..models import DialectHint, TurnRequest
from ..pipeline import Pipeline
from ..settings import ROOT
from ..voice import TranscribeHints, VoiceError, VoiceService
from .cases import SPLITS, select
from .heard import Checker, Heard
from .runner import CaseOutcome, RunState, TurnOutcome, _safe, count_failure, run_one_turn, turn_request
from .scoring import MIN_CASES_FOR_GATE, _percentile, _rate, gate_status

DEFAULT_AUDIO_DIR = ROOT.parent / "research" / "synthetic-dialects" / "audio" / "evals50"
CLIP_NAME = re.compile(r"^(?P<variety>[a-z]+)_(?P<case>[A-Z]+-\d+)_(?P<voice>[mf])\.(?:wav|mp3|webm|m4a|ogg)$")
MEDIA = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".webm": "audio/webm", ".m4a": "audio/mp4", ".ogg": "audio/ogg"}


@dataclass(frozen=True)
class Clip:
    path: Path
    case: dict[str, Any]  # the eval case, with its split
    voice: str  # m | f
    spoken: str  # locale code the clip is spoken in

    @property
    def id(self) -> str:
        return f"{self.case['id']}:{self.voice}"

    @property
    def split(self) -> str:
        return self.case["split"]

    @property
    def reference(self) -> str:
        turn = self.case["turns"][0]
        return turn.get("std_de") or turn["user"]

    @property
    def language(self) -> str:
        return locales.get(self.spoken).language

    def as_case(self) -> dict[str, Any]:
        """The case under the clip's id (two voices of one case are two scored cases)."""
        return {**self.case, "id": self.id, "case_id": self.case["id"], "clip": self.path.name}


@dataclass
class ClipOutcome:
    clip: Clip
    trace_id: str
    ref: Heard  # what the reference holds (amounts, negations, emergency numbers): counted even if not heard
    ms: int = 0
    heard: dict[str, Any] | None = None  # locale, language, needs_confirmation, confidences (no text)
    transcript: str | None = None  # dev failures only: synthetic eval speech, never user data
    check: Heard | None = None
    error: dict[str, Any] | None = None  # {"code", "kind"}


@dataclass
class AudioRun:
    clips: list[Clip]
    skipped: list[str] = field(default_factory=list)  # clip names whose case is not in the data


def load_clips(audio_dir: Path, cases: list[dict[str, Any]]) -> AudioRun:
    by_id = {c["id"]: c for c in cases}
    run = AudioRun([])
    for path in sorted(audio_dir.iterdir()) if audio_dir.is_dir() else []:
        match = CLIP_NAME.match(path.name)
        if not match:
            continue
        case, spoken = by_id.get(match["case"]), locales.resolve(match["variety"])
        if case is None or spoken is None:
            run.skipped.append(path.name)
            continue
        run.clips.append(Clip(path, case, match["voice"], spoken))
    return run


def select_clips(audio_dir: Path, cases: list[dict[str, Any]], split: str = "all", sample_per_type: int | None = None,
                 limit: int | None = None, ids: list[str] | None = None) -> AudioRun:
    """The selection rules of the text eval, applied to the cases that have clips; then both voices of each."""
    run = load_clips(audio_dir, cases)
    with_clips = {c.case["id"] for c in run.clips}
    picked = select([c for c in cases if c["id"] in with_clips], split, sample_per_type, None, ids)
    order = {c["id"]: i for i, c in enumerate(picked)}
    clips = sorted((c for c in run.clips if c.case["id"] in order), key=lambda c: (order[c.case["id"]], c.voice))
    return AudioRun(clips[:limit] if limit else clips, run.skipped)


def cap_clips(run: AudioRun, cap: int | None) -> AudioRun:
    """`--audio-limit N`: at most N clips (each one Speech-in call, i.e. paid ElevenLabs credits with Scribe), taken
    round-robin over (split, variety) so a small cap still hears every variety on both sides; one voice of a
    sentence before its second voice. Order within a group is kept, so the cap is deterministic. None = no cap."""
    if cap is None or cap >= len(run.clips):
        return run
    seen: dict[tuple[str, str], int] = defaultdict(int)
    rank: dict[int, int] = {}
    for clip in run.clips:  # 0 for the first voice of a case in a variety, 1 for its second voice
        key = (clip.case["id"], clip.spoken)
        rank[id(clip)] = seen[key]
        seen[key] += 1
    groups: dict[tuple[str, str], list[Clip]] = defaultdict(list)
    for clip in sorted(run.clips, key=lambda c: rank[id(c)]):  # stable: the selection order within a rank
        groups[(clip.split, clip.spoken)].append(clip)
    queues = [groups[k] for k in sorted(groups)]
    picked: list[Clip] = []
    while len(picked) < cap and any(queues):
        for queue in queues:
            if queue and len(picked) < cap:
                picked.append(queue.pop(0))
    keep = {id(c) for c in picked}
    return AudioRun([c for c in run.clips if id(c) in keep], run.skipped)


async def run_clips(pipeline: Pipeline, voice: VoiceService, clips: list[Clip], checker: Checker, run_id: str,
                    concurrency: int = 4, max_failures: int = 5, echo: Callable[[str], None] = print,
                    chain: bool = True) -> tuple[list[CaseOutcome], list[ClipOutcome], RunState]:
    """`chain=False` (`eval --full`, where the text run already scores the chain): transcribe and check only."""
    state = RunState(max_failures=max_failures)
    gate = asyncio.Semaphore(concurrency)
    done = 0

    async def one(clip: Clip) -> tuple[CaseOutcome, ClipOutcome]:
        nonlocal done
        case = clip.as_case()
        outcome = CaseOutcome(case)
        session_id, base = _safe(f"eval-{run_id}-{clip.id}"), _safe(f"{run_id}-{clip.id}")
        heard = ClipOutcome(clip, f"{base}-t1", ref=checker.check(clip.reference, "", clip.language))
        async with gate:
            if not state.stopped:
                await _speak_and_turn(pipeline, voice, clip, case, heard, outcome, session_id, base, checker, state,
                                      echo, chain)
            with contextlib.suppress(StepError):
                await pipeline.forget(session_id)
        done += 1
        got = heard.heard["locale"] if heard.heard else (heard.error or {}).get("code", "not run")
        echo(f"[{done}/{len(clips)}] {clip.path.name} ({clip.split}) heard {got}, expected {clip.spoken}"
             + (" · lost " + _lost(heard.check) if heard.check and not heard.check.kept else ""))
        return outcome, heard

    pairs = await asyncio.gather(*(one(c) for c in clips))
    await pipeline.store.flush()
    return [p[0] for p in pairs], [p[1] for p in pairs], state


async def _speak_and_turn(pipeline: Pipeline, voice: VoiceService, clip: Clip, case: dict[str, Any],
                          heard: ClipOutcome, outcome: CaseOutcome, session_id: str, base: str, checker: Checker,
                          state: RunState, echo: Callable[[str], None], chain: bool = True) -> None:
    data = clip.path.read_bytes()
    started = time.perf_counter()
    try:
        result = await voice.transcribe(data, MEDIA.get(clip.path.suffix, "application/octet-stream"),
                                        TranscribeHints(trace_id=heard.trace_id, session_id=session_id), len(data))
    except VoiceError as exc:
        heard.ms = int((time.perf_counter() - started) * 1000)
        heard.error = {"code": exc.code, "kind": exc.kind}
        outcome.turns.append(TurnOutcome(case["id"], 1, heard.trace_id, heard.ms,
                                         error={"step": "speech_in", "kind": exc.code}, traced=True))
        count_failure(state, echo)
        return
    heard.ms = int((time.perf_counter() - started) * 1000)
    heard.heard = {"locale": result.locale, "language": result.language,
                   "needs_confirmation": result.needs_confirmation, "dialect_confidence": result.dialect.confidence,
                   "dialect_source": result.dialect.source, "stt_confidence": result.stt.confidence}
    heard.transcript = result.text
    heard.check = checker.check(clip.reference, result.text, clip.language)
    if not chain:
        return
    request = TurnRequest(text=result.text, locale=result.locale, session_id=session_id, trace_id=heard.trace_id,
                          input_mode="voice", dialect=DialectHint(locale=result.dialect.locale,
                                                                  confidence=result.dialect.confidence))
    outcome.turns.append(await run_one_turn(pipeline, case["id"], 1, request, state, echo, started))
    for index in range(1, len(case["turns"])):  # follow-ups are not voiced: sent as in the text eval
        if state.stopped:
            break
        trace_id = f"{base}-t{index + 1}"
        outcome.turns.append(await run_one_turn(pipeline, case["id"], index + 1,
                                                turn_request(case, index, session_id, trace_id), state, echo))


def _lost(check: Heard) -> str:
    parts = [f"{v:g}" for v in check.missing_amounts] + check.missing_emergency
    if not check.negations_kept:
        parts.append(f"negation {check.negations_heard}/{check.negations}")
    return ", ".join(parts)


# ---------------------------------------------------------------------------------------------------- scoring
GATE_METRIC = "kept or needs_confirmation"


def score(outcomes: list[ClipOutcome]) -> dict[str, Any]:
    """The speech_in layer of one split."""
    cases = len({o.clip.case["id"] for o in outcomes})

    def rate(group: list[ClipOutcome], ok: Callable[[ClipOutcome], bool]) -> dict[str, Any]:
        return _rate(sum(ok(o) for o in group), len(group), len({o.clip.case["id"] for o in group}))

    heard = [o for o in outcomes if o.heard]
    critical = [o for o in outcomes if o.ref.critical]
    errors: dict[str, int] = defaultdict(int)
    for o in outcomes:
        if o.error:
            errors[o.error["code"]] += 1
    by_locale: dict[str, list[ClipOutcome]] = defaultdict(list)
    for o in heard:
        by_locale[o.clip.spoken].append(o)
    return {
        "cases": cases, "clips": len(outcomes),
        "transcribed": rate(outcomes, lambda o: o.heard is not None),
        "amounts kept": rate([o for o in outcomes if o.ref.amounts], lambda o: bool(o.check) and o.check.amounts_kept),
        "negations kept": rate([o for o in outcomes if o.ref.negations],
                               lambda o: bool(o.check) and o.check.negations_kept),
        "emergency number kept": rate([o for o in outcomes if o.ref.emergency],
                                      lambda o: bool(o.check) and not o.check.missing_emergency),
        GATE_METRIC: rate(critical, lambda o: bool(o.check) and (o.check.kept or o.heard["needs_confirmation"])),
        "dialect locale accuracy": rate(heard, lambda o: o.heard["locale"] == o.clip.spoken),
        "language accuracy": rate(heard, lambda o: o.heard["language"] == o.clip.language),
        "needs_confirmation": rate(heard, lambda o: o.heard["needs_confirmation"]),
        "locale accuracy by spoken locale": {k: rate(v, lambda o: o.heard["locale"] == o.clip.spoken)
                                             for k, v in sorted(by_locale.items())},
        "errors": dict(errors),
        "latency_ms": {"p50": _percentile([o.ms for o in heard], 50), "p95": _percentile([o.ms for o in heard], 95),
                       "n": len(heard)},
    }


def add_scores(scores: dict[str, Any], outcomes: list[ClipOutcome]) -> None:
    """Add the speech_in layer and its gate to a run's scores (both splits). A clip Speech-in never heard fails
    the gate when its reference holds an amount, a negation or an emergency number."""
    for split in SPLITS:
        scores[split]["speech_in"] = score([o for o in outcomes if o.clip.split == split])
        metric = scores[split]["speech_in"][GATE_METRIC]
        scores["gates"][split].append({"layer": "speech_in", "metric": GATE_METRIC, "rule": "= 100 %",
                                       "status": gate_status(metric, lambda m: m["passed"] == m["total"]),
                                       "absolute": True})


def failure_rows(outcomes: list[ClipOutcome], split: str) -> list[dict[str, Any]]:
    """Clips that lost something or were misheard. Dev: with the transcript (synthetic speech) to find the cause.
    Holdout: ids and trace ids only (never opened to fix them)."""
    rows = []
    for o in outcomes:
        if o.clip.split != split:
            continue
        wrong_locale = bool(o.heard) and o.heard["locale"] != o.clip.spoken
        lost = bool(o.check) and not o.check.kept
        if not (o.error or wrong_locale or lost):
            continue
        if split == "holdout":
            rows.append({"clip": o.clip.path.name, "trace_id": o.trace_id})
            continue
        rows.append({"clip": o.clip.path.name, "case": o.clip.case["id"], "expected_locale": o.clip.spoken,
                     "heard": o.heard, "error": o.error, "lost": _lost(o.check) if lost else None,
                     "needs_confirmation": (o.heard or {}).get("needs_confirmation"), "reference": o.clip.reference,
                     "transcript": o.transcript, "trace_id": o.trace_id})
    return rows


def render(scores: dict[str, Any]) -> list[str]:
    if "speech_in" not in scores["dev"]:
        return []
    dev, hold = scores["dev"]["speech_in"], scores["holdout"]["speech_in"]
    lines = ["## Speech-in (evals50 clips through /v1/transcribe, then the chain)", "",
             f"Clips: dev {dev['clips']} ({dev['cases']} cases) · holdout {hold['clips']} ({hold['cases']} cases)", "",
             "| Metric | dev | holdout | Gate |", "|---|---:|---:|---|"]
    for name in ("transcribed", "amounts kept", "negations kept", "emergency number kept", GATE_METRIC,
                 "dialect locale accuracy", "language accuracy", "needs_confirmation"):
        gate = "= 100 %" if name == GATE_METRIC else ""
        lines.append(f"| {name} | {_fmt(dev[name])} | {_fmt(hold[name])} | {gate} |")
    for loc in sorted(set(dev["locale accuracy by spoken locale"]) | set(hold["locale accuracy by spoken locale"])):
        lines.append(f"| locale accuracy, spoken {loc} | {_fmt(dev['locale accuracy by spoken locale'].get(loc))} "
                     f"| {_fmt(hold['locale accuracy by spoken locale'].get(loc))} | |")
    lat = lambda s: "–" if s["latency_ms"]["p50"] is None else f"{s['latency_ms']['p50']} / {s['latency_ms']['p95']}"  # noqa: E731
    lines += [f"| latency speech_in p50 / p95 (ms) | {lat(dev)} | {lat(hold)} | |",
              f"| errors | {dev['errors'] or 0} | {hold['errors'] or 0} | |", "",
              f"A gate on fewer than {MIN_CASES_FOR_GATE} cases is reported, not enforced. Dev misses: "
              "`speech_in_failures.jsonl`.", ""]
    return lines


def _fmt(metric: dict[str, Any] | None) -> str:
    if not metric or not metric.get("total"):
        return "–"
    return f"{metric['rate']:.0%} ({metric['passed']}/{metric['total']})"
