"""Settings from the environment: overriding one field of a service keeps that service's other defaults."""

from __future__ import annotations

from orchestrator.settings import Settings


def test_url_override_keeps_the_service_timeout(monkeypatch):
    monkeypatch.setenv("ORCHESTRATOR_ANSWER__URL", "http://127.0.0.1:8240")
    monkeypatch.setenv("ORCHESTRATOR_SPEECH_IN__URL", "http://127.0.0.1:8201")
    settings = Settings(_env_file=None)
    assert settings.answer.url == "http://127.0.0.1:8240"
    assert settings.answer.timeout == 120
    assert settings.speech_in.timeout == 60


def test_timeout_override_keeps_the_service_url(monkeypatch):
    monkeypatch.setenv("ORCHESTRATOR_ANSWER__TIMEOUT", "90")
    settings = Settings(_env_file=None)
    assert settings.answer.timeout == 90
    assert settings.answer.url == "http://127.0.0.1:8040"


def test_explicit_partial_service_keeps_its_defaults():
    settings = Settings(_env_file=None, answer={"url": "http://answer.test/"})
    assert settings.answer.url == "http://answer.test"
    assert settings.answer.timeout == 120


def test_untouched_services_keep_their_defaults(monkeypatch):
    monkeypatch.setenv("ORCHESTRATOR_PRIVACY__URL", "http://127.0.0.1:8210")
    settings = Settings(_env_file=None)
    assert settings.privacy.timeout == 30
    assert settings.answer.timeout == 120
    assert settings.answer.url == "http://127.0.0.1:8040"
