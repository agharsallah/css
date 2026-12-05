"""The voice endpoints' contract: POST /v1/transcribe, POST /v1/speech (the browser talks only to these)."""

from __future__ import annotations

from typing import Literal

from css_config import locales
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..clients.speech_in import SpeechInResult
from ..models import ID_PATTERN

# Stable codes for a failed voice step. The UI shows the localized text of the code (config/responses.yaml through
# css_config.responses): never an English message, never a stack trace.
VoiceCode = Literal["speech_in_unavailable", "not_understood", "tts_unavailable", "service_unavailable"]
HTTP_STATUS: dict[str, int] = {"speech_in_unavailable": 503, "not_understood": 422, "tts_unavailable": 503,
                               "service_unavailable": 503}
LANGUAGES = ("de", "fr", "it", "en")  # Speech-in's language hints


class VoiceErrorInfo(BaseModel):
    """`{"error": {...}}` of a failed voice call. `kind` says how the step failed (unreachable, timeout, http_4xx,
    http_5xx, bad_response, cancelled, empty_audio, empty_transcript, too_large)."""

    code: VoiceCode
    step: str
    kind: str
    status: int | None = Field(None, description="the service's HTTP status, when it answered")
    trace_id: str | None = None
    session_id: str | None = None


class VoiceErrorBody(BaseModel):
    error: VoiceErrorInfo


class TranscribeHints(BaseModel):
    """Form fields (multipart) or query parameters (raw audio body) of POST /v1/transcribe."""

    lang: str | None = Field(None, description="de | fr | it | en, or any locale spelling (its language is used)")
    dialect: str | None = Field(None, description="the UI's dialect picker: any spelling css_config resolves; "
                                                  "it wins over Speech-in's classifier")
    trace_id: str | None = Field(None, pattern=ID_PATTERN, description="one per turn; generated if missing. Send "
                                                                       "the same one to /v1/turn and /v1/speech")
    session_id: str | None = Field(None, pattern=ID_PATTERN)

    @field_validator("lang")
    @classmethod
    def _language(cls, value: str | None) -> str | None:
        if not value:
            return None
        if value.lower() in LANGUAGES:
            return value.lower()
        if (code := locales.resolve(value)) is None:
            raise ValueError(f"unknown language or locale {value!r}")
        return locales.get(code).language

    @field_validator("dialect")
    @classmethod
    def _dialect(cls, value: str | None) -> str | None:
        if not value:
            return None
        if (code := locales.resolve(value)) is None:
            raise ValueError(f"unknown dialect {value!r}")
        return code


class TranscribeResult(SpeechInResult):
    """Speech-in's body as it came (text, language, locale, dialect, stt, needs_confirmation, words, read_back,
    and any field Speech-in adds) plus the ids of the turn it starts."""

    model_config = ConfigDict(extra="allow")

    trace_id: str
    session_id: str | None = None


class TtsStyle(BaseModel):
    """`TurnResult.style.tts` (from config/responses.yaml for templates, e.g. EMERGENCY: serious, safe_mode)."""

    model_config = ConfigDict(extra="ignore")

    tone: str = "neutral"
    professionalism: str = "standard"
    safe_mode: bool = False


class Style(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tts: TtsStyle = TtsStyle()


class SpeechRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000, description="the answer's `speech_text`")
    locale: str | None = Field(None, description="the answer's `speech_locale_used` (any spelling); missing or "
                                                 "unknown: the default locale")
    style: Style | None = Field(None, description="the answer's `style` (only `style.tts` is used here)")
    trace_id: str | None = Field(None, pattern=ID_PATTERN, description="the turn's trace_id: its record decides "
                                                                       "whether a dialect may be spoken")
    session_id: str | None = Field(None, pattern=ID_PATTERN)
    timed: bool = Field(False, description="true: JSON with PCM and word timings (avatar); false: audio stream")
    gender: Literal["female", "male", "any"] = "any"
    format: Literal["mp3", "wav"] = Field("mp3", description="audio stream format (ignored when timed)")


class TimedSpeechResult(BaseModel):
    """tts-api's /v1/speech/timed body plus which voice spoke. `words: null` when the voice has no timings
    (Piper): spread the words evenly over `duration_ms`."""

    audio_b64: str
    encoding: str = "pcm_s16le"
    sample_rate: int
    duration_ms: int
    words: list[str] | None = None
    wtimes: list[int] | None = None
    wdurations: list[int] | None = None
    wchars: list[list[int]] | None = None
    locale: str = Field(description="the locale actually spoken")
    input_variety: Literal["dialect", "standard"]
    provider: str | None = None
    voice: str | None = None
    trace_id: str
    session_id: str | None = None
