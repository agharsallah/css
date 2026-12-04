import httpx
import pytest
from conftest import FakeGateway, answer, sse

from apertus_client import GatewayError, UnavailableError


def test_retries_when_busy_then_succeeds(no_sleep):
    gw = FakeGateway(httpx.Response(503), httpx.ReadTimeout("slow"), answer("ok"))
    assert gw.client().ask("x") == "ok"
    assert len(gw.requests) == 3
    assert len(no_sleep) == 2 and 1 <= no_sleep[0] < 1.5 and 2 <= no_sleep[1] < 2.5  # backoff with jitter


def test_honours_retry_after(no_sleep):
    gw = FakeGateway(httpx.Response(429, headers={"Retry-After": "7"}), answer("ok"))
    gw.client().ask("x")
    assert no_sleep == [7.0]


def test_gives_up_after_the_retries():
    gw = FakeGateway(httpx.Response(429), httpx.Response(429), httpx.Response(429))
    with pytest.raises(UnavailableError, match="after 3 attempts"):
        gw.client().ask("x")


def test_client_errors_fail_at_once_with_the_gateways_reason():
    gw = FakeGateway(httpx.Response(401, json={"error": {"message": "invalid api key"}}))
    with pytest.raises(GatewayError, match="invalid api key") as error:
        gw.client().ask("x")
    assert error.value.status == 401
    assert len(gw.requests) == 1


def test_stream_retries_before_the_first_piece():
    gw = FakeGateway(httpx.Response(503), sse("ok"))
    assert list(gw.client().stream([{"role": "user", "content": "x"}])) == ["ok"]
    assert len(gw.requests) == 2


def test_stream_client_error():
    gw = FakeGateway(httpx.Response(400, json={"error": "bad request"}))
    with pytest.raises(GatewayError, match="bad request"):
        list(gw.client().stream([{"role": "user", "content": "x"}]))


def test_messages_are_never_logged(caplog):
    caplog.set_level("DEBUG", logger="apertus_client")
    gw = FakeGateway(httpx.Response(503), answer("Antwort mit Geheimnis"))
    gw.client().ask("Mein Name ist Lea Brunner")
    assert "Lea" not in caplog.text and "Geheimnis" not in caplog.text
    assert "apertus-v1-5-8b" in caplog.text  # but the model and status are
