"""Circuit breakers and the turn deadline (resilience.py, applied in clients/base.py). A fake clock, no sleeping."""

from __future__ import annotations

import httpx
import pytest
from css_config import responses
from fastapi.testclient import TestClient

from orchestrator.api import create_app
from orchestrator.clients import Services
from orchestrator.clients.base import StepError, build_http
from orchestrator.clients.privacy import PrivacyClient
from orchestrator.resilience import CircuitBreaker, Deadline, turn_deadline
from orchestrator.settings import ServiceSettings, Settings

from fakes import FakeClock

OK_BODY = {"clean_text": "x", "pii_found": False, "categories": [], "entities": [], "llm_checked": True}


class Script:
    """Answers each request with the next item: an httpx.Response, or an exception class to raise."""

    def __init__(self, *items):
        self.items, self.calls = list(items), 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        item = self.items[min(self.calls, len(self.items) - 1)]
        self.calls += 1
        if isinstance(item, type) and issubclass(item, Exception):
            raise item("fake", request=request)
        return item


def privacy(handler, breaker: CircuitBreaker | None = None, retries: int = 0) -> PrivacyClient:
    conf = ServiceSettings(url="http://privacy.test", timeout=1)
    return PrivacyClient(build_http(conf, httpx.MockTransport(handler)), retries=retries, breaker=breaker)


async def kind_of(client: PrivacyClient) -> str | None:
    try:
        await client.anonymize("x", "de", "t")
    except StepError as exc:
        return exc.kind
    return None


# ---------- the breaker itself ----------------------------------------------------------------------------------------
def test_breaker_opens_after_n_failures_in_a_row_then_half_opens_after_the_wait():
    clock = FakeClock()
    breaker = CircuitBreaker(failures=3, open_seconds=20, clock=clock)
    for _ in range(2):
        assert breaker.allow()
        breaker.failure()
    assert breaker.allow()
    breaker.success()  # a success in between: the count starts again
    for _ in range(3):
        assert breaker.allow()
        breaker.failure()
    assert breaker.state == "open" and not breaker.allow()
    assert breaker.snapshot().model_dump() == {"state": "open", "failures": 3, "retry_in_s": 20.0}
    clock.advance(19.9)
    assert not breaker.allow()
    clock.advance(0.1)
    assert breaker.state == "half_open"
    assert breaker.allow() and not breaker.allow()  # one trial call only
    breaker.success()
    assert breaker.state == "closed" and breaker.allow()


def test_a_failed_trial_opens_it_again_and_a_released_one_frees_the_slot():
    clock = FakeClock()
    breaker = CircuitBreaker(failures=1, open_seconds=20, clock=clock)
    breaker.failure()
    clock.advance(20)
    assert breaker.allow()
    breaker.release()  # the trial was cancelled: nothing learnt, the next call may try
    assert breaker.allow()
    breaker.failure()
    assert breaker.state == "open" and breaker.snapshot().retry_in_s == 20.0


def test_failures_zero_is_no_breaker():
    breaker = CircuitBreaker(failures=0)
    for _ in range(10):
        breaker.failure()
    assert breaker.allow() and breaker.state == "closed"


# ---------- in the client: what counts --------------------------------------------------------------------------------
@pytest.mark.anyio
@pytest.mark.parametrize(("item", "kind"), [(httpx.ConnectError, "unreachable"), (httpx.ReadTimeout, "timeout"),
                                            (httpx.Response(503), "http_5xx")])
async def test_down_slow_or_5xx_open_it_and_then_no_call_goes_out(item, kind):
    clock = FakeClock()
    script = Script(item)
    client = privacy(script, CircuitBreaker(3, 20, clock))
    assert [await kind_of(client) for _ in range(3)] == [kind] * 3
    sent = script.calls

    assert await kind_of(client) == "circuit_open"
    assert script.calls == sent  # failed fast: no network


@pytest.mark.anyio
async def test_a_4xx_is_an_answer_and_never_opens_it():
    script = Script(httpx.Response(422, json={"detail": "bad"}))
    client = privacy(script, CircuitBreaker(3, 20, FakeClock()))
    assert [await kind_of(client) for _ in range(5)] == ["http_4xx"] * 5
    assert client.breaker.state == "closed" and script.calls == 5


@pytest.mark.anyio
async def test_a_retried_connection_error_is_one_failure():
    script = Script(httpx.ConnectError)
    client = privacy(script, CircuitBreaker(3, 20, FakeClock()), retries=1)
    assert await kind_of(client) == "unreachable"
    assert script.calls == 2 and client.breaker.failures == 1


@pytest.mark.anyio
async def test_recovers_without_a_restart_when_the_service_is_back():
    clock = FakeClock()
    script = Script(httpx.ConnectError, httpx.ConnectError, httpx.ConnectError, httpx.Response(200, json=OK_BODY))
    client = privacy(script, CircuitBreaker(3, 20, clock))
    for _ in range(3):
        await kind_of(client)
    assert await kind_of(client) == "circuit_open"
    clock.advance(20)
    assert await kind_of(client) is None and client.breaker.state == "closed"


# ---------- the deadline in the client --------------------------------------------------------------------------------
@pytest.mark.anyio
async def test_a_call_after_the_deadline_is_not_sent():
    clock = FakeClock()
    script = Script(httpx.Response(200, json=OK_BODY))
    client = privacy(script, CircuitBreaker(3, 20, clock))
    deadline = Deadline(60, clock)
    with turn_deadline(deadline):
        assert await kind_of(client) is None
        clock.advance(60)
        assert await kind_of(client) == "deadline"
    assert script.calls == 1 and client.breaker.failures == 0
    assert await kind_of(client) is None  # outside the turn: no deadline


# ---------- per app, through the API ----------------------------------------------------------------------------------
def turn(api: TestClient, **extra) -> dict:
    return api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "de-CH", **extra}).json()


def answer_calls(chain) -> int:
    return len(chain.bodies("answer", "/v1/answer"))


def test_a_dead_answer_engine_costs_milliseconds_after_three_turns_and_recovers(settings, chain):
    clock = FakeClock()
    with TestClient(create_app(settings, chain.transports(), clock=clock)) as api:
        chain.down.add("answer")
        assert [turn(api)["failures"] for _ in range(3)] == [[{"step": "answer", "kind": "unreachable"}]] * 3
        health = api.get("/health").json()["services"]
        assert health["answer"]["breaker"] == {"state": "open", "failures": 3, "retry_in_s": 20.0}
        assert health["privacy"]["breaker"]["state"] == "closed"  # one breaker per service

        sent = answer_calls(chain)
        fast = turn(api, trace_id="t-open")
        assert fast["failures"] == [{"step": "answer", "kind": "circuit_open"}]
        assert fast["display_text"] == responses.get("service_unavailable", "de").display
        assert answer_calls(chain) == sent  # not called at all
        trace = api.get("/v1/traces/t-open").json()
        assert next(s for s in trace["spans"] if s["name"] == "answer")["error"] == "circuit_open"

        chain.down.discard("answer")  # back, but the breaker waits its 20 s
        assert turn(api)["failures"] == [{"step": "answer", "kind": "circuit_open"}]
        clock.advance(20)
        assert api.get("/health").json()["services"]["answer"]["breaker"]["state"] == "half_open"
        back = turn(api)
        assert back["failures"] == [] and not back["fallback"]
        assert api.get("/health").json()["services"]["answer"]["breaker"] == {"state": "closed", "failures": 0,
                                                                                "retry_in_s": None}


def test_breaker_state_lives_on_each_app_not_in_the_process(settings, chain):
    clock = FakeClock()
    with TestClient(create_app(settings, chain.transports(), clock=clock)) as one, \
            TestClient(create_app(settings, chain.transports(), clock=clock)) as two:
        chain.down.add("answer")
        for _ in range(3):
            turn(one)
        chain.down.discard("answer")
        assert turn(one)["failures"] == [{"step": "answer", "kind": "circuit_open"}]
        assert turn(two)["failures"] == []


@pytest.mark.anyio
async def test_breaker_and_deadline_settings_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("ORCHESTRATOR_BREAKER__FAILURES", "5")
    monkeypatch.setenv("ORCHESTRATOR_TURN_DEADLINE", "45")
    settings = Settings(_env_file=None, traces_dir=tmp_path)
    assert (settings.breaker.failures, settings.breaker.open_seconds, settings.turn_deadline) == (5, 20.0, 45.0)
    services = Services.open(settings, clock=FakeClock())
    assert {(c.breaker.threshold, c.breaker.open_seconds) for c in services.all().values()} == {(5, 20.0)}
    await services.aclose()


def test_defaults():
    settings = Settings(_env_file=None)
    assert (settings.breaker.failures, settings.breaker.open_seconds, settings.turn_deadline) == (3, 20.0, 60.0)
