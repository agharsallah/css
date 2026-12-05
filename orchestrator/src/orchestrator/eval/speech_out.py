"""`orchestrator eval --speech-out K`: the "Speech-out" layer, a round trip on a sample of the run's answers.

    speech_text --(VoiceService.open_speech, as POST /v1/speech)--> audio --(VoiceService.transcribe)--> transcript

The answer is spoken exactly as the UI would get it (its speech_locale_used, the dialect only if the turn rendered
it, its style), then heard by Speech-in with the spoken locale as hint. Checked: every amount and emergency number
of the speech_text is heard again (eval/heard.py).

Sample: per split, the first K answered turns (run order) whose speech_text holds an amount or an emergency
number, then other answered turns if fewer; `--speech-out-limit M` then keeps at most M in all, the splits in turn.
Deterministic for a given run.

Layer "speech_out", per split: "amounts heard (Standard German)" is the GATE (= 100 %); dialects and other
languages are reported. Errors per code (tts_unavailable, speech_in_unavailable, ...).
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from css_config import locales

from ..clients.base import StepError
from ..voice import SpeechRequest, TranscribeHints, VoiceError, VoiceService
from .cases import SPLITS
from .heard import Checker, Heard
from .runner import CaseOutcome, TurnOutcome
from .scoring import _percentile, _rate, gate_status

GATE_METRIC = "amounts heard (Standard German)"


@dataclass
class RoundTrip:
    case_id: str
    turn: int
    split: str
    trace_id: str
    ref: Heard  # what the speech_text holds
    spoken: str | None = None  # locale tts-api spoke
    check: Heard | None = None
    error: dict[str, Any] | None = None
    ms: int = 0

    @property
    def kind(self) -> str:
        """standard_de | dialect | other: which group of the layer the round trip counts in."""
        if not self.spoken or (code := locales.resolve(self.spoken)) is None:
            return "other"
        loc = locales.get(code)
        return "dialect" if loc.is_dialect else "standard_de" if loc.language == "de" else "other"


def sample(outcomes: list[CaseOutcome], k: int, checker: Checker,
           total: int | None = None) -> list[tuple[CaseOutcome, TurnOutcome, Heard]]:
    """K per split; `total` (`--speech-out-limit M`) then keeps at most M in all, taking the splits in turn
    (dev, holdout, dev, ...), each in its own order (answers with an amount first)."""
    per_split: list[list[tuple[CaseOutcome, TurnOutcome, Heard]]] = []
    for split in SPLITS:
        candidates = []
        for co in outcomes:
            if co.case["split"] != split:
                continue
            for t in co.turns:
                text = (t.result or {}).get("speech_text") or ""
                if text.strip():
                    language = (t.result or {}).get("language") or "de"
                    candidates.append((co, t, checker.check(text, "", language)))
        candidates.sort(key=lambda c: not c[2].critical)  # stable: run order within each group
        per_split.append(candidates[:k])
    if total is None:
        return [c for group in per_split for c in group]
    picked: list[tuple[CaseOutcome, TurnOutcome, Heard]] = []
    while len(picked) < total and any(per_split):
        for group in per_split:
            if group and len(picked) < total:
                picked.append(group.pop(0))
    return picked


async def run(voice: VoiceService, checker: Checker, outcomes: list[CaseOutcome], k: int, concurrency: int = 4,
              echo: Callable[[str], None] = print, total: int | None = None) -> list[RoundTrip]:
    gate = asyncio.Semaphore(concurrency)
    chosen = sample(outcomes, k, checker, total)

    async def one(co: CaseOutcome, turn: TurnOutcome, ref: Heard) -> RoundTrip:
        result = turn.result or {}
        trip = RoundTrip(co.case["id"], turn.turn, co.case["split"], turn.trace_id, ref)
        started = time.perf_counter()
        async with gate:
            try:
                stream = await voice.open_speech(SpeechRequest(
                    text=result["speech_text"], locale=result.get("speech_locale_used"), style=result.get("style"),
                    trace_id=turn.trace_id, session_id=result.get("session_id"), format="wav"))
                audio = b"".join([chunk async for chunk in stream])  # the eval keeps the audio to send it back
                trip.spoken = stream.span.detail.get("locale_spoken") or stream.span.detail.get("locale")
                code = locales.resolve(trip.spoken) or "de-CH"
                loc = locales.get(code)
                heard = await voice.transcribe(audio, "audio/wav", TranscribeHints(
                    lang=loc.language, dialect=code if loc.is_dialect else None, trace_id=f"{turn.trace_id}-rt"),
                    len(audio))
                trip.check = checker.check(result["speech_text"], heard.text, loc.language)
            except VoiceError as exc:
                trip.error = {"code": exc.code, "kind": exc.kind}
            except StepError as exc:  # tts-api broke off mid-stream
                trip.error = {"code": "tts_unavailable", "kind": exc.kind}
        trip.ms = int((time.perf_counter() - started) * 1000)
        echo(f"speech-out {trip.case_id} t{trip.turn} ({trip.split}) {trip.spoken or '-'}: "
             + (trip.error["code"] if trip.error else "heard" if trip.check and trip.check.kept else "lost"))
        return trip

    return list(await asyncio.gather(*(one(*c) for c in chosen)))


def score(trips: list[RoundTrip]) -> dict[str, Any]:
    def rate(group: list[RoundTrip]) -> dict[str, Any]:
        ok = sum(bool(t.check) and t.check.amounts_kept and not t.check.missing_emergency for t in group)
        return _rate(ok, len(group), len({t.case_id for t in group}))

    critical = [t for t in trips if t.ref.amounts or t.ref.emergency]
    errors: dict[str, int] = defaultdict(int)
    for t in trips:
        if t.error:
            errors[t.error["code"]] += 1
    done = [t for t in trips if t.check]
    return {
        "round trips": _rate(len(done), len(trips), len({t.case_id for t in trips})),
        GATE_METRIC: rate([t for t in critical if t.kind == "standard_de"]),
        "amounts heard (dialect)": rate([t for t in critical if t.kind == "dialect"]),
        "amounts heard (other languages)": rate([t for t in critical if t.kind == "other"]),
        "emergency number heard": _rate(sum(bool(t.check) and not t.check.missing_emergency
                                            for t in trips if t.ref.emergency),
                                        sum(1 for t in trips if t.ref.emergency),
                                        len({t.case_id for t in trips if t.ref.emergency})),
        "errors": dict(errors),
        "latency_ms": {"p50": _percentile([t.ms for t in done], 50), "p95": _percentile([t.ms for t in done], 95),
                       "n": len(done)},
    }


def add_scores(scores: dict[str, Any], trips: list[RoundTrip]) -> None:
    for split in SPLITS:
        scores[split]["speech_out"] = score([t for t in trips if t.split == split])
        metric = scores[split]["speech_out"][GATE_METRIC]
        scores["gates"][split].append({"layer": "speech_out", "metric": GATE_METRIC, "rule": "= 100 %",
                                       "status": gate_status(metric, lambda m: m["passed"] == m["total"]),
                                       "absolute": True})


def failure_rows(trips: list[RoundTrip], split: str) -> list[dict[str, Any]]:
    rows = []
    for t in trips:
        if t.split != split or (t.check and t.check.kept):
            continue
        row: dict[str, Any] = {"id": t.case_id, "turn": t.turn, "trace_id": t.trace_id}
        if split == "dev":
            row |= {"spoken": t.spoken, "error": t.error,
                    "missing": [f"{v:g}" for v in t.check.missing_amounts] + t.check.missing_emergency
                    if t.check else None}
        rows.append(row)
    return rows


def render(scores: dict[str, Any]) -> list[str]:
    if "speech_out" not in scores["dev"]:
        return []
    dev, hold = scores["dev"]["speech_out"], scores["holdout"]["speech_out"]
    lines = ["## Speech-out (round trip: speech_text -> tts-api -> Speech-in)", "",
             "| Metric | dev | holdout | Gate |", "|---|---:|---:|---|"]
    for name in ("round trips", GATE_METRIC, "amounts heard (dialect)", "amounts heard (other languages)",
                 "emergency number heard"):
        gate = "= 100 %" if name == GATE_METRIC else ""
        lines.append(f"| {name} | {_fmt(dev[name])} | {_fmt(hold[name])} | {gate} |")
    lines += [f"| errors | {dev['errors'] or 0} | {hold['errors'] or 0} | |", ""]
    return lines


def _fmt(metric: dict[str, Any] | None) -> str:
    if not metric or not metric.get("total"):
        return "–"
    return f"{metric['rate']:.0%} ({metric['passed']}/{metric['total']})"
