"""Speech-in: POST /v1/speech-in (contract: detection-transcription/src/server.py).

The recording goes as a raw body (its own Content-Type, e.g. audio/webm) with the hints as query parameters, so
the orchestrator relays it without re-encoding a multipart form. Speech-in's answers: 200 the transcript, 400 no
audio / undecodable / shorter than 0.3 s, 413 longer than 60 s, 422 unknown hint, 503 model still loading.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from .base import Content, ServiceClient


class SpeechInDialect(BaseModel):
    model_config = ConfigDict(extra="allow")

    locale: str
    label: str = ""
    id: str = ""
    confidence: float = 0.0
    source: str = ""  # picker (the UI's hint) | classifier | text | language | none (gsw: region unknown)
    use_for_voice: bool = False
    confirm: bool = False  # the region was detected, not picked: the UI may ask the caller to confirm it
    classifier: dict[str, Any] | None = None  # what the classifier heard: {locale, confidence, region_validated}
    # what the text dialect ID read: {locale, confidence, region_validated, standard}
    text: dict[str, Any] | None = None
    # region unknown: the best guess {locale, label, id, confidence, source} for the UI to preselect (never the voice)
    suggested: dict[str, Any] | None = None


class SpeechInStt(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = ""
    confidence: float | None = None
    language_confidence: float | None = None
    duration_s: float | None = None


class SpeechInResult(BaseModel):
    """Speech-in's body. Unknown fields are kept and passed on to the UI."""

    model_config = ConfigDict(extra="allow")

    trace_id: str | None = None
    text: str
    language: str
    locale: str
    dialect: SpeechInDialect
    stt: SpeechInStt = SpeechInStt()
    needs_confirmation: bool = True
    words: list[dict[str, Any]] = []
    read_back: dict[str, Any] | None = None
    timings_ms: dict[str, int] = {}  # stt (the engine), dialect (the classifier, run alongside it)


class SpeechInClient(ServiceClient):
    step = "speech_in"

    async def transcribe(self, audio: Content, content_type: str, *, lang: str | None = None,
                         dialect: str | None = None, trace_id: str | None = None) -> SpeechInResult:
        params = {k: v for k, v in (("lang", lang), ("dialect", dialect), ("trace_id", trace_id)) if v}
        response = await self.request("POST", "/v1/speech-in", content=audio, params=params,
                                      headers={"Content-Type": content_type})
        return self.parse(response, SpeechInResult)

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        return {k: body[k] for k in ("model", "stt_backend", "dialect_classifier", "dialect_classifier_validated",
                                     "dialect_regions_validated", "dialect_status", "dialect_text",
                                     "dialect_text_regions_validated") if k in body}
