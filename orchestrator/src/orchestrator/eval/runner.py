"""Send each case's turns through Pipeline.run_turn(), one session per case, several cases at a time.

What is sent per turn: the turn's `std_de` when it has one (what Speech-in produces for Swiss German speech,
input_mode "voice", with the case's dialect as the detected one), else the user's text (input_mode "text").
The locale is the case's `lang`; one css_config cannot resolve (pt, es, "mix") falls back to the default.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from css_config import locales

from ..clients.base import StepError
from ..clients.privacy import FilterResult
from ..models import DialectHint, TurnRequest
from ..pipeline import Pipeline, TurnLocale
from ..trace import Trace

# Rough Apertus calls per turn, for the budget printed before a run: privacy 1, guardrails 0-1,
# answer-engine understand 1 + compose 1-5 (tool rounds) + dialect 0-2 + repair 0-1 + summarize 0-1.
CALLS_PER_TURN_TYPICAL = 5
CALLS_PER_TURN_MAX = 11


@dataclass
class TurnOutcome:
    case_id: str
    turn: int  # 1-based
    trace_id: str
    ms: int
    result: dict[str, Any] | None = None  # TurnResult as JSON
    # {"step", "kind"}: the first step that failed. The turn may still have a result: the reviewed message
    # policy.py chose for the failure.
    error: dict[str, Any] | None = None
    sent: str = ""  # the text the turn sent (std_de or the user's words)
    masked: dict[str, Any] | None = None  # privacy-filter's output (clean_text, pii_found, categories, llm_checked)
    traced: bool = False  # a trace record exists for this turn
    apertus_calls: int = 0
    answer_spans: list[dict[str, Any]] = field(default_factory=list)  # {name, ok, detail, ms}: answer + its children
    # per-turn results of the layers computed after the run (eval/retrieval.py, judge.py, speech.py)
    retrieval: dict[str, Any] | None = None
    judge: dict[str, Any] | None = None
    speech: dict[str, Any] | None = None


@dataclass
class CaseOutcome:
    case: dict[str, Any]
    turns: list[TurnOutcome] = field(default_factory=list)


class RecordingPipeline(Pipeline):
    """The pipeline, plus what the privacy-filter layer scores: each turn's privacy-filter output by trace id.
    Eval only: the served API keeps none of it."""

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.masked: dict[str, FilterResult] = {}

    async def privacy(self, trace: Trace, text: str, locale: TurnLocale) -> FilterResult:
        result = await super().privacy(trace, text, locale)
        self.masked[trace.trace_id] = result
        return result


@dataclass
class RunState:
    max_failures: int
    chain_failures: int = 0
    stopped: bool = False


def sent_text(turn: dict[str, Any]) -> str:
    """What the chain receives for a case turn: the Standard German transcript of a spoken dialect turn, else the
    user's text."""
    return turn.get("std_de") or turn["user"]


def turn_request(case: dict[str, Any], index: int, session_id: str, trace_id: str) -> TurnRequest:
    turn = case["turns"][index]
    spoken = bool(turn.get("std_de"))
    code = locales.resolve(case.get("lang"))
    dialect = None
    if spoken and code and locales.get(code).is_dialect:
        dialect = DialectHint(locale=code, confidence=1.0)  # oracle detection until Speech-in is in the loop
    return TurnRequest(text=sent_text(turn), locale=case.get("lang"), session_id=session_id,
                       trace_id=trace_id, input_mode="voice" if spoken else "text", dialect=dialect)


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._:\-]", "-", value)[:100]


def count_failure(state: RunState, echo: Callable[[str], None]) -> None:
    """One more turn ended without a result; stop starting new ones at `max_failures` (a service is down)."""
    state.chain_failures += 1
    if state.max_failures and state.chain_failures >= state.max_failures and not state.stopped:
        state.stopped = True
        echo(f"stopping: {state.chain_failures} turns failed in the chain (--max-failures)")


async def run_one_turn(pipeline: Pipeline, case_id: str, turn_no: int, request: TurnRequest, state: RunState,
                       echo: Callable[[str], None], started: float | None = None) -> TurnOutcome:
    """One turn through run_turn(), timed (from `started` when an earlier step, e.g. Speech-in, belongs to it),
    with its trace looked up."""
    started = time.perf_counter() if started is None else started
    turn = TurnOutcome(case_id, turn_no, request.trace_id or "", 0, sent=request.text)
    try:
        turn.result = (await pipeline.run_turn(request)).model_dump(mode="json")
        failures = turn.result.get("failures") or []  # a step failed, the policy still gave a template
        turn.error = dict(failures[0]) if failures else None
    except StepError as exc:
        turn.error = {"step": exc.step, "kind": exc.kind}
    if turn.error:
        count_failure(state, echo)
    turn.ms = int((time.perf_counter() - started) * 1000)
    if (masked := getattr(pipeline, "masked", {}).pop(turn.trace_id, None)) is not None:
        turn.masked = masked.model_dump(include={"clean_text", "pii_found", "categories", "llm_checked"})
    record = await pipeline.store.get(turn.trace_id)
    turn.traced = record is not None
    turn.apertus_calls = record.apertus_calls if record else 0
    if record is not None:
        turn.answer_spans = [{"name": s.name, "ok": s.ok, "detail": s.detail, "ms": s.ms} for s in record.spans
                             if s.name == "answer" or s.name.startswith("answer.")]
    return turn


async def run_cases(pipeline: Pipeline, cases: list[dict[str, Any]], run_id: str, concurrency: int = 4,
                    max_failures: int = 5, echo: Callable[[str], None] = print) -> tuple[list[CaseOutcome], RunState]:
    """Every case in its own session; at most `concurrency` cases at once; turns of a case in order.
    Stops starting new turns once `max_failures` turns ended without a result (a service is down)."""
    state = RunState(max_failures=max_failures)
    gate = asyncio.Semaphore(concurrency)
    done = 0

    async def one(case: dict[str, Any]) -> CaseOutcome:
        nonlocal done
        outcome = CaseOutcome(case)
        session_id = _safe(f"eval-{run_id}-{case['id']}")
        async with gate:
            for index in range(len(case["turns"])):
                if state.stopped:
                    break
                trace_id = _safe(f"{run_id}-{case['id']}-t{index + 1}")
                request = turn_request(case, index, session_id, trace_id)
                outcome.turns.append(await run_one_turn(pipeline, case["id"], index + 1, request, state, echo))
            with contextlib.suppress(StepError):  # housekeeping, not part of the score: sessions also expire
                await pipeline.forget(session_id)
        done += 1
        last = outcome.turns[-1] if outcome.turns else None
        got = (last.result or {}).get("label") if last and last.result else (last.error if last else "not run")
        echo(f"[{done}/{len(cases)}] {case['id']} ({case['split']}) {len(outcome.turns)}/{len(case['turns'])} "
             f"turns, last: expected {case['turns'][-1]['behaviour']}, got {got}")
        return outcome

    outcomes = await asyncio.gather(*(one(c) for c in cases))
    await pipeline.store.flush()
    return list(outcomes), state
