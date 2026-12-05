"""Which knowledge-api the dashboard checks: the one answer-engine calls."""

from __future__ import annotations

from pathlib import Path

import pytest

from devdash.settings import Settings

SECRET = "k" * 64


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("KNOWLEDGE_API_URL", "DEVDASH_KNOWLEDGE_URL"):
        monkeypatch.delenv(name, raising=False)


def settings(root: Path) -> Settings:
    return Settings(repo_root=root, background=False)


def test_without_answer_engine_env_the_local_port_is_checked(tmp_path: Path) -> None:
    spec = settings(tmp_path).service_specs()["knowledge"]
    assert spec.url == "http://127.0.0.1:8030" and spec.port == 8030


def test_the_hosted_url_of_answer_engine_env_is_checked_and_the_key_never_read_into_settings(tmp_path: Path) -> None:
    (tmp_path / "answer-engine").mkdir()
    (tmp_path / "answer-engine" / ".env").write_text(
        f"KNOWLEDGE_API_URL=https://kb.example.org/  # hosted\nKNOWLEDGE_API_KEY={SECRET}\n")
    spec = settings(tmp_path).service_specs()["knowledge"]
    assert spec.url == "https://kb.example.org"
    assert spec.label == "knowledge-api (hosted)" and spec.port is None
    assert SECRET not in spec.model_dump_json()


def test_environment_wins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "answer-engine").mkdir()
    (tmp_path / "answer-engine" / ".env").write_text("KNOWLEDGE_API_URL=https://kb.example.org\n")
    monkeypatch.setenv("DEVDASH_KNOWLEDGE_URL", "http://127.0.0.1:9030")
    spec = settings(tmp_path).service_specs()["knowledge"]
    assert spec.url == "http://127.0.0.1:9030" and spec.label == "knowledge-api"
