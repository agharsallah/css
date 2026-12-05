"""The orchestrator's own HTTP contract (the browser talks only to these). Service contracts are in clients/."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .clients.answer import Citation, NextStep, ResponseStyle
from .clients.base import ErrorKind, ServiceHealth

InputMode = Literal["voice", "text", "sign"]
ID_PATTERN = r"^[A-Za-z0-9._:\-]{1,128}$"


class DialectHint(BaseModel):
    """Speech-in's dialect detection, passed on to answer-engine."""

    model_config = ConfigDict(extra="ignore")

    locale: str | None = None
    confidence: float | None = Field(None, ge=0, le=1)


class TurnRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000, description="what the user said, typed or signed")
    locale: str | None = Field(None, description="any spelling css_config.locales.resolve() accepts; "
                                                  "missing or unknown = the orchestrator's default locale")
    session_id: str | None = Field(None, pattern=ID_PATTERN, description="one per conversation; generated if missing")
    trace_id: str | None = Field(None, pattern=ID_PATTERN, description="one per turn; generated if missing")
    input_mode: InputMode = "text"
    dialect: DialectHint | None = None


class GuardSummary(BaseModel):
    verdict: str
    emergency_number: str | None = None


class StepFailure(BaseModel):
    """A step that failed in a turn that still ended in a reviewed message (policy.py)."""

    step: str
    kind: ErrorKind


class TurnResult(BaseModel):
    """What the UI needs from one turn: answer-engine's answer plus the chain's own fields."""

    display_text: str
    speech_text: str
    citations: list[Citation] = []
    behaviour: str
    label: str
    next_step: NextStep = NextStep()
    follow_up_question: str | None = None
    uncertainty: str | None = None
    language: str
    locale: str
    speech_locale_used: str
    fallback: bool = False
    trace_id: str
    session_id: str
    guard: GuardSummary
    pii_found: bool
    timings_ms: dict[str, int] = Field(default_factory=dict, description="per step and `total`")
    style: ResponseStyle = Field(description="how to speak and show it: tts {tone, professionalism, safe_mode}, "
                                             "avatar {mood, gesture} (config/responses.yaml)")
    failures: list[StepFailure] = Field(default_factory=list,
                                        description="steps that failed; the text is then a reviewed template "
                                                    "(service_unavailable, the verdict's, HANDOVER's)")


class TurnError(BaseModel):
    """A turn that did not end in an answer. Codes only: the UI maps them to localized texts (no English
    error string reaches the screen)."""

    step: str | None = None
    kind: ErrorKind
    trace_id: str
    session_id: str


class HealthReport(BaseModel):
    status: Literal["ok", "degraded", "down"]
    services: dict[str, ServiceHealth]


class LocaleInfo(BaseModel):
    code: str
    id: str
    label: str
    language: str
    kind: str


class ConfigInfo(BaseModel):
    locales: list[LocaleInfo]
    default_locale: str
    features: dict[str, bool] = Field(description="which parts of the chain are up right now")
    services: dict[str, str] = Field(description="status per service: ok | degraded | down")
