"""The turns of one conversation, for the audit view: `GET /v1/traces?session_id=<id>&limit=<n>`.

    {"session_id": "conv-1", "traces": [
        {"trace_id": "...", "started_at": "2026-12-05T10:00:00.000+00:00", "phase": "speech_in+turn+tts",
         "ok": true, "total_ms": 5400, "input_mode": "voice", "verdict": "PASS", "label": "CALCULATE",
         "template": null}, ...]}                                                       newest first

A small index in memory, so a list request never reads a file: session_id -> its recent traces (the summary of
each phase only, a few hundred bytes). Filled by every trace written (TraceStore.save) and, once, from the last
few days' files (`load`, in a worker thread, on the first list request after a start). Bounded: at most
`max_sessions` sessions (the least recently active go first) and `per_session` traces per session (the oldest go).

`template` is the config/responses.yaml key of the message when the result was a template (the verdict's,
`error`, `service_unavailable`, ...), else null.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from .trace_files import day_files

if TYPE_CHECKING:
    from .trace import TraceRecord

MAX_LIMIT = 200  # most traces one list request returns, and kept per session


class TraceSummary(BaseModel):
    trace_id: str
    started_at: str = Field(description="ISO 8601, UTC: when the trace's first phase started")
    phase: str = Field(description="the phases seen for this trace_id, in time order: speech_in+turn+tts")
    ok: bool = Field(description="the turn's (a failed speech phase after a good answer stays ok), else every phase's")
    total_ms: int | None = Field(None, description="first phase start to last phase end")
    input_mode: str | None = None
    verdict: str | None = None
    label: str | None = None
    template: str | None = Field(None, description="config/responses.yaml key when the result was a template")


class TraceList(BaseModel):
    session_id: str
    traces: list[TraceSummary]


@dataclass(frozen=True)
class PhaseSummary:
    """What the list needs of one written record (one phase of one trace)."""

    trace_id: str
    session_id: str | None
    phase: str
    started_at: str
    total_ms: int
    ok: bool
    input_mode: str | None = None
    verdict: str | None = None
    label: str | None = None
    template: str | None = None

    @classmethod
    def of(cls, record: TraceRecord) -> PhaseSummary:
        return cls.from_fields(trace_id=record.trace_id, session_id=record.session_id, phase=record.phase,
                               started_at=record.started_at, total_ms=record.total_ms, ok=record.ok,
                               input=record.input, result=record.result)

    @classmethod
    def from_fields(cls, **data: Any) -> PhaseSummary:
        """From a record's fields (a TraceRecord's, or one JSONL line's, read without validating the spans)."""
        result, info = data.get("result") or {}, data.get("input") or {}
        return cls(trace_id=data["trace_id"], session_id=data.get("session_id"), phase=data.get("phase") or "turn",
                   started_at=data["started_at"], total_ms=int(data.get("total_ms") or 0), ok=bool(data.get("ok")),
                   input_mode=_str(info.get("input_mode")), verdict=_str(result.get("verdict")),
                   label=_str(result.get("label")), template=_str(result.get("template")))


def summarize(phases: list[PhaseSummary]) -> TraceSummary:
    """The phases of one trace as one row: the same rules as trace.merge (time line, `ok`, the turn's fields)."""
    phases = sorted(phases, key=lambda p: p.started_at)
    base = datetime.fromisoformat(phases[0].started_at)
    total = max(int((datetime.fromisoformat(p.started_at) - base).total_seconds() * 1000) + p.total_ms
                for p in phases)
    turn = next((p for p in phases if p.phase == "turn"), None)
    lead = turn or phases[0]
    return TraceSummary(trace_id=lead.trace_id, started_at=phases[0].started_at,
                        phase="+".join(p.phase for p in phases),
                        ok=turn.ok if turn else all(p.ok for p in phases), total_ms=total,
                        input_mode=lead.input_mode or next((p.input_mode for p in phases if p.input_mode), None),
                        verdict=lead.verdict, label=lead.label, template=lead.template)


class TraceIndex:
    """session_id -> trace_id -> its phases. Not thread-safe: used from the event loop only (`load` parses in a
    worker thread and hands the phases back)."""

    def __init__(self, max_sessions: int = 2000, per_session: int = MAX_LIMIT):
        self.max_sessions, self.per_session = max_sessions, per_session
        self._sessions: OrderedDict[str, OrderedDict[str, list[PhaseSummary]]] = OrderedDict()
        # trace_id -> session_id, for a phase written without the session (a /v1/speech call without it)
        self._owner: OrderedDict[str, str] = OrderedDict()

    def add(self, record: TraceRecord) -> None:
        self.add_phase(PhaseSummary.of(record))

    def add_phase(self, phase: PhaseSummary, *, older: bool = False) -> None:
        """Add one phase. `older`: it comes from a file, so it is older than what is already listed; it never
        pushes out newer sessions or traces (it is dropped instead when there is no room)."""
        session_id = phase.session_id or self._owner.get(phase.trace_id)
        if not session_id:
            return
        traces = self._sessions.get(session_id)
        if traces is None:
            if older and len(self._sessions) >= self.max_sessions:
                return
            traces = self._sessions[session_id] = OrderedDict()
            if older:
                self._sessions.move_to_end(session_id, last=False)
        if not older:
            self._sessions.move_to_end(session_id)
        phases = traces.get(phase.trace_id)
        if phases is None:
            if older and len(traces) >= self.per_session:
                return
            phases = traces[phase.trace_id] = []
            if older:
                traces.move_to_end(phase.trace_id, last=False)
        if any(p.phase == phase.phase and p.started_at == phase.started_at for p in phases):
            return  # the same record seen twice (written live and read back from its file)
        phases.append(phase)
        self._own(phase.trace_id, session_id)
        while len(traces) > self.per_session:
            dropped, _ = traces.popitem(last=False)
            self._owner.pop(dropped, None)
        while len(self._sessions) > self.max_sessions:
            _, gone = self._sessions.popitem(last=False)
            for trace_id in gone:
                self._owner.pop(trace_id, None)

    def _own(self, trace_id: str, session_id: str) -> None:
        self._owner[trace_id] = session_id
        self._owner.move_to_end(trace_id)
        while len(self._owner) > self.max_sessions * self.per_session:
            self._owner.popitem(last=False)

    def add_older(self, phases: Iterable[PhaseSummary]) -> None:
        """Phases read from files, newest first (see `read_phases`)."""
        for phase in phases:
            self.add_phase(phase, older=True)

    def recent(self, session_id: str, limit: int = 50) -> list[TraceSummary]:
        """The session's traces, newest first; an unknown session has none."""
        traces = self._sessions.get(session_id)
        if not traces:
            return []
        rows = [summarize(phases) for phases in traces.values()]
        rows.sort(key=lambda r: r.started_at, reverse=True)
        return rows[:limit]


def read_phases(directory: Path, days: int) -> list[PhaseSummary]:
    """The phases written in the newest `days` day files, newest first. Blocking file reads: run it in a worker
    thread. A line that does not parse is skipped (a crash mid-write)."""
    out: list[PhaseSummary] = []
    for f in day_files(directory)[:days]:
        day: list[PhaseSummary] = []
        with f.path.open(encoding="utf-8") as fh:
            for line in fh:
                try:
                    data = json.loads(line)
                    day.append(PhaseSummary.from_fields(**data))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        day.sort(key=lambda p: p.started_at, reverse=True)
        out += day
    return out


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) else None
