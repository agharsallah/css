"""Settings from the environment (prefix ORCHESTRATOR_, nested keys with "__") or orchestrator/.env.

    ORCHESTRATOR_PORT=8060
    ORCHESTRATOR_PRIVACY__URL=http://127.0.0.1:8010     ORCHESTRATOR_PRIVACY__TIMEOUT=30
    ORCHESTRATOR_GUARDRAILS__URL=...                     ORCHESTRATOR_ANSWER__TIMEOUT=120
    ORCHESTRATOR_SPEECH_IN__URL=http://127.0.0.1:8001    ORCHESTRATOR_TTS__URL=...   ORCHESTRATOR_SIGN__URL=...
    ORCHESTRATOR_TURN_DEADLINE=60                        ORCHESTRATOR_BREAKER__FAILURES=3
    ORCHESTRATOR_BREAKER__OPEN_SECONDS=20
    ORCHESTRATOR_VISUAL__URL=http://127.0.0.1:8045       ORCHESTRATOR_VISUALS=false (never offer a visual)

Only module settings live here (ports, URLs, timeouts, sizes). Locale codes come from css_config.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from css_config import locales
from pydantic import BaseModel, Field, field_validator, model_validator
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


class BreakerSettings(BaseModel):
    """The circuit breaker every service client has (resilience.py)."""

    failures: int = Field(3, ge=0, description="failed calls in a row that open it; 0 = no breaker")
    open_seconds: float = Field(20.0, gt=0, description="how long it stays open before one trial call")


# Per-service defaults. A partial override (one env var such as ORCHESTRATOR_ANSWER__URL, or a dict) is merged
# onto these, so setting the URL never resets that service's timeout to the class default.
SERVICE_DEFAULTS: dict[str, dict[str, Any]] = {
    "privacy": {"url": "http://127.0.0.1:8010", "timeout": 30},
    "guardrails": {"url": "http://127.0.0.1:8020", "timeout": 30},
    # compose (70B + tools) + dialect + one repair can take a minute on a busy gateway
    "answer": {"url": "http://127.0.0.1:8040", "timeout": 120},
    # Voice (step 4). Speech-in: up to 60 s of audio through whisper or Scribe. tts: the time between two audio
    # chunks (the stream is relayed, not buffered). sign: sign-in and compose (compose may call Apertus).
    "speech_in": {"url": "http://127.0.0.1:8001", "timeout": 60, "retries": 1},
    "tts": {"url": "http://127.0.0.1:8000", "timeout": 30},
    "sign": {"url": "http://127.0.0.1:8050", "timeout": 30},
    # extra_generation: one chart or slide deck after the answer (its own deadline is 25 s, a repair round included)
    "visual": {"url": "http://127.0.0.1:8045", "timeout": 30},
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORCHESTRATOR_", env_nested_delimiter="__",
                                      env_file=ROOT / ".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8060

    privacy: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["privacy"])
    guardrails: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["guardrails"])
    answer: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["answer"])
    speech_in: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["speech_in"])
    tts: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["tts"])
    sign: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["sign"])
    visual: ServiceSettings = ServiceSettings(**SERVICE_DEFAULTS["visual"])
    visuals: bool = Field(True, description="offer answer-engine's visual plans to the UI (POST /v1/visual draws "
                                            "them after the answer); false = never offered, extra_generation unused")
    visual_plans: int = Field(1000, ge=1, description="offered plans kept in memory for POST /v1/visual (the "
                                                      "oldest go first; also dropped after session_ttl_seconds)")
    max_upload_bytes: int = Field(25 * 1024 * 1024, ge=1, description="largest recording /v1/transcribe accepts "
                                                                       "(Speech-in's own limit)")
    health_timeout: float = Field(2.0, gt=0, description="seconds per service for GET /health")
    turn_deadline: float = Field(60.0, gt=0, description="seconds one /v1/turn may take in all; the call in flight "
                                                         "when it passes is cancelled (failure kind `deadline`)")
    breaker: BreakerSettings = BreakerSettings()

    default_locale: str = Field("de-CH", description="when a turn has no locale or one css_config cannot resolve")
    history_messages: int = Field(6, ge=0, description="masked user messages kept per session for the guardrails")
    max_sessions: int = Field(10_000, ge=1)
    session_ttl_seconds: int = Field(1800, ge=1)

    traces_dir: Path = ROOT / "traces"
    trace_cache_size: int = Field(1000, ge=0, description="recent traces kept in memory for GET /v1/traces/{id}")
    trace_index_sessions: int = Field(2000, ge=1, description="sessions GET /v1/traces?session_id= keeps listed "
                                                              "in memory (the least recently active go first)")
    trace_index_days: int = Field(3, ge=0, description="newest day files read (once, on the first list request) "
                                                       "to fill that index after a restart; 0 = none")
    eval_runs_dir: Path = ROOT / "eval_runs"
    guard_eval_runs_dir: Path = Field(ROOT.parent / "guardrails-eval" / "runs",
                                      description="the guardrails layer's reference: the last guardrails-eval run")

    @model_validator(mode="before")
    @classmethod
    def _merge_service_defaults(cls, data: Any) -> Any:
        """A service given in part (env or dict) keeps its own defaults for the fields not given."""
        if not isinstance(data, dict):
            return data
        merged = dict(data)
        for name, defaults in SERVICE_DEFAULTS.items():
            value = merged.get(name)
            if isinstance(value, dict):
                merged[name] = {**defaults, **value}
        return merged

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
        """Every downstream service by name."""
        return {"privacy": self.privacy, "guardrails": self.guardrails, "answer": self.answer,
                "speech_in": self.speech_in, "tts": self.tts, "sign": self.sign, "visual": self.visual}
