"""What the Keera gateway documents beyond plain OpenAI: error codes, headers, the model list.

https://docs.keera.ch/reference/errors · https://docs.keera.ch/use/api
"""

import httpx
import pytest
from conftest import FakeGateway, answer, sse

from apertus_client import (
    ContextLengthError,
    GatewayError,
    QuotaError,
    UnavailableError,
    user,
)


def error(status: int, code: str, message: str = "nope", **headers: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "code": code}}, headers=headers)


def test_error_code_request_id_and_hint_are_on_the_error():
    gw = FakeGateway(error(401, "expired_api_key", "key expired", **{"X-Request-Id": "req_1"}))
    with pytest.raises(GatewayError) as caught:
        gw.client().ask("x")
    assert (caught.value.status, caught.value.code, caught.value.request_id) == (401, "expired_api_key", "req_1")
    assert "keera key rotate" in str(caught.value) and "req_1" in str(caught.value)


def test_wrong_base_url_says_how_to_fix_it():
    gw = FakeGateway(error(404, "wrong_base_url"))
    with pytest.raises(GatewayError, match="must end in /api/v1"):
        gw.client().ask("x")


@pytest.mark.parametrize(("status", "code"), [(402, "budget_exceeded"), (402, "credit_exhausted"),
                                              (429, "requests_quota_exceeded"), (429, "tokens_quota_exceeded")])
def test_used_up_quota_is_not_retried(status, code, no_sleep):
    gw = FakeGateway(error(status, code))
    with pytest.raises(QuotaError) as caught:
        gw.client().ask("x")
    assert isinstance(caught.value, UnavailableError)  # the usual "try later" fallback covers it
    assert caught.value.code == code
    assert len(gw.requests) == 1 and no_sleep == []


def test_per_minute_rate_limit_is_still_retried():
    gw = FakeGateway(error(429, "rate_limit_exceeded", **{"Retry-After": "3"}), answer("ok"))
    assert gw.client().ask("x") == "ok"
    assert len(gw.requests) == 2


def test_context_length_exceeded_has_its_own_error():
    gw = FakeGateway(error(400, "context_length_exceeded"))
    with pytest.raises(ContextLengthError):
        gw.client().ask("x")


def test_anthropic_style_errors_use_the_type_as_code():
    gw = FakeGateway(httpx.Response(400, json={"error": {"type": "invalid_request_error", "message": "bad"}}))
    with pytest.raises(GatewayError) as caught:
        gw.client().ask("x")
    assert caught.value.code == "invalid_request_error"


def test_response_meta_from_headers():
    ok = answer("ok")
    ok.headers.update({"X-Request-Id": "req_9", "X-Keera-Model": "apertus-v1-5-8b",
                       "X-RateLimit-Remaining-Requests": "59", "X-Keera-Budget-Remaining": "12.50",
                       "X-Keera-Budget-Scope": "project"})
    gw = FakeGateway(ok)
    client = gw.client()
    response = client.complete([user("x")])
    assert response.meta.request_id == "req_9"
    assert response.meta.requests_remaining == 59
    assert response.meta.budget_remaining_chf == 12.5 and response.meta.budget_scope == "project"
    assert response.meta.requests_limit is None  # absent header
    assert client.last_meta == response.meta


def test_stream_sets_last_meta():
    streamed = sse("a", "b")
    streamed.headers["X-Request-Id"] = "req_s"
    gw = FakeGateway(streamed)
    client = gw.client()
    assert "".join(client.stream([user("x")])) == "ab"
    assert client.last_meta.request_id == "req_s"


def test_client_name_and_conversation_session_headers():
    gw = FakeGateway(answer("1"), answer("2"), answer("3"))
    client = gw.client()
    chat = client.conversation(session_id="call-42")
    chat.ask("a")
    chat.ask("b")
    client.ask("c")
    assert all(r.headers["X-Keera-Client"].startswith("apertus-client") for r in gw.requests)
    assert [r.headers.get("X-Keera-Session") for r in gw.requests] == ["call-42", "call-42", None]


def test_each_conversation_gets_its_own_session_id():
    gw = FakeGateway()
    client = gw.client()
    assert client.conversation().session_id != client.conversation().session_id


def test_conversation_drops_oldest_turns_when_too_long():
    gw = FakeGateway(answer("1"), answer("2"), error(400, "context_length_exceeded"), answer("3"))
    chat = gw.client().conversation(system="S")
    chat.ask("first")
    chat.ask("second")
    assert chat.ask("third") == "3"
    retried = gw.bodies[-1]["messages"]
    assert [m["content"] for m in retried] == ["S", "second", "2", "third"]  # "first" dropped, system kept
    assert [m["content"] for m in chat.messages] == ["S", "second", "2", "third", "3"]


def test_conversation_gives_up_when_the_question_alone_is_too_long():
    gw = FakeGateway(error(400, "context_length_exceeded"))
    chat = gw.client().conversation()
    with pytest.raises(ContextLengthError):
        chat.ask("a very long question")
    assert chat.messages == []  # the question was taken back


def test_streamed_conversation_drops_oldest_turns_when_too_long():
    gw = FakeGateway(answer("1"), error(400, "context_length_exceeded"), sse("ok"))
    chat = gw.client().conversation()
    chat.ask("first")
    assert "".join(chat.stream("second")) == "ok"
    assert [m["content"] for m in chat.messages] == ["second", "ok"]


def test_list_models():
    gw = FakeGateway(httpx.Response(200, json={"object": "list", "data": [
        {"id": "apertus-v1-5-8b", "display_name": "Apertus v1.5 8B", "max_context_tokens": 262144,
         "capabilities": ["vision"], "location": "ch"},
    ]}))
    [model] = gw.client().list_models()
    assert model.id == "apertus-v1-5-8b" and model.name == "Apertus v1.5 8B"
    assert model.max_context_tokens == 262144 and model.capabilities == ("vision",) and model.location == "ch"
    assert gw.requests[0].method == "GET" and gw.requests[0].url.path == "/api/v1/models"
