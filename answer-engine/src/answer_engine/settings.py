"""Settings: config/engine.yaml, overridden by environment variables (prefix ANSWER_ENGINE_).

    ANSWER_ENGINE_MODELS__COMPOSE=apertus-v1-5-8b      # nested keys use "__"
    ANSWER_ENGINE_CONFIG=/path/to/other.yaml           # another YAML file
    KNOWLEDGE_API_URL=http://127.0.0.1:8030            # the shared names from the knowledge-api contract
    KNOWLEDGE_API_KEY=...

Secrets stay in .env (answer-engine/.env or the shared apertus-client/.env for the LLM key). Relative paths in the
YAML are relative to the answer-engine/ folder.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # the answer-engine/ folder
DEFAULT_CONFIG = ROOT / "config" / "engine.yaml"


class StepValues(BaseModel):
    understand: Any
    compose: Any
    dialect: Any
    repair: Any
    summarize: Any


class Models(StepValues):
    understand: str = "apertus-v1-5-8b"
    compose: str = "apertus-v1-5-70b"
    dialect: str = "apertus-v1-5-70b"
    repair: str = "apertus-v1-5-70b"
    summarize: str = "apertus-v1-5-8b"


class Temperatures(StepValues):
    understand: float = 0.0
    compose: float = 0.2
    dialect: float = 0.3
    repair: float = 0.0
    summarize: float = 0.0


class MaxTokens(StepValues):
    understand: int = 400
    compose: int = 900
    dialect: int = 400
    repair: int = 900
    summarize: int = 300


class Timeouts(BaseModel):
    llm_seconds: float = 45
    knowledge_seconds: float = 8


class ComposeSettings(BaseModel):
    max_tool_steps: int = 4
    max_tool_failures: int = 2  # the first failed tool call goes back to the model; this many end the turn
    tools: list[str] = Field(default_factory=lambda: ["search_knowledge", "read_document", "calculate_cost_share"])


class Budget(BaseModel):
    chars_per_token: float = 3.5
    compose_total_tokens: int = 9000
    memory_tokens: int = 1200
    evidence_tokens: int = 5500
    understand_memory_tokens: int = 600


class Retrieval(BaseModel):
    enabled: bool = True
    backend: Literal["http", "static"] = "http"
    fallback: Literal["static", "off"] = "static"  # backend=http: knowledge-api unavailable -> the fact sheet
    fallback_cooldown_seconds: float = 30  # after a failure, knowledge-api is skipped this long
    url: str = "http://127.0.0.1:8030"
    api_key: str | None = Field(default=None, repr=False)
    top_k: int = 5
    max_chars: int = 6000
    max_queries: int = 3
    max_sources: int = 8
    min_score: float = 0.0
    insurance_focus: bool = True
    expand_context: bool = True
    exclude_cited: bool = False
    static_file: str = "../Evals/facts.md"
    static_sources: str = "../Evals/sources.json"


class Speech(BaseModel):
    max_words: int = 60
    max_sentences: int = 4
    display_max_words: int = 120
    dialect_enabled: bool = True
    min_dialect_confidence: float = 0.0
    dialect_retries: int = 1


class Memory(BaseModel):
    backend: Literal["memory", "sqlite"] = "memory"
    sqlite_path: str = ".data/sessions.sqlite3"
    ttl_seconds: int = 1800
    max_sessions: int = 10000
    window_turns: int = 6
    max_cited: int = 20


class Checks(BaseModel):
    enabled: list[str] = Field(
        default_factory=lambda: ["schema", "citations", "numbers", "forbidden", "parity", "length", "speech_format",
                                 "facts"])
    repair_rounds: int = 1
    small_numbers_allowed: int = 12
    rules_file: str = "../Evals/rules.json"
    speech_file: str = "config/speech.yaml"
    dialect_markers_file: str = "config/dialect_markers.yaml"
    fact_rules_file: str = "config/fact_rules.yaml"


class Calculator(BaseModel):
    params_file: str = "config/cost_sharing.yaml"
    year: int = 2026


class Prompts(BaseModel):
    manifest: str = "prompts/manifest.yaml"
    fewshot_file: str = "../Evals/fewshot.jsonl"
    fewshot_per_behaviour: int = 1


class VisualSettings(BaseModel):
    """When an answer is offered a visual (visuals.py). The decision is code; extra_generation draws it later."""

    enabled: bool = True
    behaviours: list[str] = Field(default_factory=lambda: ["ANSWER", "CALCULATE", "GUIDE"])
    calculation: bool = True  # a calculator split gets a donut (a what-if over franchises: a bar) without a proposal
    model_proposals: bool = True  # the compose model may propose a form (prompts/visual.md)
    asked: bool = True  # "zeig mir das als Grafik" (config/visual.yaml cues) skips the session limits
    cues_file: str = "config/visual.yaml"
    min_chart_amounts: int = 2  # a proposed chart without calculator numbers needs this many in display_text
    min_slides_words: int = 35  # a deck for a shorter answer only when asked
    slides_cooldown_turns: int = 2  # no deck within N turns of the last one (unless asked)
    max_per_session: int = 4  # visuals offered per conversation (unless asked); at most 20


class LocaleSettings(BaseModel):
    default: str = "de-CH"


class Server(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8040


class TraceSettings(BaseModel):
    include_prompt_versions: bool = True


class _YamlSource(PydanticBaseSettingsSource):
    """Lowest priority: the YAML file (ANSWER_ENGINE_CONFIG or config/engine.yaml)."""

    def __init__(self, settings_cls: type[BaseSettings], path: Path):
        super().__init__(settings_cls)
        self.path = path

    def get_field_value(self, field, field_name):  # pragma: no cover - not used, __call__ returns everything
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        import yaml

        if not self.path.is_file():
            return {}
        return yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ANSWER_ENGINE_", env_nested_delimiter="__", extra="ignore")

    models: Models = Field(default_factory=Models)
    temperatures: Temperatures = Field(default_factory=Temperatures)
    max_tokens: MaxTokens = Field(default_factory=MaxTokens)
    timeouts: Timeouts = Field(default_factory=Timeouts)
    compose: ComposeSettings = Field(default_factory=ComposeSettings)
    budget: Budget = Field(default_factory=Budget)
    retrieval: Retrieval = Field(default_factory=Retrieval)
    speech: Speech = Field(default_factory=Speech)
    memory: Memory = Field(default_factory=Memory)
    checks: Checks = Field(default_factory=Checks)
    calculator: Calculator = Field(default_factory=Calculator)
    prompts: Prompts = Field(default_factory=Prompts)
    visual: VisualSettings = Field(default_factory=VisualSettings)
    locale: LocaleSettings = Field(default_factory=LocaleSettings)
    server: Server = Field(default_factory=Server)
    trace: TraceSettings = Field(default_factory=TraceSettings)

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings,
                                   file_secret_settings):
        path = Path(os.environ.get("ANSWER_ENGINE_CONFIG") or DEFAULT_CONFIG)
        return init_settings, env_settings, _YamlSource(settings_cls, path)

    def path(self, value: str) -> Path:
        """A path from the config, relative to the answer-engine/ folder."""
        p = Path(value)
        return p if p.is_absolute() else (ROOT / p).resolve()


def load_settings(**overrides: Any) -> Settings:
    """Read .env (module folder, then the shared apertus-client/.env), the YAML and the environment."""
    from apertus_client import load_dotenv

    load_dotenv(ROOT)
    settings = Settings(**overrides)
    if url := os.environ.get("KNOWLEDGE_API_URL"):
        settings.retrieval.url = url
    if key := os.environ.get("KNOWLEDGE_API_KEY"):
        settings.retrieval.api_key = key
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
