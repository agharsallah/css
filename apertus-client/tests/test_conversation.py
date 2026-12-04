import httpx
import pytest
from conftest import FakeGateway, answer, call, sse
from test_tools import split_bill

from apertus_client import UnavailableError


def test_follow_up_questions_keep_the_history():
    gw = FakeGateway(answer("Sie zahlen 370."), answer("Dann 550."))
    chat = gw.client().conversation(system="Erkläre einfach.")
    assert chat.ask("Rechnung 1000, Franchise 300?") == "Sie zahlen 370."
    assert chat.ask("Und mit Franchise 500?") == "Dann 550."

    assert [(m["role"], m["content"]) for m in gw.bodies[1]["messages"]] == [
        ("system", "Erkläre einfach."),
        ("user", "Rechnung 1000, Franchise 300?"),
        ("assistant", "Sie zahlen 370."),
        ("user", "Und mit Franchise 500?"),
    ]
    assert len(chat.messages) == 5 and chat.last_answer == "Dann 550."
    assert chat.usage.total_tokens == 30


def test_conversation_uses_the_clients_system_prompt_once():
    gw = FakeGateway(answer("a"))
    gw.client(system="client prompt").conversation().ask("x")
    roles = [m["role"] for m in gw.bodies[0]["messages"]]
    assert roles == ["system", "user"]


def test_options_per_conversation_and_per_turn():
    gw = FakeGateway(answer("a"), answer("b"))
    chat = gw.client().conversation(temperature=0.5, model="apertus-v1-5-70b")
    chat.ask("x")
    chat.ask("y", temperature=0)
    assert (gw.bodies[0]["temperature"], gw.bodies[0]["model"]) == (0.5, "apertus-v1-5-70b")
    assert (gw.bodies[1]["temperature"], gw.bodies[1]["model"]) == (0, "apertus-v1-5-70b")


def test_failed_turn_is_taken_back():
    gw = FakeGateway(httpx.Response(503), httpx.Response(503), httpx.Response(503), answer("ok"))
    chat = gw.client().conversation()
    with pytest.raises(UnavailableError):
        chat.ask("x")
    assert chat.messages == []
    assert chat.ask("x") == "ok"
    assert [m["role"] for m in chat.messages] == ["user", "assistant"]


def test_old_turns_are_dropped_but_not_the_system_prompt():
    gw = FakeGateway(*[answer(f"a{i}") for i in range(4)])
    chat = gw.client().conversation(system="S", max_turns=2)
    for i in range(4):
        chat.ask(f"q{i}")
    assert [m["content"] for m in chat.messages] == ["S", "q2", "a2", "q3", "a3"]


def test_conversation_with_tools_keeps_calls_and_results_together():
    gw = FakeGateway(
        answer(tool_calls=[call("split_bill", {"bill": 1000, "franchise": 300})]),
        answer("370"),
        answer("Gern."),
    )
    chat = gw.client().conversation(tools=[split_bill], max_turns=1)
    assert chat.ask("Rechnung 1000, Franchise 300?") == "370"
    assert [m["role"] for m in chat.messages] == ["user", "assistant", "tool", "assistant"]
    chat.ask("Danke")
    assert [m["role"] for m in chat.messages] == ["user", "assistant"]  # the whole first turn dropped together
    assert gw.bodies[2]["tools"]  # tools offered in every turn


def test_stream_in_a_conversation():
    gw = FakeGateway(sse("Hal", "lo"), answer("b"))
    chat = gw.client().conversation()
    assert "".join(chat.stream("x")) == "Hallo"
    chat.ask("y")
    assert [m["content"] for m in gw.bodies[1]["messages"]] == ["x", "Hallo", "y"]


def test_add_and_reset():
    chat = FakeGateway().client().conversation(system="S")
    chat.add({"role": "user", "content": "earlier"})
    chat.add({"role": "assistant", "content": "answer"})
    assert len(chat.messages) == 3
    chat.reset()
    assert chat.messages == [{"role": "system", "content": "S"}]
