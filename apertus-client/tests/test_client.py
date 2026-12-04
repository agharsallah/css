import pytest
from conftest import SETTINGS, FakeGateway, answer, sse

from apertus_client import (
    ApertusClient,
    ApertusError,
    ApertusSettings,
    ConfigError,
    ResponseError,
    system,
    user,
)


def test_ask_sends_model_key_and_messages():
    gw = FakeGateway(answer("Hallo"))
    assert gw.client().ask("Hi") == "Hallo"
    request, body = gw.requests[0], gw.bodies[0]
    assert str(request.url) == "https://gw.test/api/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer k"
    assert body["model"] == "apertus-v1-5-8b"
    assert body["messages"] == [{"role": "user", "content": "Hi"}]
    assert body["temperature"] == 0 and body["max_tokens"] == 800
    assert "tools" not in body and "response_format" not in body


def test_complete_returns_the_whole_answer():
    gw = FakeGateway(answer("70", reasoning="10% of 700 is 70"))
    response = gw.client().complete([user("10% von 700?")])
    assert response.content == "70"
    assert response.reasoning == "10% of 700 is 70"
    assert response.finish_reason == "stop" and not response.truncated
    assert response.usage.total_tokens == 15
    assert response.to_message() == {"role": "assistant", "content": "70"}


# ---------- system prompt ----------


def test_client_system_prompt_is_the_default():
    gw = FakeGateway(answer("a"))
    gw.client(system="Sei kurz.").ask("Hi")
    assert gw.bodies[0]["messages"][0] == {"role": "system", "content": "Sei kurz."}


def test_system_prompt_in_messages_wins_over_the_clients():
    gw = FakeGateway(answer("a"))
    gw.client(system="client").chat([system("messages"), user("Hi")])
    assert [m["content"] for m in gw.bodies[0]["messages"]] == ["messages", "Hi"]


def test_system_prompt_of_the_call_wins_over_everything():
    gw = FakeGateway(answer("a"), answer("b"))
    client = gw.client(system="client")
    client.ask("Hi", system="call")
    client.chat([system("messages"), user("Hi")], system="call")
    for body in gw.bodies:
        assert [m["content"] for m in body["messages"]] == ["call", "Hi"]


# ---------- options ----------


def test_model_and_options_per_client_and_per_call():
    gw = FakeGateway(answer("a"), answer("b"))
    client = gw.client(model="apertus-v1-5-70b", temperature=0.5, max_tokens=100)
    client.ask("x")
    client.ask("y", model="apertus-v1-5-8b", temperature=0, max_tokens=50, seed=7)
    first, second = gw.bodies
    assert (first["model"], first["temperature"], first["max_tokens"]) == ("apertus-v1-5-70b", 0.5, 100)
    assert (second["model"], second["temperature"], second["max_tokens"]) == ("apertus-v1-5-8b", 0, 50)
    assert second["seed"] == 7


def test_truncated_answer_is_flagged(caplog):
    gw = FakeGateway(answer("Die Franchise ist", finish="length"))
    assert gw.client().complete([user("x")]).truncated
    assert "cut off" in caplog.text


def test_not_configured():
    client = ApertusClient(ApertusSettings(model="m", base_url="https://gw.test", api_key=""))
    assert not client.configured
    with pytest.raises(ConfigError, match="not configured"):
        client.ask("x")


def test_no_messages():
    with pytest.raises(ApertusError, match="no messages"):
        FakeGateway().client().chat([])


def test_key_is_never_printed():
    assert "k" not in repr(SETTINGS).split("base_url")[1].replace("api/v1", "")  # only model and url show
    assert "api_key" not in repr(SETTINGS)


def test_client_as_context_manager_closes():
    with FakeGateway(answer("a")).client() as client:
        assert client.ask("x") == "a"


# ---------- JSON ----------


def test_chat_json_asks_for_json_mode_and_parses():
    gw = FakeGateway(answer('Sure:\n```json\n{"mode": "CLARIFY"}\n```'))
    assert gw.client().chat_json([user("x")]) == {"mode": "CLARIFY"}
    assert gw.bodies[0]["response_format"] == {"type": "json_object"}


def test_chat_json_rejects_prose():
    with pytest.raises(ResponseError):
        FakeGateway(answer("I think yes.")).client().chat_json([user("x")])


# ---------- streaming ----------


def test_stream_yields_pieces():
    gw = FakeGateway(sse("Die ", "Franchise ", "ist..."))
    assert list(gw.client(system="S").stream([user("x")])) == ["Die ", "Franchise ", "ist..."]
    body = gw.bodies[0]
    assert body["stream"] is True and body["messages"][0]["content"] == "S"


def test_stream_refuses_tools():
    with pytest.raises(ApertusError, match="tools"):
        list(FakeGateway().client().stream([user("x")], tools=[lambda: 1]))
