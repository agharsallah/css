"""Trace indexing (incremental, bounded), filters, stats, service map, sessions, detail."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx

from devdash.demo import append_live_trace
from devdash.hub import Hub
from devdash.settings import Settings
from devdash.sources.base import Context
from devdash.sources.traces import TracesSource

from conftest import refresh


def make_source(settings: Settings) -> TracesSource:
    ctx = Context(settings=settings, hub=Hub(), http=httpx.AsyncClient())
    src = TracesSource(ctx)
    ctx.sources["traces"] = src
    return src


def test_index_reads_only_appended_bytes(make_settings: Any, repo: dict[str, Any]) -> None:
    src = make_source(make_settings())
    asyncio.run(src.refresh())
    count = len(src.rows)
    lines = src.lines_read
    assert count > 50 and src.bad_lines == 0
    asyncio.run(src.refresh())  # nothing new: nothing read
    assert src.lines_read == lines
    rec = append_live_trace(repo["trace_dir"], "live-x")
    asyncio.run(src.refresh())
    assert src.lines_read == lines + 1 and len(src.rows) == count + 1
    assert src.rows["live-x"].text == "Wie hoch ist die Prämie?"
    day = repo["trace_dir"] / f"{rec['started_at'][:10]}.jsonl"
    assert src.offsets[str(day)] == day.stat().st_size


def test_partial_line_waits_and_truncation_rereads_without_duplicates(make_settings: Any,
                                                                       repo: dict[str, Any]) -> None:
    src = make_source(make_settings())
    asyncio.run(src.refresh())
    day = sorted(Path(repo["trace_dir"]).glob("*.jsonl"))[-1]
    line = json.dumps({"trace_id": "half", "session_id": "s", "started_at": "2026-12-05T10:00:00+00:00",
                       "total_ms": 5, "ok": True, "spans": [], "input": {}, "result": {}})
    with day.open("a") as fh:
        fh.write(line[:20])  # a write in progress
    asyncio.run(src.refresh())
    assert "half" not in src.rows
    with day.open("a") as fh:
        fh.write(line[20:] + "\n")
    asyncio.run(src.refresh())
    assert "half" in src.rows and len(src.rows["half"].locs) == 1
    before = len(src.rows)
    content = day.read_text()
    day.write_text(content.splitlines(keepends=True)[0])  # replaced by a shorter file
    asyncio.run(src.refresh())
    assert len(src.rows) == before  # phases already seen are not added again
    assert all(len(r.locs) == len(r.phases) for r in src.rows.values())


def test_memory_is_bounded(make_settings: Any) -> None:
    src = make_source(make_settings(trace_max_rows=10))
    asyncio.run(src.refresh())
    assert len(src.rows) == 10 and src.dropped > 0
    newest = max(r.started_ms for r in src.rows.values())
    assert newest == src.sorted_rows()[0].started_ms


def test_voice_phases_merge_into_one_row_and_detail(client: Any) -> None:
    rows = client.get("/api/traces", params={"input_mode": "voice", "limit": 5}).json()["rows"]
    assert rows and rows[0]["phase"] == "speech_in+turn+tts"
    detail = client.get(f"/api/traces/{rows[0]['trace_id']}").json()
    names = [s["name"] for s in detail["record"]["spans"]]
    assert names[0] == "speech_in" and "tts" in names and "answer.compose" in names
    assert detail["record"]["phase"] == "speech_in+turn+tts"
    assert detail["position"]["of"] >= 1
    assert client.get("/api/traces/nope").status_code == 404


def test_prev_next_turn_of_the_session(client: Any) -> None:
    turns = client.get("/api/traces", params={"session": "conv-001", "order": "asc"}).json()["rows"]
    assert len(turns) == 3
    mid = client.get(f"/api/traces/{turns[1]['trace_id']}").json()
    assert mid["prev"] == turns[0]["trace_id"] and mid["next"] == turns[2]["trace_id"]
    assert mid["position"] == {"turn": 2, "of": 3}


def test_filters(client: Any) -> None:
    all_rows = client.get("/api/traces", params={"limit": 1000}).json()
    total = all_rows["total"]
    assert total == len(all_rows["rows"])
    em = client.get("/api/traces", params={"verdict": "EMERGENCY"}).json()
    assert em["total"] > 0 and all(r["verdict"] == "EMERGENCY" for r in em["rows"])
    timeout = client.get("/api/traces", params={"failure": "timeout"}).json()
    assert timeout["total"] > 0 and all("answer:timeout" in r["failures"] for r in timeout["rows"])
    failed = client.get("/api/traces", params={"status": "failed"}).json()
    assert failed["total"] >= timeout["total"] and all(r["status"] != "ok" for r in failed["rows"])
    fr = client.get("/api/traces", params={"locale": "fr-CH,it-CH"}).json()
    assert {r["locale"] for r in fr["rows"]} == {"fr-CH", "it-CH"}
    slow = client.get("/api/traces", params={"min_ms": 10000}).json()
    assert all(r["total_ms"] >= 10000 for r in slow["rows"])
    q = client.get("/api/traces", params={"q": "selbstbehalt"}).json()
    assert q["total"] > 0 and all("Selbstbehalt" in r["text"] for r in q["rows"])
    recent = client.get("/api/traces", params={"since": "30m"}).json()
    assert 0 < recent["total"] < total
    evals = client.get("/api/traces", params={"source": "eval"}).json()
    assert evals["total"] == 6 and all(r["source"] == "eval" for r in evals["rows"])


def test_sort_and_paging(client: Any) -> None:
    page1 = client.get("/api/traces", params={"limit": 10, "sort": "total_ms"}).json()["rows"]
    page2 = client.get("/api/traces", params={"limit": 10, "offset": 10, "sort": "total_ms"}).json()["rows"]
    ms = [r["total_ms"] for r in page1 + page2]
    assert ms == sorted(ms, reverse=True)
    newest = client.get("/api/traces", params={"limit": 3}).json()["rows"]
    assert newest[0]["started_ms"] >= newest[1]["started_ms"] >= newest[2]["started_ms"]


def test_facets(client: Any) -> None:
    facets = client.get("/api/traces/facets").json()["facets"]
    assert dict(facets["verdict"])["EMERGENCY"] > 0
    assert "timeout" in dict(facets["failure"]) and "circuit_open" in dict(facets["failure"])
    assert dict(facets["source"]).keys() >= {"live", "eval"}


def test_stats(client: Any) -> None:
    stats = client.get("/api/traces/stats", params={"since": "24h", "buckets": 30}).json()
    assert stats["total"] > 50
    assert sum(b["turns"] for b in stats["series"]) == stats["total"]
    for name in ("total", "privacy", "guardrails", "answer", "answer.compose"):
        p = stats["steps"][name]
        assert p["p50"] <= p["p95"] <= p["p99"] <= p["max"]
    by_service = {e["service"]: e for e in stats["errors"]["by_service"]}
    assert by_service["answer"]["errors"] > 0 and 0 < by_service["answer"]["rate"] < 1
    kinds = dict(stats["errors"]["by_kind"])
    assert kinds["timeout"] > 0 and kinds["KnowledgeError"] > 0
    assert stats["errors"]["circuit_open"] == kinds["circuit_open"] > 0
    assert stats["apertus"]["tokens"] > 0 and stats["apertus"]["calls_per_turn"] > 0
    assert dict(stats["distributions"]["input_mode"])["voice"] > 0
    assert dict(stats["tts"]["providers"])["elevenlabs"] > 0
    assert stats["kpis"]["error_rate"] is not None and stats["kpis"]["p95_ms"] > 0


def test_service_map(client: Any) -> None:
    m = client.get("/api/traces/servicemap", params={"since": "24h"}).json()
    edges = {(e["from"], e["to"]): e for e in m["edges"]}
    assert edges[("browser", "orchestrator")]["calls"] == m["turns"]
    assert edges[("orchestrator", "answer")]["errors"] > 0
    assert edges[("answer", "knowledge")]["calls"] > 0 and edges[("answer", "knowledge")]["p95"] > 0
    assert edges[("orchestrator", "tts")]["calls"] > 0
    assert edges[("orchestrator", "sign")]["calls"] == 0


def test_sessions(client: Any) -> None:
    sessions = client.get("/api/traces/sessions").json()
    assert sessions["total"] > 20
    s = client.get("/api/traces/sessions/conv-000").json()
    assert [t["trace_id"] for t in s["turns"]] == sorted(t["trace_id"] for t in s["turns"])
    calc = [t for t in s["turns"] if t["label"] == "CALCULATE"]
    assert calc and calc[0]["hints"]["slots"] == ["bill", "franchise"]
    assert client.get("/api/traces/sessions/none").status_code == 404


def test_live_trace_is_published(client: Any, repo: dict[str, Any]) -> None:
    hub = client.app.state.ctx.hub
    sub = hub.subscribe(frozenset({"trace"}))
    append_live_trace(repo["trace_dir"], "live-pub")
    refresh(client, "traces")
    topic, data = sub.queue.get_nowait()
    assert topic == "trace" and data["trace_id"] == "live-pub" and data["status"] == "ok"


def test_mcp_turns_are_their_own_source_with_their_client(make_settings: Any, repo: dict[str, Any]) -> None:
    """A turn asked through mcp-server (session `mcp-…`, input.client) is audited like any turn, filed under `mcp`,
    names its client, and runs along its own entrance edge of the service map."""
    import random
    from datetime import UTC, datetime

    from devdash.demo import trace_record
    from devdash.sources.trace_model import classify_session
    from devdash.sources.traces import TraceFilter, compute_service_map

    assert classify_session("mcp-3f2a")[0] == "mcp" and classify_session("conv-1")[0] == "live"
    src = make_source(make_settings())
    asyncio.run(src.refresh())
    rec = trace_record("mcp-t1", "mcp-3f2a", datetime.now(UTC), rng=random.Random(2), text="Was ist die Franchise?")
    rec["input"]["client"] = "mcp:claude-code/2.1.0"
    with (repo["trace_dir"] / f"{rec['started_at'][:10]}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    asyncio.run(src.refresh())
    row = src.rows["mcp-t1"]
    assert (row.source, row.client) == ("mcp", "mcp:claude-code/2.1.0")
    assert row.summary()["client"] == "mcp:claude-code/2.1.0"
    assert [r.trace_id for r in src.select(TraceFilter(source="mcp"))] == ["mcp-t1"]
    edges = {(e["from"], e["to"]): e for e in compute_service_map(list(src.rows.values()))["edges"]}
    assert edges[("mcp", "orchestrator")]["calls"] == 1
    assert edges[("browser", "orchestrator")]["calls"] == len(src.rows) - 1
