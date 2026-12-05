"""tts-api: POST /v1/speech/stream (audio relayed as it comes) and POST /v1/speech/timed (PCM + word timings).
Contract: tts-api/docs/API.md. Health is GET /healthz (503 when no provider is enabled)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict

from .base import ServiceClient

# The X-TTS-* headers say which voice spoke and every compromise made; they are relayed to the UI and traced.
TTS_HEADERS = ("x-tts-provider", "x-tts-voice", "x-tts-locale-requested", "x-tts-locale-spoken", "x-tts-fallbacks",
               "x-tts-warnings", "x-request-id")


class TtsRequest(BaseModel):
    """tts-api's SpeechRequest, the fields the orchestrator sets."""

    text: str
    locale: str
    gender: Literal["female", "male", "any"] = "any"
    tone: str = "neutral"  # tts-api validates: neutral warm calm cheerful empathetic serious
    professionalism: str = "standard"  # casual standard professional
    safe_mode: bool = False
    input_variety: Literal["dialect", "standard"] = "standard"
    format: Literal["mp3", "wav"] = "mp3"


class TimedSpeech(BaseModel):
    model_config = ConfigDict(extra="ignore")

    audio_b64: str
    encoding: str = "pcm_s16le"
    sample_rate: int
    duration_ms: int = 0
    words: list[str] | None = None
    wtimes: list[int] | None = None
    wdurations: list[int] | None = None
    wchars: list[list[int]] | None = None


def tts_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {k: headers[k] for k in TTS_HEADERS if k in headers}


class TtsClient(ServiceClient):
    step = "tts"
    health_path = "/healthz"

    async def open_stream(self, request: TtsRequest) -> httpx.Response:
        """Headers received, body not read: the caller relays `aiter_raw()` and must `aclose()` the response."""
        return await self.request("POST", "/v1/speech/stream", json=request.model_dump(mode="json"), stream=True)

    async def timed(self, request: TtsRequest) -> tuple[TimedSpeech, dict[str, str]]:
        response = await self.request("POST", "/v1/speech/timed", json=request.model_dump(mode="json"))
        return self.parse(response, TimedSpeech), tts_headers(response.headers)

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        return {k: body[k] for k in ("providers", "version", "catalog_version") if k in body}
