"""One trace per turn: a span per step, answer-engine's own steps as child spans, one JSONL line per turn.

    trace = Trace(trace_id, session_id)
    with trace.span("guardrails") as s:
        result = await clients.guardrails.check(...)
        s.detail["verdict"] = result.verdict
    record = trace.finish(result={...})
    store.save(record)                          # memory cache now, file write in a worker thread

Phases: a spoken turn is three HTTP calls with one trace_id: /v1/transcribe (phase `speech_in`), /v1/turn (`turn`),
/v1/speech (`tts`). Each call writes its own record (the log stays append-only); `store.get(trace_id)` merges them
into one record: spans on one time line, `phase` "speech_in+turn+tts", the turn's input and result at the top and
the other phases' under their name.

Files: <traces_dir>/<UTC date>.jsonl. What goes in: names, timings, verdicts, labels, counts, and the masked user
text only when privacy-filter fully ran (llm_checked). Never audio, never the raw text, never the transcript
(decided in E2E_PLAN.md).
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .clients.answer import TraceStep
from .clients.base import StepError
from .trace_index import TraceIndex, TraceSummary, read_phases


class Span(BaseModel):
    name: str
    parent: str | None = None
    start_ms: int = Field(0, description="offset from the start of the turn; children: from their parent's start")
    ms: int = 0
    ok: bool = True
    error: str | None = None  # StepError kind, "cancelled", or the exception type
    model: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)


class TraceRecord(BaseModel):
    trace_id: str
    session_id: str | None = None
    started_at: str  # ISO 8601, UTC
    total_ms: int = 0
    ok: bool = True
    input: dict[str, Any] = Field(default_factory=dict)
    spans: list[Span] = Field(default_factory=list)
    result: dict[str, Any] = Field(default_factory=dict)
    apertus_calls: int = Field(0, description="model calls seen in the spans (privacy, guardrails, answer steps)")
    phase: str = Field("turn", description="speech_in | turn | tts; merged records: the phases joined with +")


class Trace:
    """Builds the record of one phase (usually one turn) while it runs. Not shared between turns."""

    def __init__(self, trace_id: str, session_id: str | None = None, phase: str = "turn", **input_info: Any):
        self.trace_id, self.session_id, self.phase = trace_id, session_id, phase
        self.started_at = datetime.now(UTC)
        self._t0 = time.perf_counter()
        self.input: dict[str, Any] = dict(input_info)
        self.spans: list[Span] = []
        self.apertus_calls = 0
        self._open: dict[int, float] = {}  # id(span) -> perf_counter at its start

    def _offset(self) -> int:
        return int((time.perf_counter() - self._t0) * 1000)

    @contextmanager
    def span(self, name: str, **detail: Any) -> Iterator[Span]:
        span = self.begin(name, **detail)
        try:
            yield span
        except BaseException as exc:  # recorded, then re-raised: CancelledError included
            self.end(span, exc)
            raise
        self.end(span)

    def begin(self, name: str, **detail: Any) -> Span:
        """Open a span that cannot live in one `with` block (a stream relayed after the handler returned)."""
        span = Span(name=name, start_ms=self._offset(), detail=dict(detail))
        self._open[id(span)] = time.perf_counter()
        return span

    def end(self, span: Span, exc: BaseException | None = None) -> None:
        """Close a span from `begin`: its duration, and the error kind when `exc` is given. Once only."""
        started = self._open.pop(id(span), None)
        if started is None:
            return
        if exc is not None:
            span.ok = False
            span.error = _error_kind(exc)
        span.ms = int((time.perf_counter() - started) * 1000)
        self.spans.append(span)

    def add_children(self, parent: str, steps: Iterable[TraceStep]) -> None:
        """answer-engine's trace.steps as child spans of `parent`, offsets from the parent's start. A step with its own
        `start_ms` keeps it; older answer-engines send durations only: those steps are laid end to end. A step that
        ran inside another (a tool call inside compose) becomes a grandchild: `answer.tool.search_knowledge` with
        parent `answer.compose`."""
        ordered = list(steps)
        if all(s.start_ms is not None for s in ordered):
            ordered.sort(key=lambda s: s.start_ms or 0)  # timeline order (tool calls are recorded before compose)
        offset = 0
        for step in ordered:
            start = step.start_ms if step.start_ms is not None else offset
            self.spans.append(Span(name=f"{parent}.{step.name}",
                                   parent=f"{parent}.{step.parent}" if step.parent else parent,
                                   start_ms=start, ms=step.ms, ok=step.ok, model=step.model,
                                   detail=_child_detail(step)))
            if step.parent is None:
                offset = max(offset, start + step.ms)
            if step.model:
                self.apertus_calls += 1 + len(step.detail.get("tool_calls") or [])

    def cancelled(self) -> None:
        """The turn was cancelled (the client went away): a `cancelled` span at that moment, naming the step that
        was in flight (its own span says `cancelled` too)."""
        step = next((s.name for s in reversed(self.spans) if s.error == "cancelled"), None)
        self.spans.append(Span(name="cancelled", start_ms=self._offset(), ok=False, error="cancelled",
                               detail={"step": step}))

    def timings(self) -> dict[str, int]:
        out = {s.name: s.ms for s in self.spans if s.parent is None}
        out["total"] = self._offset()
        return out

    def finish(self, ok: bool, result: dict[str, Any] | None = None) -> TraceRecord:
        return TraceRecord(trace_id=self.trace_id, session_id=self.session_id,
                           started_at=self.started_at.isoformat(timespec="milliseconds"), total_ms=self._offset(),
                           ok=ok, input=self.input, spans=list(self.spans), result=result or {},
                           apertus_calls=self.apertus_calls, phase=self.phase)


def _error_kind(exc: BaseException) -> str:
    if isinstance(exc, StepError):
        return exc.kind
    if isinstance(exc, (asyncio.CancelledError, GeneratorExit)):  # GeneratorExit: a relayed stream was abandoned
        return "cancelled"
    return type(exc).__name__


def merge(records: list[TraceRecord]) -> TraceRecord:
    """The phases of one trace_id as one record. Top-level spans move onto the first phase's time line (children
    stay relative to their parent). The turn's input and result stay at the top level, as for a typed turn; the
    other phases' are kept under their phase name. `ok` is the turn's when there is one (a failed speech phase
    after a good answer is an error in its own span, not a failed turn), else every phase's."""
    if len(records) == 1:
        return records[0]
    records = sorted(records, key=lambda r: r.started_at)
    base = datetime.fromisoformat(records[0].started_at)
    spans: list[Span] = []
    inputs: dict[str, Any] = {}
    results: dict[str, Any] = {}
    total = 0
    for r in records:
        shift = int((datetime.fromisoformat(r.started_at) - base).total_seconds() * 1000)
        spans += [s if s.parent else s.model_copy(update={"start_ms": s.start_ms + shift}) for s in r.spans]
        total = max(total, shift + r.total_ms)
        if r.phase == "turn":
            inputs.update(r.input)
            results.update(r.result)
        else:
            inputs[r.phase] = r.input
            results[r.phase] = r.result
    turns = [r for r in records if r.phase == "turn"]
    return TraceRecord(trace_id=records[0].trace_id,
                       session_id=next((r.session_id for r in records if r.session_id), None),
                       started_at=records[0].started_at, total_ms=total, ok=all(r.ok for r in turns or records),
                       input=inputs, spans=spans, result=results, apertus_calls=sum(r.apertus_calls for r in records),
                       phase="+".join(r.phase for r in records))


def _child_detail(step: TraceStep) -> dict[str, Any]:
    detail = {k: v for k, v in step.detail.items() if isinstance(v, (str, int, float, bool, list)) or v is None}
    if step.usage:
        detail["usage"] = step.usage
    return detail


class TraceStore:
    """Recent traces in memory (LRU) for GET /v1/traces/{id}; every trace appended to the day's JSONL file in a
    worker thread, so the event loop never waits on the disk; and a session index (trace_index.py) for
    GET /v1/traces?session_id=, so listing a conversation never reads a file either."""

    def __init__(self, directory: Path, cache_size: int = 1000, index: TraceIndex | None = None,
                 index_days: int = 3):
        self.directory = directory
        self.cache_size = cache_size
        self._cache: OrderedDict[str, list[TraceRecord]] = OrderedDict()  # trace_id -> its phases, in order
        self._lock = threading.Lock()  # one writer at a time: lines never interleave
        self._pending: set[asyncio.Future[None]] = set()
        self.index = index or TraceIndex()
        self.index_days = index_days
        self._index_loaded = index_days == 0
        self._index_loading: asyncio.Lock | None = None

    def save(self, record: TraceRecord) -> None:
        """Keep one phase of a trace (a later phase with the same trace_id is added to it, never replaces it)."""
        self.index.add(record)
        if self.cache_size:
            self._cache.setdefault(record.trace_id, []).append(record)
            self._cache.move_to_end(record.trace_id)
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # no event loop (a script): write now
            self._append(record)
            return
        task = loop.create_task(asyncio.to_thread(self._append, record))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def flush(self) -> None:
        """Wait for every pending file write (shutdown, tests, end of an eval run). Waits on what is not done
        yet, never on the done-callbacks: those do not run when the write's loop has stopped (a failed test)."""
        while running := [t for t in self._pending if not t.done()]:
            await asyncio.gather(*running, return_exceptions=True)
        self._pending.clear()

    async def get(self, trace_id: str) -> TraceRecord | None:
        """Every phase of the trace, merged (see `merge`); None if unknown."""
        if records := self._cache.get(trace_id):
            return merge(records)
        await self.flush()
        records = await asyncio.to_thread(self._find, trace_id)
        return merge(records) if records else None

    async def recent(self, session_id: str, limit: int = 50) -> list[TraceSummary]:
        """A session's traces, newest first, from memory. The first call after a start also reads the newest
        `index_days` day files once (in a worker thread), so a restart does not empty the list."""
        if not self._index_loaded:
            self._index_loading = self._index_loading or asyncio.Lock()
            async with self._index_loading:
                if not self._index_loaded:
                    self.index.add_older(await asyncio.to_thread(read_phases, self.directory, self.index_days))
                    self._index_loaded = True
        return self.index.recent(session_id, limit)

    def _file_for(self, record: TraceRecord) -> Path:
        return self.directory / f"{record.started_at[:10]}.jsonl"

    def _append(self, record: TraceRecord) -> None:
        line = record.model_dump_json() + "\n"
        with self._lock:
            self.directory.mkdir(parents=True, exist_ok=True)
            with self._file_for(record).open("a", encoding="utf-8") as fh:
                fh.write(line)

    def _find(self, trace_id: str) -> list[TraceRecord]:
        """Every line of `trace_id`, newest day first. The phases of one trace are minutes apart: after the first
        file with a match, only the day before is read too (a trace across midnight)."""
        if not self.directory.is_dir():
            return []
        needle = f'"trace_id":{json.dumps(trace_id)}'
        found: list[TraceRecord] = []
        files_after_match = None
        for path in sorted(self.directory.glob("*.jsonl"), reverse=True):  # newest day first
            if files_after_match is not None:
                files_after_match += 1
                if files_after_match > 1:
                    break
            with path.open(encoding="utf-8") as fh:
                for line in fh:
                    if needle in line:
                        record = TraceRecord.model_validate_json(line)
                        if record.trace_id == trace_id:
                            found.append(record)
            if found and files_after_match is None:
                files_after_match = 0
        return found
