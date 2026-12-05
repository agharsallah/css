"""Settings from the environment (prefix ORCHESTRATOR_, nested keys with "__") or orchestrator/.env.

    ORCHESTRATOR_PORT=8060
    ORCHESTRATOR_PRIVACY__URL=http://127.0.0.1:8010     ORCHESTRATOR_PRIVACY__TIMEOUT=30
    ORCHESTRATOR_GUARDRAILS__URL=...                     ORCHESTRATOR_ANSWER__TIMEOUT=120

Only module settings live here (ports, URLs, timeouts, sizes). Locale codes come from css_config.
"""

from __future__ import annotations

from pathlib import Path

from css_config import locales
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # the orchestrator/ folder


class ServiceSettings(BaseModel):
    """One downstream service: where it is and how long one call may take."""

    url: str
    timeout: float = Field(30.0, gt=0, description="seconds for one call (read/write); connect is shorter")
    connect_timeout: float = Field(2.0, gt=0)
    retries: int = Field(1, ge=0, le=3, description="extra attempts on connection errors only, never on 4xx/5xx")
    max_connections: int = Field(50, ge=1)

    @field_validator("url")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.rstrip("/")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORCHESTRATOR_", env_nested_delimiter="__",
                                      env_file=ROOT / ".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8060

    privacy: ServiceSettings = ServiceSettings(url="http://127.0.0.1:8010", timeout=30)
    guardrails: ServiceSettings = ServiceSettings(url="http://127.0.0.1:8020", timeout=30)
    # compose (70B + tools) + dialect + one repair can take a minute on a busy gateway
    answer: ServiceSettings = ServiceSettings(url="http://127.0.0.1:8040", timeout=120)
    health_timeout: float = Field(2.0, gt=0, description="seconds per service for GET /health")

    default_locale: str = Field("de-CH", description="when a turn has no locale or one css_config cannot resolve")
    history_messages: int = Field(6, ge=0, description="masked user messages kept per session for the guardrails")
    max_sessions: int = Field(10_000, ge=1)
    session_ttl_seconds: int = Field(1800, ge=1)

    traces_dir: Path = ROOT / "traces"
    trace_cache_size: int = Field(1000, ge=0, description="recent traces kept in memory for GET /v1/traces/{id}")
    eval_runs_dir: Path = ROOT / "eval_runs"
    guard_eval_runs_dir: Path = Field(ROOT.parent / "guardrails-eval" / "runs",
                                      description="the guardrails layer's reference: the last guardrails-eval run")

    @field_validator("default_locale")
    @classmethod
    def _known_locale(cls, value: str) -> str:
        code = locales.resolve(value)
        if code is None:
            raise ValueError(f"default_locale {value!r} is not a css_config locale")
        return code

    @field_validator("traces_dir", "eval_runs_dir", "guard_eval_runs_dir")
    @classmethod
    def _relative_to_module(cls, value: Path) -> Path:
        return value if value.is_absolute() else ROOT / value

    def services(self) -> dict[str, ServiceSettings]:
        """Every downstream service by name. Later steps add speech_in, tts and sign here."""
        return {"privacy": self.privacy, "guardrails": self.guardrails, "answer": self.answer}
