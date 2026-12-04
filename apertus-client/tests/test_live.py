"""Against the real gateway. Opt-in, they use the shared quota:

    uv run pytest -m live -v
"""

import pytest
from test_tools import split_bill

from apertus_client import (
    MODEL_8B,
    MODEL_8B_THINKING,
    MODEL_70B,
    ApertusClient,
    ApertusSettings,
    GatewayError,
    user,
)

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def client():
    c = ApertusClient(system="Antworte immer kurz und auf Deutsch.")
    if not c.configured:
        pytest.skip("no LLM_API_KEY in .env")
    with c:
        yield c


def test_ask_with_system_prompt(client):
    answer = client.ask("Was ist 10 Prozent von 700? Nur die Zahl.")
    assert "70" in answer


def test_follow_up_remembers_context(client):
    chat = client.conversation()
    chat.ask("Merke dir die Zahl 4711. Antworte nur mit OK.")
    assert "4711" in chat.ask("Welche Zahl solltest du dir merken? Nur die Zahl.")


@pytest.mark.parametrize("model", [MODEL_8B, MODEL_70B])
def test_tool_calling_end_to_end(client, model):
    run = client.run_tools(
        [user("Meine Rechnung ist 1000 Franken, meine Franchise 300. Wie viel zahle ich? Benutze das Tool.")],
        tools=[split_bill],
        model=model,
        tool_choice="required",  # with "auto" the model may do the maths itself: force the tool for numbers
    )
    assert [c.name for c in run.tool_calls] == ["split_bill"]
    assert run.tool_calls[0].arguments["bill"] == 1000
    assert "370" in run.content


def test_chat_json(client):
    # Checks the format, not the facts: the model's own knowledge is not reliable (8B once said 100 instead of 300).
    data = client.chat_json([user('Antworte nur mit JSON: {"sprache": "<Sprache dieser Frage>", "woerter": <Anzahl>}')])
    assert set(data) == {"sprache", "woerter"} and isinstance(data["woerter"], int)


def test_stream(client):
    pieces = list(client.stream([user("Zähle von 1 bis 5, mit Kommas.")]))
    assert len(pieces) > 1 and "5" in "".join(pieces)


def test_thinking_model_returns_reasoning(client):
    response = client.complete([user("Was ist 10% von 700?")], model=MODEL_8B_THINKING, max_tokens=600)
    assert response.reasoning and "70" in response.content


def test_wrong_key_is_a_gateway_error():
    settings = ApertusSettings.from_env()
    bad = ApertusClient(ApertusSettings(model=settings.model, base_url=settings.base_url, api_key="wrong"))
    with pytest.raises(GatewayError) as error:
        bad.ask("x")
    assert error.value.status in (401, 403)


def test_list_models_and_request_id(client):
    models = {m.id: m for m in client.list_models()}
    assert {MODEL_8B, MODEL_70B, MODEL_8B_THINKING} <= set(models)
    assert models[MODEL_8B].max_context_tokens
    assert client.last_meta.request_id
