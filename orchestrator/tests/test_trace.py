from __future__ import annotations

import asyncio
import json

import pytest

from orchestrator.clients.answer import TraceStep
from orchestrator.clients.base import StepError
from orchestrator.trace import Trace, TraceStore

pytestmark = pytest.mark.anyio


async def test_span_records_timing_ok_and_error_kind():
    trace = Trace("t1", "s1")
    with trace.span("privacy", lang="de") as span:
        span.detail["pii_found"] = False
    with pytest.raises(StepError), trace.span("guardrails"):
        raise StepError("guardrails", "timeout")
    first, second = trace.spans
    assert first.name == "privacy" and first.ok and first.detail == {"lang": "de", "pii_found": False}
    assert second.ok is False and second.error == "timeout"


async def test_cancelled_span():
    trace = Trace("t1")
    with pytest.raises(asyncio.CancelledError), trace.span("answer"):
        raise asyncio.CancelledError
    assert trace.spans[0].error == "cancelled"


async def test_children_and_apertus_calls():
    trace = Trace("t1")
    trace.add_children("answer", [TraceStep(name="understand", ms=10, model="m"),
                                  TraceStep(name="retrieve", ms=5),
                                  TraceStep(name="compose", ms=20, model="m", detail={"tool_calls": ["a", "b"]})])
    names = [(s.name, s.parent, s.start_ms) for s in trace.spans]
    assert names == [("answer.understand", "answer", 0), ("answer.retrieve", "answer", 10),
                     ("answer.compose", "answer", 15)]
    assert trace.apertus_calls == 1 + 3  # understand, compose with two tool rounds


async def test_children_with_start_times_and_tool_calls_inside_compose():
    trace = Trace("t1")
    # answer-engine records a tool call before the compose step that contains it (compose ends last)
    trace.add_children("answer", [
        TraceStep(name="understand", ms=10, model="m", start_ms=0),
        TraceStep(name="calculator", ms=0, start_ms=11),
        TraceStep(name="tool.search_knowledge", ms=7, start_ms=30, parent="compose",
                  detail={"result_chars": 900, "pages": ["page:1"]}),
        TraceStep(name="compose", ms=40, model="m", start_ms=12, detail={"tool_calls": ["search_knowledge"]})])
    spans = [(s.name, s.parent, s.start_ms, s.ms) for s in trace.spans]
    assert spans == [("answer.understand", "answer", 0, 10), ("answer.calculator", "answer", 11, 0),
                     ("answer.compose", "answer", 12, 40),
                     ("answer.tool.search_knowledge", "answer.compose", 30, 7)]
    assert trace.spans[-1].detail == {"result_chars": 900, "pages": ["page:1"]}
    assert trace.apertus_calls == 1 + 2  # tool calls are not model calls; the compose round after one is


async def test_store_writes_jsonl_and_reads_back(tmp_path):
    store = TraceStore(tmp_path, cache_size=1)
    records = []
    for i in range(20):  # written concurrently by worker threads: every line stays whole
        trace = Trace(f"t{i}", "s1")
        with trace.span("privacy"):
            pass
        records.append(trace.finish(ok=True))
        store.save(records[-1])
    await store.flush()
    lines = [json.loads(line) for f in tmp_path.glob("*.jsonl") for line in f.read_text().splitlines()]
    assert sorted(r["trace_id"] for r in lines) == sorted(f"t{i}" for i in range(20))
    found = await store.get("t3")  # evicted from the memory cache (size 1): read from the file
    assert found is not None and found.spans[0].name == "privacy"
    assert await store.get("nope") is None


async def test_flush_never_waits_on_a_finished_write_twice(tmp_path):
    """A finished write whose done-callback has not removed it from the pending set (seen at app shutdown under
    TestClient on Python 3.14: the lifespan hung at 100 % CPU in flush) must not make flush spin forever."""
    store = TraceStore(tmp_path)
    done = asyncio.get_running_loop().create_future()
    done.set_result(None)
    store._pending.add(done)  # finished, never discarded by a callback
    await asyncio.wait_for(store.flush(), timeout=2)
    assert not store._pending
