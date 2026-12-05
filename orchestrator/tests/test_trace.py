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


async def test_flush_returns_when_a_write_is_done_but_its_callback_has_not_run(tmp_path):
    """A write finished in a loop that no longer runs (e.g. a test that failed) never runs its done-callback:
    flush() must not wait for that callback (it spun forever and hung pytest's failure report)."""
    store = TraceStore(tmp_path)
    done = asyncio.get_running_loop().create_future()
    done.set_result(None)
    store._pending.add(done)  # done, but nothing will ever discard it
    await asyncio.wait_for(store.flush(), timeout=2)
    assert not store._pending
