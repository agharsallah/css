"""The HTTP contract, with fake services behind it."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from orchestrator.api import create_app

from fakes import SERVICES, FakeChain


@pytest.fixture
def api(settings, chain):
    with TestClient(create_app(settings, chain.transports())) as client:
        yield client


def test_turn_json(api, chain):
    response = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "de-CH"})
    assert response.status_code == 200
    body = response.json()
    for key in ("display_text", "speech_text", "citations", "behaviour", "label", "next_step", "follow_up_question",
                "uncertainty", "locale", "speech_locale_used", "fallback", "trace_id", "session_id", "guard",
                "pii_found", "timings_ms"):
        assert key in body
    assert body["guard"] == {"verdict": "PASS", "emergency_number": None}

    trace = api.get(f"/v1/traces/{body['trace_id']}").json()
    assert [s["name"] for s in trace["spans"] if s["parent"] is None] == ["privacy", "guardrails", "answer"]
    assert all(isinstance(s["ms"], int) for s in trace["spans"])


def test_turn_accepts_json_without_its_content_type(api):
    """The Done-when curl: `curl -s localhost:8060/v1/turn -d '{...}'` (curl sends a form Content-Type)."""
    response = api.post("/v1/turn", content='{"text":"Was ist die Franchise?","locale":"de-CH"}',
                        headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code == 200 and response.json()["locale"] == "de-CH"


def test_turn_validation(api):
    assert api.post("/v1/turn", json={"text": ""}).status_code == 422
    assert api.post("/v1/turn", json={"text": "x", "input_mode": "fax"}).status_code == 422
    assert api.post("/v1/turn", json={"text": "x", "session_id": "bad id with spaces"}).status_code == 422
    assert api.post("/v1/turn", content="not json").status_code == 422


def test_turn_error_has_codes_not_messages(api, chain):
    chain.down.add("answer")
    response = api.post("/v1/turn", json={"text": "Frage", "locale": "de-CH", "trace_id": "t-down"})
    assert response.status_code == 503
    assert response.json() == {"error": {"step": "answer", "kind": "unreachable", "trace_id": "t-down",
                                         "session_id": response.json()["error"]["session_id"]}}
    spans = api.get("/v1/traces/t-down").json()["spans"]
    assert spans[-1]["name"] == "answer" and spans[-1]["error"] == "unreachable"


def test_bad_response_is_502(api, chain):
    chain.guardrails = lambda body: {"unexpected": True}
    assert api.post("/v1/turn", json={"text": "Frage"}).status_code == 502


def _events(response) -> list[tuple[str, dict]]:
    events, name = [], None
    for line in response.iter_lines():
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            events.append((name, json.loads(line[6:])))
    return events


def test_turn_stream(api):
    with api.stream("POST", "/v1/turn", json={"text": "Frage", "locale": "fr"},
                    headers={"Accept": "text/event-stream"}) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        events = _events(response)
    assert [e for e, _ in events] == ["stage", "stage", "stage", "result"]
    assert [d["stage"] for e, d in events if e == "stage"] == ["privacy", "guard", "answer"]
    result = events[-1][1]
    assert result["locale"] == "fr-CH" and all(d["trace_id"] == result["trace_id"] for _, d in events)


def test_turn_stream_error(api, chain):
    chain.down.add("guardrails")
    with api.stream("POST", "/v1/turn", json={"text": "Frage"}, headers={"Accept": "text/event-stream"}) as r:
        events = _events(r)
    assert [e for e, _ in events] == ["stage", "stage", "error"]
    assert events[-1][1]["step"] == "guardrails" and events[-1][1]["kind"] == "unreachable"


def test_health_concurrent_per_service(api, chain):
    assert api.get("/health").json()["status"] == "ok"
    chain.down.add("guardrails")
    body = api.get("/health").json()
    assert body["status"] == "degraded"
    assert {k: v["status"] for k, v in body["services"].items()} == {
        "privacy": "ok", "guardrails": "down", "answer": "ok", "speech_in": "ok", "tts": "ok", "sign": "ok"}


def test_health_all_down(settings):
    chain = FakeChain()
    chain.down |= set(SERVICES)
    with TestClient(create_app(settings, chain.transports())) as client:
        assert client.get("/health").json()["status"] == "down"
        assert client.get("/v1/config").json()["features"] == {"text": False, "voice": False, "speech_out": False,
                                                               "sign": False}


def test_config(api, chain):
    body = api.get("/v1/config").json()
    codes = {loc["code"]: loc for loc in body["locales"]}
    assert codes["gsw-LU"]["id"] == "Innerschweiz-gsw-LU" and codes["sgg-CH"]["kind"] == "sign"
    assert body["default_locale"] == "de-CH" and body["features"]["text"] is True
    chain.health["answer"] = lambda: httpx.Response(503)
    assert api.get("/v1/config").json()["features"]["text"] is False


def test_trace_not_found(api):
    assert api.get("/v1/traces/unknown").status_code == 404


def test_delete_session(api, chain):
    api.post("/v1/turn", json={"text": "Frage", "session_id": "conv-1"})
    assert api.delete("/v1/sessions/conv-1").status_code == 204
    assert api.delete("/v1/sessions/conv-1").status_code == 404
    chain.down.add("answer")
    assert api.delete("/v1/sessions/conv-1").status_code == 503
