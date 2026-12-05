"""Settings: environment variables (prefix EXTRA_GEN_), read once. The Apertus key and gateway are the shared ones
(LLM_API_KEY, LLM_BASE_URL in apertus-client/.env or the repository's .env); only the model choice is ours.

    EXTRA_GEN_MODEL=apertus-v1-5-8b      the writer. 8B: valid visuals in ~2-6 s; the 70B guard checks the texts
    EXTRA_GEN_TEMPERATURE=0.2
    EXTRA_GEN_MAX_TOKENS=1800            a 6-slide deck needs ~1'400
    EXTRA_GEN_MAX_ATTEMPTS=3             first try + repair rounds (code checks and guard); 1 = no repair
    EXTRA_GEN_JSON_MODE=1                the gateway's JSON mode
    EXTRA_GEN_TIMEOUT=30                 seconds per writer call (8B answers in 1.5-6 s)
    EXTRA_GEN_RETRIES=1                  gateway retries per call (timeout, 429, 5xx)
    EXTRA_GEN_DEADLINE=25                seconds for the whole generation: no new repair round starts after it
    EXTRA_GEN_GROUNDING=strict           strict: every number must be in the input · off: not checked
    EXTRA_GEN_REVIEW=apertus             apertus: the guard (guard.py, a larger model) checks every valid visual;
                                         off: no check (local development only)
    EXTRA_GEN_REVIEW_MODEL=apertus-v1-5-70b
    EXTRA_GEN_REVIEW_PROMPT=guard/prompt.toml
    EXTRA_GEN_REVIEW_TIMEOUT=20          seconds per judge call (70B answers in 0.3-3.5 s)
    EXTRA_GEN_CACHE=128                  results kept in memory: the same request again costs no call (0 = off)
    EXTRA_GEN_TEMPLATES=on               calculator data (a bill split, a franchise comparison) is drawn from reviewed
                                         texts in code (templates.py), no model call; off: the model writes every one
    EXTRA_GEN_HOST=127.0.0.1  EXTRA_GEN_PORT=8045
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

from apertus_client import MODEL_8B, MODEL_70B, load_dotenv

from .prompts import ROOT


def _env(name: str, default: str) -> str:
    return os.environ.get(f"EXTRA_GEN_{name}") or default


@dataclass(frozen=True)
class Settings:
    model: str = MODEL_8B
    temperature: float = 0.2
    max_tokens: int = 1800
    max_attempts: int = 3
    json_mode: bool = True
    timeout: float = 30.0
    retries: int = 1
    deadline: float = 25.0
    grounding: Literal["strict", "off"] = "strict"
    review: Literal["apertus", "off"] = "apertus"
    review_model: str = MODEL_70B
    review_prompt: str = ""  # "" = guard/prompt.toml
    review_timeout: float = 20.0
    cache: int = 128
    templates: bool = True
    host: str = "127.0.0.1"
    port: int = 8045

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv(ROOT)  # extra_generation/.env, then up to the repository root, then apertus-client/.env
        grounding = _env("GROUNDING", "strict")
        if grounding not in ("strict", "off"):
            raise ValueError(f"EXTRA_GEN_GROUNDING must be strict or off, not {grounding!r}")
        review = _env("REVIEW", "apertus")
        if review not in ("apertus", "off"):
            raise ValueError(f"EXTRA_GEN_REVIEW must be apertus or off, not {review!r}")
        return cls(
            model=_env("MODEL", MODEL_8B),
            temperature=float(_env("TEMPERATURE", "0.2")),
            max_tokens=int(_env("MAX_TOKENS", "1800")),
            max_attempts=max(1, int(_env("MAX_ATTEMPTS", "3"))),
            json_mode=_env("JSON_MODE", "1").lower() not in ("0", "false", "no"),
            timeout=float(_env("TIMEOUT", "30")),
            retries=max(0, int(_env("RETRIES", "1"))),
            deadline=float(_env("DEADLINE", "25")),
            grounding=grounding,  # type: ignore[arg-type]
            review=review,  # type: ignore[arg-type]
            review_model=_env("REVIEW_MODEL", MODEL_70B),
            review_prompt=_env("REVIEW_PROMPT", ""),
            review_timeout=float(_env("REVIEW_TIMEOUT", "20")),
            cache=max(0, int(_env("CACHE", "128"))),
            templates=_env("TEMPLATES", "on").lower() not in ("off", "0", "false", "no"),
            host=_env("HOST", "127.0.0.1"),
            port=int(_env("PORT", "8045")),
        )
