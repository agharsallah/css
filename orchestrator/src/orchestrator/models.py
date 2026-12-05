"""The orchestrator's own HTTP contract (the browser talks only to these). Service contracts are in clients/."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .clients.answer import Citation, NextStep, ResponseStyle
from .clients.base import ErrorKind, ServiceHealth

InputMode = Literal["voice", "text", "sign"]
ID_PATTERN = r"^[A-Za-z0-9._:\-]{1,128}$"


DialectSource = Literal["picker", "user", "classifier", "text", "language", "none"]


class DialectHint(BaseModel):
    """Speech-in's dialect detection (or the caller's own choice), passed on to answer-engine."""

    model_config = ConfigDict(extra="ignore")

    locale: str | None = None
    confidence: float | None = Field(None, ge=0, le=1)
    source: DialectSource | None = Field(None, description="who chose the region: picker / user (the caller, in the "
                                                           "UI), classifier (audio) or text (the transcript's words; "
                                                           "Speech-in's `dialect.source`), language, none")


class TurnRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000, description="what the user said, typed or signed")
    locale: str | None = Field(None, description="any spelling css_config.locales.resolve() accepts; "
                                                  "missing or unknown = the orchestrator's default locale")
    session_id: str | None = Field(None, pattern=ID_PATTERN, description="one per conversation; generated if missing")
    trace_id: str | None = Field(None, pattern=ID_PATTERN, description="one per turn; generated if missing")
    client: str | None = Field(None, pattern=r"^[\w.:/@+\- ]{1,120}$",
                               description="who sent the turn, for the audit trail (trace input `client`), e.g. "
                                           "`mcp:claude-code/2.1.0` from mcp-server; the web app sends none")
    input_mode: InputMode = "text"
    dialect: DialectHint | None = None
    visual: Literal["auto", "off"] = Field("auto", description="auto: offer a chart or slides when answer-engine "
                                                                "planned one (TurnResult.visual); off: never (a client "
                                                                "that cannot draw it, e.g. mcp-server)")


VoiceSource = Literal["detected", "picked", "fallback", "standard"]


class VoiceChoice(BaseModel):
    """Which voice speaks a spoken turn's answer, and why. In the turn's result and its trace (`result.voice`)."""

    locale: str = Field(description="the conversation's locale (what the turn asked for)")
    speech_locale: str = Field(description="what the answer is spoken in (answer-engine's speech_locale_used)")
    dialect: bool = Field(description="spoken in a Swiss German dialect")
    source: VoiceSource = Field(description="detected: the region Speech-in's dialect classifier heard (validated, "
                                            "confident); picked: the UI picker's region; fallback: Standard German "
                                            "although the caller speaks Swiss German (see reason); standard: a "
                                            "standard locale (fr-CH, de-CH, ...)")
    reason: str = Field(description="one line, English, for the trace and the audit view (not for the caller): "
                                    "'detected (text, 0.86): ...', 'picked by you: ...', 'fallback: ...'")
    confidence: float | None = Field(None, description="the detector's confidence when source is detected")
    method: Literal["classifier", "text"] | None = Field(None, description="detected: how (the audio classifier or "
                                                                            "the words of the transcript)")


class GuardSummary(BaseModel):
    verdict: str
    emergency_number: str | None = None


class StepFailure(BaseModel):
    """A step that failed in a turn that still ended in a reviewed message (policy.py)."""

    step: str
    kind: ErrorKind


class VisualOffer(BaseModel):
    """answer-engine planned a chart or slides for this answer. Not drawn yet: POST /v1/visual with the turn's
    trace_id and session_id makes it (1.6-4 s, more with a repair round), while the answer is shown and spoken."""

    form: str = Field(description="what will be drawn: bar | line | donut | slides | auto (extra_generation picks)")
    rule: str = Field(description="why: calculation (the calculator split the bill), model (the answer model "
                                  "proposed it) or asked (the customer asked to see it)")


class VisualAsk(BaseModel):
    """POST /v1/visual: make the visual offered with a turn."""

    trace_id: str = Field(..., pattern=ID_PATTERN, description="the turn's trace_id (TurnResult.trace_id)")
    session_id: str = Field(..., pattern=ID_PATTERN, description="the turn's session_id (it must match)")


class VisualReply(BaseModel):
    """The visual, or why there is none. Always 200 for an offered visual: no visual is never an error to show."""

    ok: bool
    visual: dict | None = Field(None, description="the Visual JSON (extra_generation/schema/visual.schema.json): "
                                                  "renderVisual(el, visual); validate before drawing")
    form: str | None = Field(None, description="what was made: bar | line | donut | slides")
    reason: str | None = Field(None, description="why none: no_numbers, llm_unavailable, invalid, "
                                                 "rejected_by_review, review_unavailable, service_unavailable, ...")
    trace_id: str
    session_id: str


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
    voice: VoiceChoice | None = Field(None, description="spoken turns (input_mode voice): which voice speaks the "
                                                        "answer and why (detected / picked / fallback / standard)")
    speech_text_standard: str | None = Field(None, description="spoken turns: the answer's speech in Standard German "
                                                               "(before any dialect). Send it to /v1/respeak to hear "
                                                               "the same answer in another dialect; null for "
                                                               "reviewed templates (never re-rendered)")
    visual: VisualOffer | None = Field(None, description="a chart or slides is worth drawing next to this answer: "
                                                         "POST /v1/visual makes it. null for most answers, every "
                                                         "template, `visual: off`, or extra_generation down")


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
    name: str = Field("", description="the long name of config/locales.yaml, e.g. 'Bärndütsch (Bern)'")
    language: str
    kind: str


class ConfigInfo(BaseModel):
    locales: list[LocaleInfo]
    default_locale: str
    features: dict[str, bool] = Field(description="which parts of the chain are up right now")
    services: dict[str, str] = Field(description="status per service: ok | degraded | down")
