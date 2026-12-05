"""The request the Brain receives and the answer it returns (also the HTTP contract, see docs/API.md)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Behaviour = Literal["ANSWER", "CALCULATE", "CLARIFY", "GUIDE", "HANDOVER"]
BEHAVIOURS: tuple[str, ...] = Behaviour.__args__  # type: ignore[attr-defined]

# The guardrails' verdicts (guardrails/src/guardrails/labels.py). Not imported: the Brain is a separate service.
# Each has a template in prompts/fallbacks.yaml; a verdict without one (e.g. HANDOVER) gets the "error" template.
VERDICTS = ("PASS", "EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE",
            "DISCLOSE", "CLARIFY", "HANDOVER")

NextStepType = Literal["advisor", "mycss", "priminfo", "doctor", "emergency", "none"]


class GuardInfo(BaseModel):
    """What the input guardrails decided. Extra fields of the guardrails' answer are accepted and ignored."""

    model_config = {"extra": "ignore"}

    verdict: str = Field("PASS", description="PASS or a guardrails verdict; an unknown verdict fails closed")
    injection_suspected: bool = False
    emergency_number: str | None = None
    emergency_kind: str | None = None


class DialectInfo(BaseModel):
    model_config = {"extra": "ignore"}

    locale: str | None = None
    confidence: float | None = None


class AnswerRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000,
                      description="The user's turn, masked by privacy-filter (Standard German/French/Italian/English)")
    locale: str = Field("de-CH", description="Any spelling css_config.locales.resolve() accepts: gsw-BS, Basel, fr …")
    session_id: str | None = Field(None, max_length=128, description="Conversation memory key; none = no memory")
    guard: GuardInfo | None = Field(None, description="The guardrails' result; missing = PASS")
    dialect: DialectInfo | None = Field(None, description="Speech-in's dialect detection (confidence is used)")
    trace_id: str | None = Field(None, max_length=128)
    channel: Literal["voice", "text"] = "voice"


class TimelineBill(BaseModel):
    amount: float = Field(..., ge=0, le=1_000_000)
    date: str | None = Field(None, max_length=32, description="ISO date; bills are taken in date order")
    label: str | None = Field(None, max_length=80, description="e.g. 'GP', 'physio' (never a name)")
    hospital_days: int = Field(0, ge=0, le=365)


class TimelineRequest(BaseModel):
    bills: list[TimelineBill] = Field(..., min_length=1, max_length=100)
    franchise: float = Field(..., ge=0, le=5000)
    age_group: Literal["adult", "child"] = "adult"
    multimed: bool = False


class SentenceSupport(BaseModel):
    text: str = Field(..., description="The sentence as displayed, without [n] markers")
    status: Literal["sourced", "calculated", "general"]
    sources: list[int] = Field(default_factory=list, description="Citation numbers that back it")
    passage: str | None = Field(None, description="The excerpt of the source that backs it, for a click")
    overlap: float = Field(0, description="Share of its content words found in that source (0-1)")


class Citation(BaseModel):
    n: int
    title: str
    url: str
    publisher: str = ""
    section: str = ""
    id: str = ""  # knowledge-api chunk id
    content_id: str = ""


class NextStep(BaseModel):
    type: NextStepType = "none"
    label: str = ""


class CheckResult(BaseModel):
    name: str
    ok: bool
    detail: str = ""
    severity: Literal["hard", "soft"] = "hard"


class TraceStep(BaseModel):
    name: str
    ms: int = 0
    model: str | None = None
    ok: bool = True
    usage: dict[str, int] = Field(default_factory=dict)
    detail: dict[str, Any] = Field(default_factory=dict)


class Trace(BaseModel):
    trace_id: str | None = None
    steps: list[TraceStep] = Field(default_factory=list)
    tool_calls: list[str] = Field(default_factory=list)
    retrieved_ids: list[str] = Field(default_factory=list)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    usage: dict[str, int] = Field(default_factory=dict)
    total_ms: int = 0
    fail_reason: str | None = None


class AnswerResult(BaseModel):
    behaviour: Behaviour
    label: str = Field(..., description="Fine-grained Evals label: behaviour, or the guard verdict / SCOPE_HANDOVER")
    speech_text: str
    display_text: str
    citations: list[Citation] = Field(default_factory=list)
    numbers: dict[str, Any] = Field(default_factory=dict)
    follow_up_question: str | None = None
    next_step: NextStep = Field(default_factory=NextStep)
    uncertainty: str | None = None
    language: str
    locale: str
    speech_locale_used: str
    checks: list[CheckResult] = Field(default_factory=list)
    sentences: list[SentenceSupport] = Field(default_factory=list,
                                             description="Per displayed sentence: sourced / calculated / general")
    trace: Trace = Field(default_factory=Trace)
    session_id: str | None = None
    fallback: bool = Field(False, description="True when a templated message was returned instead of a generated one")
