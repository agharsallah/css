"""Offline tests: the gateway is replaced by httpx.MockTransport, no key and no network needed."""

import httpx
import pytest

import apertus_client.client as client_module
from apertus_client import ApertusClient, ApertusError, ApertusSettings, extract_json, load_dotenv

SETTINGS = ApertusSettings(model="apertus-v1-5-8b", base_url="https://gw.test/api/v1", api_key="k", max_retries=2)


def fake_gateway(*responses: httpx.Response | Exception) -> tuple[httpx.Client, list[httpx.Request]]:
    """An httpx client that answers with `responses` in order and records the requests."""
    queue, seen = list(responses), []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def answer(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content}}]})


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(client_module.time, "sleep", lambda s: None)


def test_ask_sends_model_key_and_messages():
    http, seen = fake_gateway(answer("Hallo"))
    client = ApertusClient(SETTINGS, http=http)
    assert client.ask("Hi", system="Be brief") == "Hallo"
    request = seen[0]
    assert str(request.url) == "https://gw.test/api/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer k"
    body = request.read().decode()
    assert '"model":"apertus-v1-5-8b"' in body and '"role":"system"' in body and '"temperature":0.0' in body


def test_model_override_per_client_and_per_call():
    http, seen = fake_gateway(answer("a"), answer("b"))
    client = ApertusClient(SETTINGS, model="apertus-v1-5-70b", http=http)
    client.ask("x")
    client.ask("y", model="apertus-v1-5-8b-thinking")
    assert '"apertus-v1-5-70b"' in seen[0].read().decode()
    assert '"apertus-v1-5-8b-thinking"' in seen[1].read().decode()


def test_retries_when_busy_then_succeeds():
    http, seen = fake_gateway(httpx.Response(503), httpx.ReadTimeout("slow"), answer("ok"))
    assert ApertusClient(SETTINGS, http=http).ask("x") == "ok"
    assert len(seen) == 3


def test_gives_up_after_the_retries():
    http, seen = fake_gateway(httpx.Response(429), httpx.Response(429), httpx.Response(429))
    with pytest.raises(ApertusError, match="after 3 attempts"):
        ApertusClient(SETTINGS, http=http).ask("x")


def test_wrong_key_fails_at_once():
    http, seen = fake_gateway(httpx.Response(401, text="invalid key"))
    with pytest.raises(ApertusError, match="401"):
        ApertusClient(SETTINGS, http=http).ask("x")
    assert len(seen) == 1


def test_not_configured():
    client = ApertusClient(ApertusSettings(model="m", base_url="https://gw.test", api_key=""))
    assert not client.configured
    with pytest.raises(ApertusError, match="not configured"):
        client.ask("x")


def test_chat_json():
    http, _ = fake_gateway(answer('Sure:\n```json\n{"mode": "CLARIFY"}\n```'))
    assert ApertusClient(SETTINGS, http=http).chat_json([{"role": "user", "content": "x"}]) == {"mode": "CLARIFY"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [('{"a": 1}', {"a": 1}), ('here: [1, 2] done', [1, 2]), ('```json\n{"a": [1]}\n```', {"a": [1]})],
)
def test_extract_json(text, expected):
    assert extract_json(text) == expected


def test_extract_json_rejects_prose():
    with pytest.raises(ApertusError):
        extract_json("I think the answer is yes.")


def test_dotenv_closer_file_wins_and_environment_wins_over_files(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()  # the "repo root"
    (tmp_path / ".env").write_text("LLM_NAME=root-model\nLLM_API_KEY=root-key\nLLM_BASE_URL=https://root\n")
    module = tmp_path / "my-cube"
    module.mkdir()
    (module / ".env").write_text("LLM_NAME=cube-model\n")
    for var in ("LLM_NAME", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "https://from-env")
    monkeypatch.setattr("apertus_client.settings.CLIENT_DIR", tmp_path / "no-client-env-here")
    monkeypatch.chdir(module)

    load_dotenv()
    settings = ApertusSettings.from_env()
    assert settings.model == "cube-model"  # the module's own .env
    assert settings.api_key == "root-key"  # the repo-root .env
    assert settings.base_url == "https://from-env"  # the real environment


def test_dotenv_in_the_client_folder_is_found_from_any_module(tmp_path, monkeypatch):
    client_dir = tmp_path / "apertus-client"
    client_dir.mkdir()
    (client_dir / ".env").write_text("LLM_API_KEY=client-key\n")
    module = tmp_path / "other-cube"
    module.mkdir()
    (tmp_path / ".git").mkdir()
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr("apertus_client.settings.CLIENT_DIR", client_dir)
    monkeypatch.chdir(module)

    load_dotenv()
    assert ApertusSettings.from_env().api_key == "client-key"
