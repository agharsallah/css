"""The request the Brain receives and the answer it returns (also the HTTP contract, see docs/API.md)."""

from __future__ import annotations

from typing import Any, Literal

from css_config import responses
from pydantic import BaseModel, Field, model_validator

Behaviour = Literal["ANSWER", "CALCULATE", "CLARIFY", "GUIDE", "HANDOVER"]
BEHAVIOURS: tuple[str, ...] = Behaviour.__args__  # type: ignore[attr-defined]

# The guardrails' verdicts (guardrails/src/guardrails/labels.py). Not imported: the Brain is a separate service.
# Each has a template in config/responses.yaml (css_config.responses); a verdict without one (e.g. HANDOVER) gets the
# catalogue's fallback entry ("error").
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
    channel: Literal["voice", "text"] = Field(
        "voice", description="text (typed or signed input): no dialect rendering and speech_text is empty")


class Citation(BaseModel):
    n: int
    title: str
    url: str
    publisher: str = ""
    section: str = ""
    id: str = ""  # knowledge-api chunk id
    content_id: str = ""
    passage_url: str = ""  # the page the passage (its title, section, text) was taken from; `url` may be its
    #                        translation in the answer's language, where `section` is not a heading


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
    start_ms: int | None = Field(None, description="offset from the start of the request (None: not recorded)")
    parent: str | None = Field(None, description="the step this one ran inside, e.g. a tool call inside compose")


class Trace(BaseModel):
    trace_id: str | None = None
    steps: list[TraceStep] = Field(default_factory=list)
    tool_calls: list[str] = Field(default_factory=list)
    retrieved_ids: list[str] = Field(default_factory=list)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    usage: dict[str, int] = Field(default_factory=dict)
    total_ms: int = 0
    fail_reason: str | None = None


class TtsStyle(BaseModel):
    tone: str
    professionalism: str
    safe_mode: bool


class AvatarStyle(BaseModel):
    mood: str
    gesture: str


class ResponseStyle(BaseModel):
    """How the answer is spoken and shown (css_config.responses): tts-api fields and the avatar's mood and gesture."""

    tts: TtsStyle
    avatar: AvatarStyle

    @classmethod
    def of(cls, style: responses.Style) -> ResponseStyle:
        return cls.model_validate(style.as_dict())


VisualForm = Literal["auto", "bar", "line", "donut", "slides"]


class VisualPlan(BaseModel):
    """A visual worth drawing next to this answer (answer_engine/visuals.py decides; extra_generation draws it later).
    The fields map onto extra_generation's VisualRequest; the caller adds the answer's display_text, locale and
    citations."""

    form: VisualForm = Field(description="bar | line | donut | slides, or auto (extra_generation picks)")
    rule: Literal["calculation", "model", "asked"] = Field(
        description="why: the calculator split the bill, the compose model proposed it, or the customer asked")
    hint: str | None = Field(None, max_length=300, description="what to show, in a few words, in the answer language")
    data: dict[str, Any] | list[Any] | None = Field(
        None, description="computed numbers to draw (the calculator's); with display_text the only source of amounts")
    question: str | None = Field(None, max_length=1000,
                                 description="the customer's question, standalone and masked (helps pick the form)")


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
    trace: Trace = Field(default_factory=Trace)
    session_id: str | None = None
    fallback: bool = Field(False, description="True when a templated message was returned instead of a generated one")
    style: ResponseStyle | None = Field(None, description="tts and avatar style: the template's, else the behaviour's "
                                                          "(config/responses.yaml)")
    speech_text_standard: str | None = Field(
        None, description="the spoken text in Standard German, before any dialect rendering (generated answers on the "
                          "voice channel). A client may send it to POST /v1/dialect to have the same answer spoken in "
                          "another dialect. None for templates: reviewed texts are never re-rendered in dialect")
    visual: VisualPlan | None = Field(
        None, description="a chart or slides worth drawing next to this answer (extra_generation, POST /v1/visual), "
                          "decided by code (visuals.py); None for most answers and every template. Never waited for: "
                          "the answer is complete without it")

    @model_validator(mode="after")
    def _default_style(self) -> AnswerResult:
        """Every result carries a style, so TTS and the avatar need no verdict table of their own."""
        if self.style is None:
            self.style = ResponseStyle.of(responses.behaviour_style(self.behaviour))
        return self


class DialectRequest(BaseModel):
    """POST /v1/dialect: the Standard German speech of an answer (`speech_text_standard`) -> the same in a dialect."""

    text: str = Field(..., min_length=1, max_length=4000, description="Standard German speech text of an answer")
    locale: str = Field(..., description="the dialect to speak (any spelling css_config.locales.resolve() accepts)")
    trace_id: str | None = Field(None, max_length=128)


class DialectResult(BaseModel):
    speech_text: str = Field(description="the text to speak: the dialect rendering, or the Standard German text when "
                                         "the rendering failed its checks (then speech_locale_used is the fallback)")
    locale: str = Field(description="the dialect asked for (resolved)")
    speech_locale_used: str = Field(description="what speech_text is written in: the dialect, or its safe fallback")
    checks: list[CheckResult] = Field(default_factory=list)
    trace: Trace = Field(default_factory=Trace)
