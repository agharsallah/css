"""Visuals: answer-engine's plan offered with the turn, drawn on request (POST /v1/visual), with fake services."""

from __future__ import annotations

import asyncio
import contextlib
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from orchestrator.api import create_app
from orchestrator.clients import Services
from orchestrator.models import TurnRequest, VisualAsk
from orchestrator.pipeline import Pipeline
from orchestrator.sessions import SessionHistory
from orchestrator.settings import Settings
from orchestrator.trace import TraceStore

from fakes import DONUT_PLAN, FakeChain, FakeClock, answer_result, visual_result

CALC = "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 [1]. Zuerst die Franchise von CHF 300 [2]."


def planned(plan=DONUT_PLAN, **kw):
    """answer-engine with a visual plan on every generated answer (templates never carry one)."""
    def respond(body):
        out = answer_result(body, display=CALC, behaviour="CALCULATE", **kw)
        if not out["fallback"]:
            out["visual"] = plan
            out["citations"] = [{"n": 1, "title": "Prämien und Kostenbeteiligung", "url": "https://www.bag.admin.ch/a",
                                 "publisher": "BAG"},
                                {"n": 2, "title": "Intern", "url": "http://intranet/b"},
                                {"n": 3, "title": "Franchise", "url": "https://www.css.ch/c"}]
        return out
    return respond


@pytest.fixture
def chain() -> FakeChain:
    chain = FakeChain()
    chain.answer = planned()
    return chain


@pytest.fixture
def api(settings, chain):
    with TestClient(create_app(settings, chain.transports())) as client:
        yield client


def turn(api, **body):
    return api.post("/v1/turn", json={"text": "Franchise 300, Rechnung 1000", "session_id": "conv-1", **body}).json()


def test_the_turn_offers_the_plan_and_never_calls_extra_generation(api, chain):
    result = turn(api)
    assert result["visual"] == {"form": "donut", "rule": "calculation"}
    assert "visual" not in chain.order()  # the answer never waits for a picture
    trace = api.get(f"/v1/traces/{result['trace_id']}").json()
    assert trace["result"]["visual"] == {"form": "donut", "rule": "calculation"}
    assert next(s for s in trace["spans"] if s["name"] == "answer")["detail"]["visual_plan"] == "donut"


def test_no_plan_no_offer(api, chain):
    chain.answer = answer_result
    result = turn(api)
    assert result["visual"] is None
    assert "visual_withheld" not in api.get(f"/v1/traces/{result['trace_id']}").json()["result"]


def test_post_visual_draws_the_kept_plan_from_the_masked_answer(api, chain):
    result = turn(api, text="Ich bin Lea Brunner. Franchise 300, Rechnung 1000")
    reply = api.post("/v1/visual", json={"trace_id": result["trace_id"], "session_id": "conv-1"})
    assert reply.status_code == 200
    body = reply.json()
    assert body["ok"] is True and body["form"] == "donut" and body["visual"]["chart"]["type"] == "donut"
    sent = chain.bodies("visual", "/v1/visual")
    assert sent == [{"text": "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630. Zuerst die Franchise von "
                             "CHF 300.", "locale": "de-CH", "form": "donut", "question": DONUT_PLAN["question"],
                     "data": DONUT_PLAN["data"], "hint": DONUT_PLAN["hint"], "session_id": "conv-1",
                     "sources": [{"title": "Prämien und Kostenbeteiligung", "url": "https://www.bag.admin.ch/a"},
                                 {"title": "Franchise", "url": "https://www.css.ch/c"}]}]
    assert "Lea" not in str(sent)  # only answer-engine's masked answer, never the browser's text

    trace = api.get(f"/v1/traces/{result['trace_id']}").json()
    assert trace["phase"] == "turn+visual" and trace["ok"] is True
    span = next(s for s in trace["spans"] if s["name"] == "visual")
    assert span["model"] == "apertus-v1-5-8b" and span["detail"]["review"] == "PASS"
    assert span["detail"]["ok"] is True and span["detail"]["attempts"] == 1 and span["detail"]["form"] == "donut"
    assert trace["result"]["visual"] == {"ok": True, "form": "donut", "reason": None}
    assert trace["apertus_calls"] >= 2 and "Krankenkasse" not in str(span)  # counts and verdicts, never its texts


def test_a_second_call_gets_the_same_visual_without_a_second_generation(api, chain):
    result = turn(api)
    ask = {"trace_id": result["trace_id"], "session_id": "conv-1"}
    assert api.post("/v1/visual", json=ask).json() == api.post("/v1/visual", json=ask).json()
    assert len(chain.bodies("visual", "/v1/visual")) == 1


@pytest.mark.parametrize("ask", [{"trace_id": "unknown", "session_id": "conv-1"},
                                 {"session_id": "other"}])
def test_unknown_turn_or_other_session_is_404(api, ask):
    result = turn(api)
    reply = api.post("/v1/visual", json={"trace_id": result["trace_id"], **ask})
    assert reply.status_code == 404 and reply.json()["detail"] == "no visual was offered for this turn"


def test_bad_ids_are_422(api):
    assert api.post("/v1/visual", json={"trace_id": "a b", "session_id": "conv-1"}).status_code == 422


def test_a_client_that_cannot_draw_says_off(api, chain):
    result = turn(api, visual="off")
    assert result["visual"] is None
    assert api.get(f"/v1/traces/{result['trace_id']}").json()["result"]["visual_withheld"] == "client_off"
    assert api.post("/v1/visual", json={"trace_id": result["trace_id"], "session_id": "conv-1"}).status_code == 404


def test_a_template_never_gets_one(api, chain):
    chain.answer = lambda body: {**planned()(body), "visual": DONUT_PLAN, "fallback": True}
    result = turn(api)
    assert result["visual"] is None
    assert api.get(f"/v1/traces/{result['trace_id']}").json()["result"]["visual_withheld"] == "template"


def test_switched_off_in_the_settings(tmp_path, chain):
    settings = Settings(traces_dir=tmp_path / "traces", visuals=False)
    with TestClient(create_app(settings, chain.transports())) as api:
        result = turn(api)
        assert result["visual"] is None
        assert api.get(f"/v1/traces/{result['trace_id']}").json()["result"]["visual_withheld"] == "disabled"


def test_extra_generation_down_is_no_error_and_a_later_call_tries_again(api, chain):
    result = turn(api)
    ask = {"trace_id": result["trace_id"], "session_id": "conv-1"}
    chain.down.add("visual")
    reply = api.post("/v1/visual", json=ask)
    assert reply.status_code == 200 and reply.json() == {"ok": False, "visual": None, "form": None,
                                                         "reason": "service_unavailable", **ask}
    trace = api.get(f"/v1/traces/{result['trace_id']}").json()
    span = next(s for s in trace["spans"] if s["name"] == "visual")
    assert span["ok"] is False and span["error"] == "unreachable"
    assert trace["ok"] is True  # the turn itself was fine: the answer stood
    chain.down.discard("visual")
    assert api.post("/v1/visual", json=ask).json()["ok"] is True


def test_no_visual_from_extra_generation_is_kept_not_retried(api, chain):
    chain.visual = lambda body: {"ok": False, "visual": None, "reason": "rejected_by_review",
                                 "errors": ["$.takeaway: UNSUPPORTED: not in the answer"], "trace": {"attempts": [{}]}}
    result = turn(api)
    ask = {"trace_id": result["trace_id"], "session_id": "conv-1"}
    assert api.post("/v1/visual", json=ask).json()["reason"] == "rejected_by_review"
    assert api.post("/v1/visual", json=ask).json()["reason"] == "rejected_by_review"
    assert len(chain.bodies("visual", "/v1/visual")) == 1
    span = next(s for s in api.get(f"/v1/traces/{result['trace_id']}").json()["spans"] if s["name"] == "visual")
    assert span["ok"] is True and span["detail"]["errors"] == 1 and "UNSUPPORTED" not in str(span)


def test_an_open_breaker_withholds_the_offer(api, chain):
    chain.down.add("visual")
    for _ in range(3):  # three failures in a row open the breaker
        result = turn(api)
        api.post("/v1/visual", json={"trace_id": result["trace_id"], "session_id": "conv-1"})
    result = turn(api)
    assert result["visual"] is None
    assert api.get(f"/v1/traces/{result['trace_id']}").json()["result"]["visual_withheld"] == "circuit_open"
    assert api.get("/health").json()["services"]["visual"]["breaker"]["state"] == "open"


def test_config_feature_follows_extra_generation(api, chain):
    assert api.get("/v1/config").json()["features"]["visual"] is True
    chain.down.add("visual")
    assert api.get("/v1/config").json()["features"]["visual"] is False


# ---------- the service on its own ----------


@contextlib.asynccontextmanager
async def own_pipeline(settings, transports, clock=None):
    services = Services.open(settings, transports, clock or FakeClock())
    pipe = Pipeline(services, TraceStore(settings.traces_dir), SessionHistory(6), settings, clock=clock or FakeClock())
    try:
        yield pipe
    finally:
        await pipe.visuals.aclose()
        await pipe.store.flush()
        await services.aclose()


@pytest.mark.anyio
async def test_two_calls_at_once_share_one_generation(settings, chain):
    started, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def slow(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        started.set()
        await release.wait()
        return httpx.Response(200, json=visual_result(json.loads(request.content)))

    async with own_pipeline(settings, {**chain.transports(), "visual": httpx.MockTransport(slow)}) as pipe:
        result = await pipe.run_turn(TurnRequest(text="Rechnung 1000", session_id="s1"))
        ask = VisualAsk(trace_id=result.trace_id, session_id="s1")
        first = asyncio.create_task(pipe.visuals.make(ask))
        await started.wait()
        second = asyncio.create_task(pipe.visuals.make(ask))
        await asyncio.sleep(0)
        release.set()
        a, b = await asyncio.gather(first, second)
    assert a == b and a.ok and len(calls) == 1


@pytest.mark.anyio
async def test_a_caller_that_goes_away_does_not_cancel_the_generation(settings, chain):
    release = asyncio.Event()

    async def slow(request: httpx.Request) -> httpx.Response:
        await release.wait()
        return httpx.Response(200, json=visual_result(json.loads(request.content)))

    async with own_pipeline(settings, {**chain.transports(), "visual": httpx.MockTransport(slow)}) as pipe:
        result = await pipe.run_turn(TurnRequest(text="Rechnung 1000", session_id="s1"))
        ask = VisualAsk(trace_id=result.trace_id, session_id="s1")
        gone = asyncio.create_task(pipe.visuals.make(ask))
        await asyncio.sleep(0.01)
        gone.cancel()  # barge-in: the browser aborted its fetch
        release.set()
        assert (await pipe.visuals.make(ask)).ok  # the folded sheet still gets it, from the same generation


@pytest.mark.anyio
async def test_a_plan_expires_with_the_session(settings, chain):
    clock = FakeClock()
    async with own_pipeline(settings, chain.transports(), clock) as pipe:
        result = await pipe.run_turn(TurnRequest(text="Rechnung 1000", session_id="s1"))
        clock.advance(settings.session_ttl_seconds + 1)
        assert await pipe.visuals.make(VisualAsk(trace_id=result.trace_id, session_id="s1")) is None


@pytest.mark.anyio
async def test_only_the_newest_plans_are_kept(tmp_path, chain):
    settings = Settings(traces_dir=tmp_path / "t", visual_plans=2)
    async with own_pipeline(settings, chain.transports()) as pipe:
        ids = [(await pipe.run_turn(TurnRequest(text="Rechnung", session_id="s1"))).trace_id for _ in range(3)]
        assert await pipe.visuals.make(VisualAsk(trace_id=ids[0], session_id="s1")) is None
        assert (await pipe.visuals.make(VisualAsk(trace_id=ids[2], session_id="s1"))).ok
