"""Runtime configuration. Every field can be set as an environment variable (prefix TTS_) or in .env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _default_locales_path() -> Path:
    """Repo-wide config/locales.yaml: copied to <project>/config in the image, one level up in the repo."""
    for root in (PROJECT_ROOT, PROJECT_ROOT.parent):
        if (root / "config" / "locales.yaml").is_file():
            return root / "config" / "locales.yaml"
    return PROJECT_ROOT.parent / "config" / "locales.yaml"


def _csv(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TTS_", env_file=".env", extra="ignore")

    app_env: Literal["dev", "prod"] = "dev"

    # --- security ---
    auth_enabled: bool = False
    api_keys: Annotated[list[SecretStr], NoDecode] = Field(default_factory=list)
    rate_limit_per_minute: int = Field(60, ge=1)
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- limits ---
    max_text_chars: int = Field(2000, ge=1, le=10000)

    # --- catalog ---
    catalog_path: Path = PROJECT_ROOT / "config" / "catalog.yaml"
    locales_path: Path = Field(
        default_factory=_default_locales_path,
        validation_alias=AliasChoices("locales_path", "TTS_LOCALES_PATH", "CSS_LOCALES_PATH"),
    )

    # --- ElevenLabs ---
    elevenlabs_api_key: SecretStr | None = Field(
        None, validation_alias=AliasChoices("TTS_ELEVENLABS_API_KEY", "ELEVENLABS_API_KEY")
    )
    elevenlabs_model: str = "eleven_v4"
    elevenlabs_base_url: str = "https://api.elevenlabs.io"
    elevenlabs_timeout_s: float = 60.0
    elevenlabs_send_language_code: bool = True

    # --- Piper (local) ---
    piper_enabled: bool = True
    piper_voice_dir: Path = PROJECT_ROOT / "voices"
    piper_hf_repo: str = "d41k4n/piper-swissdial"
    # Pinned to the revision benchmarked in research/testing-tts (reproducible voices).
    piper_hf_revision: str = "f0a391ebd951ec1b9dae73d1c04c7f0441e08a33"
    allow_non_commercial_voices: bool = False

    # --- governance ---
    audit_log_path: Path | None = PROJECT_ROOT / "audit" / "audit.jsonl"
    audit_log_text: bool = False

    @model_validator(mode="before")
    @classmethod
    def _split_lists(cls, data):
        if not isinstance(data, dict):
            return data
        for key in ("api_keys", "cors_origins", "TTS_API_KEYS", "TTS_CORS_ORIGINS"):
            if key in data:
                data[key] = _csv(data[key])
        for key in ("audit_log_path", "TTS_AUDIT_LOG_PATH"):  # empty value means "stdout only"
            if key in data and isinstance(data[key], str) and not data[key].strip():
                data[key] = None
        return data

    @model_validator(mode="after")
    def _absolute_paths(self):
        """Relative paths are relative to the project root, not to the directory the server was started from."""
        for name in ("catalog_path", "locales_path", "piper_voice_dir", "audit_log_path"):
            value = getattr(self, name)
            if value is not None and not value.is_absolute():
                setattr(self, name, PROJECT_ROOT / value)
        return self

    @model_validator(mode="after")
    def _prod_guardrails(self):
        if self.app_env == "prod":
            if not self.auth_enabled or not self.api_keys:
                raise ValueError("prod requires TTS_AUTH_ENABLED=true and at least one TTS_API_KEYS entry")
            if self.allow_non_commercial_voices:
                raise ValueError("prod forbids TTS_ALLOW_NON_COMMERCIAL_VOICES=true (CC-BY-NC voices are not licensed "
                                 "for commercial use)")
            if self.audit_log_text:
                raise ValueError("prod forbids TTS_AUDIT_LOG_TEXT=true (spoken text may contain personal data)")
        return self

    # Secrets are read only through these two methods, so their use is easy to audit.
    def elevenlabs_key(self) -> str | None:
        return self.elevenlabs_api_key.get_secret_value() if self.elevenlabs_api_key else None

    def client_keys(self) -> list[str]:
        return [k.get_secret_value() for k in self.api_keys]

    @property
    def elevenlabs_enabled(self) -> bool:
        return bool(self.elevenlabs_key())


@lru_cache
def get_settings() -> Settings:
    return Settings()
