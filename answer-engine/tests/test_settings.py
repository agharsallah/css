from answer_engine.settings import Settings, load_settings


def test_yaml_is_read():
    s = Settings()
    assert s.models.compose and s.server.port == 8040 and "numbers" in s.checks.enabled


def test_env_overrides_yaml(monkeypatch):
    monkeypatch.setenv("ANSWER_ENGINE_MODELS__COMPOSE", "apertus-v1-5-8b")
    monkeypatch.setenv("ANSWER_ENGINE_MEMORY__TTL_SECONDS", "60")
    monkeypatch.setenv("KNOWLEDGE_API_URL", "http://kb:9000")
    s = load_settings()
    assert s.models.compose == "apertus-v1-5-8b" and s.memory.ttl_seconds == 60
    assert s.retrieval.url == "http://kb:9000"
    assert s.models.understand == Settings().models.understand  # other keys still from the YAML


def test_other_yaml_file(tmp_path, monkeypatch):
    (tmp_path / "e.yaml").write_text("server: {port: 9999}\n", encoding="utf-8")
    monkeypatch.setenv("ANSWER_ENGINE_CONFIG", str(tmp_path / "e.yaml"))
    assert Settings().server.port == 9999
