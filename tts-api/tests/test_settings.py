import pytest
from pydantic import ValidationError

from tts_api.core.settings import Settings


def prod(**kw) -> Settings:
    return Settings(_env_file=None, app_env="prod", audit_log_path=None, **kw)


def test_prod_with_auth_and_a_key_is_accepted():
    s = prod(auth_enabled=True, api_keys="key-a")

    assert s.client_keys() == ["key-a"]


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"auth_enabled": True}, {"api_keys": "key-a"}],
    ids=["nothing", "auth-without-keys", "keys-without-auth"],
)
def test_prod_without_auth_and_keys_refuses_to_start(kwargs):
    with pytest.raises(ValidationError, match="prod requires TTS_AUTH_ENABLED=true"):
        prod(**kwargs)


def test_prod_forbids_logging_spoken_text():
    with pytest.raises(ValidationError, match="TTS_AUDIT_LOG_TEXT"):
        prod(auth_enabled=True, api_keys="key-a", audit_log_text=True)


def test_prod_forbids_non_commercial_voices():
    with pytest.raises(ValidationError, match="(?i)non.?commercial"):
        prod(auth_enabled=True, api_keys="key-a", allow_non_commercial_voices=True)


def test_dev_allows_text_logging_and_non_commercial_voices():
    s = Settings(_env_file=None, audit_log_text=True, allow_non_commercial_voices=True, audit_log_path=None)

    assert (s.audit_log_text, s.allow_non_commercial_voices) == (True, True)


def test_comma_separated_keys_and_origins_are_split_and_trimmed(monkeypatch):
    monkeypatch.setenv("TTS_API_KEYS", " key-a , key-b ,")
    monkeypatch.setenv("TTS_CORS_ORIGINS", "https://a.example,https://b.example")

    s = Settings(_env_file=None, audit_log_path=None)

    assert (s.client_keys(), s.cors_origins) == (["key-a", "key-b"], ["https://a.example", "https://b.example"])


@pytest.mark.parametrize(("key", "enabled"), [(None, False), ("", False), ("el-key", True)])
def test_elevenlabs_is_enabled_only_with_a_non_empty_key(key, enabled):
    assert Settings(_env_file=None, elevenlabs_api_key=key, audit_log_path=None).elevenlabs_enabled is enabled
