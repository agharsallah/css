"""One trace per turn: a span per step, answer-engine's own steps as child spans, one JSONL line per turn.

    trace = Trace(trace_id, session_id)
    with trace.span("guardrails") as s:
        result = await clients.guardrails.check(...)
        s.detail["verdict"] = result.verdict
    record = trace.finish(result={...})
    store.save(record)                          # memory cache now, file write in a worker thread

Files: <traces_dir>/<UTC date>.jsonl. What goes in: names, timings, verdicts, labels, counts, and the masked user
text only when privacy-filter fully ran (llm_checked). Never audio, never the raw text (decided in E2E_PLAN.md).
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


class Trace:
    """Builds the record of one turn while it runs. Not shared between turns."""

    def __init__(self, trace_id: str, session_id: str | None = None, **input_info: Any):
        self.trace_id, self.session_id = trace_id, session_id
        self.started_at = datetime.now(UTC)
        self._t0 = time.perf_counter()
        self.input: dict[str, Any] = dict(input_info)
        self.spans: list[Span] = []
        self.apertus_calls = 0

    def _offset(self) -> int:
        return int((time.perf_counter() - self._t0) * 1000)

    @contextmanager
    def span(self, name: str, **detail: Any) -> Iterator[Span]:
        span = Span(name=name, start_ms=self._offset(), detail=dict(detail))
        started = time.perf_counter()
        try:
            yield span
        except BaseException as exc:  # recorded, then re-raised: CancelledError included
            span.ok = False
            span.error = _error_kind(exc)
            raise
        finally:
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

    def timings(self) -> dict[str, int]:
        out = {s.name: s.ms for s in self.spans if s.parent is None}
        out["total"] = self._offset()
        return out

    def finish(self, ok: bool, result: dict[str, Any] | None = None) -> TraceRecord:
        return TraceRecord(trace_id=self.trace_id, session_id=self.session_id,
                           started_at=self.started_at.isoformat(timespec="milliseconds"), total_ms=self._offset(),
                           ok=ok, input=self.input, spans=list(self.spans), result=result or {},
                           apertus_calls=self.apertus_calls)


def _error_kind(exc: BaseException) -> str:
    if isinstance(exc, StepError):
        return exc.kind
    if isinstance(exc, asyncio.CancelledError):
        return "cancelled"
    return type(exc).__name__


def _child_detail(step: TraceStep) -> dict[str, Any]:
    detail = {k: v for k, v in step.detail.items() if isinstance(v, (str, int, float, bool, list)) or v is None}
    if step.usage:
        detail["usage"] = step.usage
    return detail


class TraceStore:
    """Recent traces in memory (LRU) for GET /v1/traces/{id}; every trace appended to the day's JSONL file in a
    worker thread, so the event loop never waits on the disk."""

    def __init__(self, directory: Path, cache_size: int = 1000):
        self.directory = directory
        self.cache_size = cache_size
        self._cache: OrderedDict[str, TraceRecord] = OrderedDict()
        self._lock = threading.Lock()  # one writer at a time: lines never interleave
        self._pending: set[asyncio.Future[None]] = set()

    def save(self, record: TraceRecord) -> None:
        if self.cache_size:
            self._cache[record.trace_id] = record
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
        """Wait for every pending file write (shutdown, tests, end of an eval run)."""
        while self._pending:
            await asyncio.gather(*list(self._pending), return_exceptions=True)

    async def get(self, trace_id: str) -> TraceRecord | None:
        if (record := self._cache.get(trace_id)) is not None:
            return record
        await self.flush()
        return await asyncio.to_thread(self._find, trace_id)

    def _file_for(self, record: TraceRecord) -> Path:
        return self.directory / f"{record.started_at[:10]}.jsonl"

    def _append(self, record: TraceRecord) -> None:
        line = record.model_dump_json() + "\n"
        with self._lock:
            self.directory.mkdir(parents=True, exist_ok=True)
            with self._file_for(record).open("a", encoding="utf-8") as fh:
                fh.write(line)

    def _find(self, trace_id: str) -> TraceRecord | None:
        if not self.directory.is_dir():
            return None
        needle = f'"trace_id":{json.dumps(trace_id)}'
        for path in sorted(self.directory.glob("*.jsonl"), reverse=True):  # newest day first
            with path.open(encoding="utf-8") as fh:
                for line in fh:
                    if needle in line:
                        record = TraceRecord.model_validate_json(line)
                        if record.trace_id == trace_id:
                            return record
        return None
