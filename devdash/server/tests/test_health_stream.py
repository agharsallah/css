"""Health over fake endpoints (MockTransport), breaker states, the SSE stream, config, plan, git."""

from __future__ import annotations

import asyncio
from typing import Any

from devdash.hub import Hub, sse, stream

from conftest import refresh


def test_health_statuses_and_breakers(client: Any, fake_services: Any) -> None:
    h = client.get("/api/health").json()
    assert h["status"] == "ok"
    assert h["services"]["tts"]["status"] == "ok"
    assert "GET tts.test/healthz" in fake_services.calls
    assert h["services"]["knowledge"]["detail"]["qdrant"] is False
    assert h["services"]["answer"]["up_since"] is not None
    hub = client.app.state.ctx.hub
    sub = hub.subscribe(frozenset({"health"}))
    fake_services.down.add("privacy")
    fake_services.slow.add("knowledge")
    fake_services.breaker = "open"
    refresh(client, "health")
    h = client.get("/api/health").json()
    assert h["status"] == "degraded"
    assert h["services"]["privacy"]["status"] == "down" and h["services"]["privacy"]["error"] == "ConnectError"
    assert h["services"]["knowledge"]["error"] == "timeout"
    assert h["services"]["privacy"]["up_since"] is None
    assert h["services"]["answer"]["breaker"]["state"] == "open"
    assert h["services"]["answer"]["breaker_opens"] == 1
    assert len(h["services"]["privacy"]["history"]) == 2
    topic, data = sub.queue.get_nowait()
    assert topic == "health" and data["services"]["privacy"]["status"] == "down"


def test_only_get_requests_go_out(client: Any, fake_services: Any) -> None:
    client.get("/api/config")
    assert fake_services.calls and all(c.startswith("GET ") for c in fake_services.calls)


def test_sse_stream_yields_hello_then_events() -> None:
    async def run() -> list[str]:
        hub = Hub()
        out: list[str] = []

        async def never() -> bool:
            return False

        gen = stream(hub, frozenset({"trace"}), never, {"now_ms": 1})
        out.append(await gen.__anext__())  # retry
        out.append(await gen.__anext__())  # hello
        hub.publish("log", {"skip": True})  # another topic: not sent
        hub.publish("trace", {"trace_id": "t1", "text": "a\nb"})
        out.append(await gen.__anext__())
        assert hub.subscribers == 1
        await gen.aclose()
        assert hub.subscribers == 0
        return out

    retry, hello, event = asyncio.run(run())
    assert retry.startswith("retry:")
    assert hello == sse("hello", {"now_ms": 1})
    assert event.startswith("event: trace\ndata: ") and '"t1"' in event and event.count("\n") == 3


def test_sse_heartbeat_and_disconnect() -> None:
    async def run() -> list[str]:
        hub = Hub()
        gone = False

        async def disconnected() -> bool:
            return gone

        gen = stream(hub, frozenset(), disconnected, heartbeat_s=0.01)
        chunks = [await gen.__anext__(), await gen.__anext__(), await gen.__anext__()]
        gone = True
        chunks += [c async for c in gen]
        return chunks

    chunks = asyncio.run(run())
    assert chunks[2] == ": heartbeat\n\n" and len(chunks) == 3


def test_sse_slow_client_drops_oldest() -> None:
    hub = Hub()
    sub = hub.subscribe()
    for i in range(510):
        hub.publish("trace", {"i": i})
    assert sub.dropped == 10 and sub.queue.get_nowait()[1] == {"i": 10}


def test_config(client: Any) -> None:
    c = client.get("/api/config").json()
    codes = {loc["code"] for loc in c["locales"]}
    assert {"gsw-BS", "fr-CH", "de-CH"} <= codes
    assert "EMERGENCY" in {e["key"] for e in c["responses"]["entries"]}
    assert c["prompts"]["answer_engine"]["version"] == "demo.1"
    assert c["prompts"]["answer_engine"]["live_version"] == "2026-12-05.3"
    assert c["prompts"]["answer_engine"]["steps"]["understand"][0]["hash"]
    assert c["features"]["answer_models"] == {"compose": "70b"}
    assert c["orchestrator"]["default_locale"] == "de-CH"
    assert {s["name"] for s in c["sources"]} >= {"traces", "logs", "health", "evals", "plan"}


def test_plan(client: Any) -> None:
    p = client.get("/api/plan").json()
    assert [s["state"] for s in p["status"]] == ["done", "open", "blocked"]
    assert p["limits"]["max_dev_holdout_gap"] == 0.1
    assert p["run_log"][1]["Result"] == "needs a person"
    assert p["decisions"][0]["Topic"] == "Tracing"
    step1 = p["steps"][0]
    assert step1["goal"].startswith("a typed question") and step1["notes"] == [
        "Attempt 1 (pass): new `orchestrator/`, traces in JSONL, eval skeleton."]
    assert p["steps"][1]["notes"] == [] and p["steps"][2]["state"] == "blocked"


def test_git_and_meta(client: Any) -> None:
    assert client.get("/api/git").status_code == 200  # a temp dir is no repo: available false
    assert client.get("/api/git").json()["available"] is False
    meta = client.get("/api/meta").json()
    assert "traces" in meta["sources"]


def test_built_page_is_served_but_unknown_api_paths_are_404(make_settings: Any, fake_services: Any, tmp_path: Any,
                                                            monkeypatch: Any) -> None:
    import httpx
    from fastapi.testclient import TestClient

    import devdash.app as app_mod

    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>devdash</title>")
    monkeypatch.setattr(app_mod, "WEB_DIST", tmp_path)
    app = app_mod.create_app(make_settings(), transport=httpx.MockTransport(fake_services.handler))
    with TestClient(app) as c:
        assert "devdash" in c.get("/traces").text
        assert c.get("/api/nope").status_code == 404
        assert c.get("/api/evals/runs/eval:..%2F..%2Fetc").status_code == 404
