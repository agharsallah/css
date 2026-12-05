"""The failure matrix of E2E_PLAN.md step 6, one test per row, plus the turn deadline. Fake services only.

    | Fails                                  | User gets                                  | Trace                      |
    | Speech-in down / loading               | speech_in_unavailable, keyboard still works | span speech_in error |
    | privacy-filter down                    | service_unavailable, raw text goes nowhere  | no text logged |
    | guardrails down                        | HANDOVER template                           | guard.verdict = HANDOVER |
    | Apertus down                           | answer-engine's `error` template            | fail_reason set |
    | knowledge-api down                     | answer-engine's `error` template            | fail_reason set |
    | answer-engine down or over its timeout | service_unavailable                         | span answer error |
    | tts-api down                           | text answer, no audio                       | span tts error, turn ok |
    | client disconnects mid-turn            | nothing; downstream calls cancelled         | span cancelled |
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager

import httpx
import pytest
from css_config import responses
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orchestrator.api import create_app
from orchestrator.clients import Services
from orchestrator.models import TurnRequest
from orchestrator.pipeline import Pipeline
from orchestrator.sessions import SessionHistory
from orchestrator.trace import TraceStore

from fakes import FakeClock, Hang, answer_error

RAW = "Ich bin Lea Brunner, AHV 756.1234.5678.97. Was kostet die Franchise?"
WEBM = b"\x1aE\xdf\xa3" + bytes(200)


@pytest.fixture
def api(settings, chain):
    with TestClient(create_app(settings, chain.transports())) as client:
        yield client


def failures(body: dict) -> list[tuple[str, str]]:
    return [(f["step"], f["kind"]) for f in body["failures"]]


def span(trace: dict, name: str) -> dict:
    return next(s for s in trace["spans"] if s["name"] == name)


# ---------- row 1: Speech-in down / loading ----------------------------------------------------------------------
@pytest.mark.parametrize("break_it", [
    lambda c: c.down.add("speech_in"),  # down
    lambda c: setattr(c, "speech_in", lambda r: httpx.Response(503, json={"error": "model is still loading"})),
], ids=["down", "loading"])
def test_speech_in_down_or_loading_keeps_the_keyboard(api, chain, break_it):
    break_it(chain)
    r = api.post("/v1/transcribe", files={"audio": ("rec.webm", WEBM, "audio/webm")},
                 data={"trace_id": "t-stt", "session_id": "conv-stt"})

    assert r.status_code == 503 and r.json()["error"]["code"] == "speech_in_unavailable"
    trace = api.get("/v1/traces/t-stt").json()
    assert span(trace, "speech_in")["ok"] is False and span(trace, "speech_in")["error"] in ("unreachable", "http_5xx")
    typed = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "session_id": "conv-stt"})
    assert typed.status_code == 200 and typed.json()["failures"] == [] and not typed.json()["fallback"]


# ---------- row 2: privacy-filter down ----------------------------------------------------------------------------
def test_privacy_down_sends_the_raw_text_nowhere_and_logs_none(api, chain, settings, caplog):
    chain.down.add("privacy")
    with caplog.at_level(logging.DEBUG):
        body = api.post("/v1/turn", json={"text": RAW, "locale": "de-CH", "trace_id": "t-priv"}).json()

    assert body["display_text"] == responses.get("service_unavailable", "de").display
    assert failures(body) == [("privacy", "unreachable")]
    sent = [b for s, _, _, b in chain.calls if s != "privacy" and b]
    assert sent == []  # guardrails and answer-engine never asked
    trace = api.get("/v1/traces/t-priv").json()
    written = "".join(f.read_text() for f in settings.traces_dir.glob("*.jsonl"))
    for where in (json.dumps(trace), written, caplog.text):
        assert "Brunner" not in where and "756.1234" not in where and "Franchise?" not in where
    assert trace["result"]["template"] == "service_unavailable"


# ---------- row 3: guardrails down ------------------------------------------------------------------------------------
def test_guardrails_down_gives_the_handover_template(api, chain):
    chain.down.add("guardrails")
    body = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "fr-CH", "trace_id": "t-g"}).json()

    expected = responses.get(responses.key_for("HANDOVER"), "fr")
    assert body["guard"]["verdict"] == "HANDOVER" and body["display_text"] == expected.display
    assert failures(body) == [("guardrails", "unreachable")]
    trace = api.get("/v1/traces/t-g").json()
    assert trace["result"]["verdict"] == "HANDOVER" and span(trace, "guardrails")["error"] == "unreachable"
    assert chain.bodies("answer")[0]["guard"]["verdict"] == "HANDOVER"  # answer-engine still templates it


# ---------- rows 4 and 5: Apertus down, knowledge-api down (answer-engine fails closed itself) -------------------
@pytest.mark.parametrize("reason", ["UnavailableError", "KnowledgeError"], ids=["apertus", "knowledge"])
def test_apertus_or_knowledge_down_gives_answer_engine_s_error_template(api, chain, reason):
    chain.answer = lambda body: answer_error(body, reason)
    body = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "it-CH", "trace_id": "t-ae"}).json()

    assert body["display_text"] == responses.get("error", "it").display and body["fallback"]
    assert body["label"] == "HANDOVER" and body["failures"] == []  # the chain worked; the Brain said it cannot
    trace = api.get("/v1/traces/t-ae").json()
    assert span(trace, "answer")["detail"]["fail_reason"] == reason
    assert trace["result"]["template"] == "error"


# ---------- row 6: answer-engine down or over its timeout -------------------------------------------------------------
@pytest.mark.parametrize(("break_it", "kind"), [
    (lambda c: c.down.add("answer"), "unreachable"),
    (lambda c: setattr(c, "answer", _raise(httpx.ReadTimeout)), "timeout"),  # httpx's read timeout fired
    (lambda c: setattr(c, "answer", lambda b: httpx.Response(500, json={"detail": "boom"})), "http_5xx"),
], ids=["down", "timeout", "5xx"])
def test_answer_engine_down_or_slow_gives_service_unavailable(api, chain, break_it, kind):
    break_it(chain)
    r = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "en", "trace_id": "t-a"})

    assert r.status_code == 200
    body = r.json()
    assert body["display_text"] == responses.get("service_unavailable", "en").display
    assert failures(body) == [("answer", kind)]
    trace = api.get("/v1/traces/t-a").json()
    assert span(trace, "answer")["ok"] is False and span(trace, "answer")["error"] == kind and trace["ok"] is False


def _raise(exc_type):
    def responder(_body):
        raise exc_type("fake", request=httpx.Request("POST", "http://answer.test/v1/answer"))
    return responder


# ---------- row 7: tts-api down ---------------------------------------------------------------------------------------
def test_tts_down_keeps_the_text_answer(api, chain):
    turn = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "de-CH"}).json()
    chain.down.add("tts")
    r = api.post("/v1/speech", json={"text": turn["speech_text"] or "x", "locale": "de-CH",
                                     "trace_id": turn["trace_id"], "session_id": turn["session_id"]})

    assert r.status_code == 503 and r.json()["error"]["code"] == "tts_unavailable"
    trace = api.get(f"/v1/traces/{turn['trace_id']}").json()
    assert trace["ok"] is True and span(trace, "tts")["error"] == "unreachable"
    assert turn["display_text"] and turn["failures"] == []


# ---------- row 8: the client disconnects mid-turn --------------------------------------------------------------------
@asynccontextmanager
async def running(app: FastAPI):
    async with app.router.lifespan_context(app):
        yield app


async def post_then_leave(app: FastAPI, body: dict, leave: asyncio.Event, *, sse: bool, spec: str) -> list[dict]:
    """POST /v1/turn at the ASGI level; the client goes away (http.disconnect) once `leave` is set."""
    raw = json.dumps(body).encode()
    sent_body = False

    async def receive() -> dict:
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": raw, "more_body": False}
        await leave.wait()
        return {"type": "http.disconnect"}

    messages: list[dict] = []

    async def send(message: dict) -> None:
        messages.append(message)

    headers = [(b"content-type", b"application/json")]
    if sse:
        headers.append((b"accept", b"text/event-stream"))
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": spec}, "http_version": "1.1",
             "method": "POST", "scheme": "http", "path": "/v1/turn", "raw_path": b"/v1/turn", "query_string": b"",
             "root_path": "", "headers": headers, "client": ("127.0.0.1", 5000), "server": ("127.0.0.1", 8060)}
    await asyncio.wait_for(app(scope, receive, send), timeout=5)  # a guard, not a wait: it returns at once
    return messages


async def until_written(store: TraceStore, trace_id: str):
    """The cancelled turn writes its trace as it unwinds; give the loop a few turns (no timed sleep)."""
    for _ in range(50):
        if record := await store.get(trace_id):
            return record
        await asyncio.sleep(0)
    raise AssertionError("trace not written")


@pytest.mark.anyio
@pytest.mark.parametrize(("sse", "spec"), [(False, "2.3"), (True, "2.3"), (True, "2.4")],
                         ids=["json", "sse", "sse-asgi-2.4"])
async def test_client_disconnect_cancels_the_downstream_call(settings, chain, sse, spec):
    hang = Hang()
    app = create_app(settings, chain.transports() | {"answer": hang.transport()})
    async with running(app):
        await post_then_leave(app, {"text": "Was ist die Franchise?", "trace_id": "t-gone", "session_id": "s-gone"},
                              hang.started, sse=sse, spec=spec)
        store = app.state.pipeline.store
        record = await until_written(store, "t-gone")

    assert hang.cancelled  # answer-engine's call was cancelled, not left running
    names = [s.name for s in record.spans if s.parent is None]
    assert names == ["privacy", "guardrails", "answer", "cancelled"]
    assert next(s for s in record.spans if s.name == "answer").error == "cancelled"
    marker = record.spans[-1]
    assert marker.error == "cancelled" and marker.detail == {"step": "answer"} and record.ok is False
    assert record.result["error"]["kind"] == "cancelled"


# ---------- the turn deadline -----------------------------------------------------------------------------------------
@asynccontextmanager
async def pipeline_with(settings, transports, clock=None):
    services = Services.open(settings, transports, **({"clock": clock} if clock else {}))
    store = TraceStore(settings.traces_dir)
    pipe = Pipeline(services, store, SessionHistory(6), settings, **({"clock": clock} if clock else {}))
    try:
        yield pipe
    finally:
        await store.flush()
        await services.aclose()


@pytest.mark.anyio
async def test_deadline_cancels_the_call_in_flight_and_ends_in_service_unavailable(settings, chain):
    hang = Hang()
    settings = settings.model_copy(update={"turn_deadline": 0.05})
    async with pipeline_with(settings, chain.transports() | {"answer": hang.transport()}) as pipe:
        result = await pipe.run_turn(TurnRequest(text="Was ist die Franchise?", locale="de-CH", trace_id="t-dl"))
        record = await pipe.store.get("t-dl")

    assert hang.cancelled
    assert [(f.step, f.kind) for f in result.failures] == [("answer", "deadline")]
    assert result.display_text == responses.get("service_unavailable", "de").display
    answer = next(s for s in record.spans if s.name == "answer")
    assert answer.error == "deadline" and record.result["template"] == "service_unavailable"


@pytest.mark.anyio
async def test_deadline_passed_mid_turn_skips_the_rest_and_fails_closed(settings, chain):
    """privacy-filter used up the turn's time (a fake clock moves 61 s): guardrails and answer-engine are not called
    at all, and the turn ends in the fail-closed HANDOVER message."""
    clock = FakeClock()
    chain.privacy = _slow(chain.privacy, clock, 61)
    async with pipeline_with(settings, chain.transports(), clock) as pipe:
        result = await pipe.run_turn(TurnRequest(text="Was ist die Franchise?", locale="de-CH", trace_id="t-dl2"))

    assert chain.bodies("guardrails") == [] and chain.bodies("answer") == []
    assert [(f.step, f.kind) for f in result.failures] == [("guardrails", "deadline"), ("answer", "deadline")]
    assert result.guard.verdict == "HANDOVER"
    assert result.display_text == responses.get(responses.key_for("HANDOVER"), "de").display
    assert pipe.services.guardrails.breaker.failures == 0  # never sent: not the service's fault


def _slow(responder, clock: FakeClock, seconds: float):
    def slow(body):
        clock.advance(seconds)
        return responder(body)
    return slow

