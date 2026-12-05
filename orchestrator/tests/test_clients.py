"""The shared client rules: one retry on connection errors only, typed StepErrors, validated bodies."""

from __future__ import annotations

import httpx
import pytest

from orchestrator.clients.base import ServiceClient, StepError, build_http
from orchestrator.clients.privacy import FilterResult, PrivacyClient
from orchestrator.settings import ServiceSettings

pytestmark = pytest.mark.anyio

OK_BODY = {"clean_text": "x", "pii_found": False, "categories": [], "entities": [], "llm_checked": True}


def client(handler, retries: int = 1, cls=PrivacyClient) -> ServiceClient:
    conf = ServiceSettings(url="http://privacy.test", timeout=1)
    return cls(build_http(conf, httpx.MockTransport(handler)), retries=retries)


class Script:
    """Answers request n with item n of `items`: an exception (raised) or an httpx.Response."""

    def __init__(self, *items):
        self.items, self.calls = list(items), 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        item = self.items[min(self.calls, len(self.items) - 1)]
        self.calls += 1
        if isinstance(item, type) and issubclass(item, Exception):
            raise item("fake", request=request)
        return item


async def test_typed_result():
    result = await client(Script(httpx.Response(200, json=OK_BODY))).anonymize("x", "de", "t1")
    assert isinstance(result, FilterResult) and result.llm_checked


async def test_one_retry_on_connection_error():
    script = Script(httpx.ConnectError, httpx.Response(200, json=OK_BODY))
    result = await client(script).anonymize("x", "de")
    assert result.clean_text == "x" and script.calls == 2


async def test_unreachable_after_the_retry():
    script = Script(httpx.ConnectError)
    with pytest.raises(StepError) as err:
        await client(script).anonymize("x", "de")
    assert (err.value.step, err.value.kind) == ("privacy", "unreachable") and script.calls == 2


@pytest.mark.parametrize(("status", "kind"), [(400, "http_4xx"), (422, "http_4xx"), (500, "http_5xx"),
                                              (503, "http_5xx")])
async def test_no_retry_on_http_errors(status, kind):
    script = Script(httpx.Response(status, json={"detail": "x"}))
    with pytest.raises(StepError) as err:
        await client(script).anonymize("x", "de")
    assert err.value.kind == kind and err.value.status == status and script.calls == 1


async def test_read_timeout_is_not_retried():
    script = Script(httpx.ReadTimeout)
    with pytest.raises(StepError) as err:
        await client(script).anonymize("x", "de")
    assert err.value.kind == "timeout" and script.calls == 1


async def test_body_that_does_not_fit_the_contract():
    with pytest.raises(StepError) as err:
        await client(Script(httpx.Response(200, json={"verdict": "PASS"}))).anonymize("x", "de")
    assert err.value.kind == "bad_response"


async def test_error_message_has_no_user_text():
    with pytest.raises(StepError) as err:
        await client(Script(httpx.Response(500))).anonymize("Lea Brunner 756.1234.5678.97", "de")
    assert "Lea" not in str(err.value) and "756" not in str(err.value)


async def test_health_never_raises():
    down = await client(Script(httpx.ConnectError)).health(0.5)
    assert down.status == "down" and down.detail["error"] == "ConnectError"
    degraded = await client(Script(httpx.Response(200, json={"status": "degraded"}))).health(0.5)
    assert degraded.status == "degraded"
    broken = await client(Script(httpx.Response(500))).health(0.5)
    assert broken.status == "down"
