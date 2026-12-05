"""answer-engine: POST /v1/answer, DELETE /v1/sessions/{id} (contract: answer-engine/docs/API.md)."""

from __future__ import annotations

from typing import Any, Literal

from css_config import responses
from pydantic import BaseModel, ConfigDict, Field

from .base import ServiceClient, StepError


class GuardInfo(BaseModel):
    verdict: str = "PASS"
    injection_suspected: bool = False
    emergency_number: str | None = None
    emergency_kind: str | None = None


class DialectInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    locale: str | None = None
    confidence: float | None = Field(None, ge=0, le=1)


class AnswerRequest(BaseModel):
    text: str
    locale: str
    session_id: str | None = None
    guard: GuardInfo | None = None
    dialect: DialectInfo | None = None
    trace_id: str | None = None
    channel: Literal["voice", "text"] = "voice"


class Citation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    n: int
    title: str
    url: str
    publisher: str = ""
    section: str = ""
    id: str = ""
    content_id: str = ""
    passage_url: str = ""  # the page the passage was taken from (`url` may be its translation)


class NextStep(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str = "none"
    label: str = ""


class CheckResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    ok: bool
    detail: str = ""
    severity: str = "hard"


class TraceStep(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    ms: int = 0
    model: str | None = None
    ok: bool = True
    usage: dict[str, int] = {}
    detail: dict[str, Any] = {}
    start_ms: int | None = None  # offset from the start of answer-engine's request (newer answer-engine)
    parent: str | None = None  # e.g. "compose" for a tool call made inside compose


class AnswerTrace(BaseModel):
    model_config = ConfigDict(extra="ignore")

    trace_id: str | None = None
    steps: list[TraceStep] = []
    tool_calls: list[str] = []
    retrieved_ids: list[str] = []
    prompt_versions: dict[str, str] = {}
    usage: dict[str, int] = {}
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
    """How an answer is spoken and shown (css_config.responses): tts-api fields, the avatar's mood and gesture."""

    tts: TtsStyle
    avatar: AvatarStyle

    @classmethod
    def of(cls, style: responses.Style) -> ResponseStyle:
        return cls.model_validate(style.as_dict())


class VisualPlan(BaseModel):
    """answer-engine's decision that a chart or slides would help (its visuals.py); extra_generation draws it later."""

    model_config = ConfigDict(extra="ignore")

    form: str = Field(description="bar | line | donut | slides | auto")
    rule: str = Field(description="calculation | model | asked: why it was offered")
    hint: str | None = None
    data: dict[str, Any] | list[Any] | None = None
    question: str | None = None


class AnswerResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    behaviour: str
    label: str
    speech_text: str
    display_text: str
    citations: list[Citation] = []
    numbers: dict[str, Any] = {}
    follow_up_question: str | None = None
    next_step: NextStep = NextStep()
    uncertainty: str | None = None
    language: str
    locale: str
    speech_locale_used: str
    checks: list[CheckResult] = []
    trace: AnswerTrace = AnswerTrace()
    session_id: str | None = None
    fallback: bool = False
    style: ResponseStyle | None = None  # optional: an answer-engine without it gets the behaviour's style (policy)
    speech_text_standard: str | None = None  # the Standard German speech before the dialect (for POST /v1/dialect)
    visual: VisualPlan | None = None  # a visual worth drawing (an older answer-engine: never)


class DialectRequest(BaseModel):
    """answer-engine POST /v1/dialect: an answer's Standard German speech -> the same in a dialect."""

    text: str
    locale: str
    trace_id: str | None = None


class DialectResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    speech_text: str
    locale: str
    speech_locale_used: str
    checks: list[CheckResult] = []
    trace: AnswerTrace = AnswerTrace()


class AnswerClient(ServiceClient):
    step = "answer"

    async def answer(self, request: AnswerRequest) -> AnswerResult:
        return await self.post_model("/v1/answer", request, AnswerResult)

    async def dialect(self, request: DialectRequest) -> DialectResult:
        return await self.post_model("/v1/dialect", request, DialectResult)

    async def forget(self, session_id: str) -> bool:
        """True if answer-engine knew the session, False if it was unknown or expired (404)."""
        try:
            await self.request("DELETE", f"/v1/sessions/{session_id}")
        except StepError as exc:
            if exc.status == 404:
                return False
            raise
        return True

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        knowledge = body.get("knowledge") or {}
        return {"llm_configured": body.get("llm_configured"), "knowledge": knowledge.get("status"),
                "memory": body.get("memory"), "prompt_version": body.get("prompt_version")}

