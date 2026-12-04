"""Speech-in and Speech-out: the voice modules are services, called over HTTP as the orchestrator does.

- Speech-in (detection-transcription, POST /v1/speech-in): the recorded instruction that comes with the photo
  -> Standard German text, locale, dialect. URL: SPEECH_IN_URL (default http://127.0.0.1:8001).
- Speech-out (tts-api, POST /v1/speech): the answer's speech text -> audio in the user's locale or dialect.
  URL: TTS_API_URL (default http://127.0.0.1:8000), key: TTS_API_KEY if the tts-api has auth on.
Both are optional: without them the instruction is typed and the answer is text only.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx

SPEECH_IN_URL = os.environ.get("SPEECH_IN_URL", "http://127.0.0.1:8001").rstrip("/")
TTS_API_URL = os.environ.get("TTS_API_URL", "http://127.0.0.1:8000").rstrip("/")


class ServiceError(RuntimeError):
    pass


@dataclass
class Heard:
    text: str
    language: str
    locale: str
    dialect_locale: str | None
    dialect_confidence: float | None
    needs_confirmation: bool


def transcribe(audio: bytes, filename: str = "instruction.webm", *, hint: str | None = None,
               trace_id: str | None = None, timeout: float = 90) -> Heard:
    data = {k: v for k, v in (("lang", hint), ("trace_id", trace_id)) if v}
    try:
        r = httpx.post(f"{SPEECH_IN_URL}/v1/speech-in", files={"audio": (filename, audio)}, data=data,
                       timeout=timeout)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise ServiceError(f"Speech-in unavailable: {type(exc).__name__}") from exc
    j = r.json()
    dialect = j.get("dialect") or {}
    return Heard(text=j.get("text", ""), language=j.get("language", "de"), locale=j.get("locale") or "de-CH",
                 dialect_locale=dialect.get("locale"), dialect_confidence=dialect.get("confidence"),
                 needs_confirmation=bool(j.get("needs_confirmation")))


def speak(text: str, locale: str, *, fmt: str = "mp3", timeout: float = 60) -> bytes:
    headers = {"X-API-Key": os.environ["TTS_API_KEY"]} if os.environ.get("TTS_API_KEY") else {}
    try:
        r = httpx.post(f"{TTS_API_URL}/v1/speech", json={"text": text, "locale": locale, "format": fmt},
                       headers=headers, timeout=timeout)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise ServiceError(f"Speech-out unavailable: {type(exc).__name__}") from exc
    return r.content
