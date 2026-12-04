import pytest

from apertus_client import ApertusSettings, ResponseError, extract_json, load_dotenv


@pytest.mark.parametrize(
    ("text", "expected"),
    [('{"a": 1}', {"a": 1}), ("here: [1, 2] done", [1, 2]), ('```json\n{"a": [1]}\n```', {"a": [1]})],
)
def test_extract_json(text, expected):
    assert extract_json(text) == expected


def test_extract_json_rejects_prose():
    with pytest.raises(ResponseError):
        extract_json("I think the answer is yes.")


def test_from_env_reads_retries_and_timeout(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("LLM_TIMEOUT", "15")
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")
    settings = ApertusSettings.from_env()
    assert (settings.timeout, settings.max_retries) == (15.0, 0)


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
