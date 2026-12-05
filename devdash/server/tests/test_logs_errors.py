"""Logs: parsing, tracebacks, incremental tail, rotation, grouping; the errors view over traces and logs."""

from __future__ import annotations

from typing import Any

from devdash.sources.logs import normalize, parse_line
from devdash.util import iso_to_ms

from conftest import refresh


def test_parse_formats() -> None:
    assert parse_line("INFO:     Started server process [1]")[1:] == ("INFO", "Started server process [1]")
    ts, level, msg = parse_line("2026-12-05 10:00:00,123 ERROR answer_engine: boom")
    assert level == "ERROR" and msg.endswith("boom") and ts is not None
    ts, level, msg = parse_line('{"level": "warn", "msg": "slow", "ts": "2026-12-05T10:00:00Z"}')
    assert (level, msg) == ("WARNING", "slow") and ts == iso_to_ms("2026-12-05T10:00:00Z")
    assert parse_line("plain text line")[1] == "INFO"
    assert normalize("timeout after 120 s for trace 'abc' id 4f1c2d3e4f5a6b7c8d9e") == \
        "timeout after <n> s for trace <str> id <id>"


def test_tail_filters_and_traceback(client: Any) -> None:
    body = client.get("/api/logs").json()
    assert set(body["services"]) == {"orchestrator", "answer"}
    errors = client.get("/api/logs", params={"level": "ERROR"}).json()["rows"]
    assert errors and all(r["level"] in ("ERROR", "CRITICAL") for r in errors)
    tb = next(r for r in errors if r["exception"])
    assert tb["exception"] == "answer_engine.errors.KnowledgeError" and len(tb["traceback"]) == 4
    only = client.get("/api/logs", params={"service": "answer"}).json()["rows"]
    assert {r["service"] for r in only} == {"answer"}
    q = client.get("/api/logs", params={"q": "guardrails slow"}).json()["rows"]
    assert len(q) == 1 and q[0]["level"] == "WARNING"


def test_incremental_tail_rotation_and_live_event(client: Any, repo: dict[str, Any]) -> None:
    src = client.app.state.ctx.sources["logs"]
    hub = client.app.state.ctx.hub
    sub = hub.subscribe(frozenset({"log"}))
    n = len(src.lines)
    log = repo["root"] / "logs" / "orchestrator.log"
    with log.open("a") as fh:
        fh.write("ERROR:    exploded\npartial")
    refresh(client, "logs")
    assert len(src.lines) == n + 1  # the partial line waits for its newline
    topic, data = sub.queue.get_nowait()
    assert topic == "log" and data["message"] == "exploded" and data["signature"]
    with log.open("a") as fh:
        fh.write(" line done\n")
    refresh(client, "logs")
    assert src.lines[-1].message == "partial line done"
    log.write_text("INFO:     rotated\n")  # a new, shorter file
    refresh(client, "logs")
    assert src.lines[-1].message == "rotated"


def test_log_error_groups(client: Any) -> None:
    groups = client.get("/api/logs/errors").json()["groups"]
    timeout = next(g for g in groups if "answer timeout" in g["title"])
    assert timeout["count"] == 2 and timeout["service"] == "orchestrator"
    assert any(g["kind"] == "answer_engine.errors.KnowledgeError" for g in groups)


def test_errors_view_groups_traces_and_logs(client: Any) -> None:
    body = client.get("/api/errors", params={"since": "24h"}).json()
    groups = {(g["origin"], g["service"], g["kind"]): g for g in body["groups"]}
    timeout = groups[("trace", "answer", "timeout")]
    assert timeout["count"] > 1 and timeout["examples"][0]["trace_id"]
    assert sum(timeout["histogram"]) == timeout["count"]
    assert ("trace", "guardrails", "circuit_open") in groups
    assert ("trace", "answer.retrieve", "KnowledgeError") in groups
    assert ("trace", "answer", "KnowledgeError") in groups  # answer-engine's fail_reason
    assert any(k[0] == "log" for k in groups)
    only_logs = client.get("/api/errors", params={"origin": "log"}).json()["groups"]
    assert only_logs and all(g["origin"] == "log" for g in only_logs)
