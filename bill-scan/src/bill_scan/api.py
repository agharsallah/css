"""HTTP API: the orchestrator's image path (see orchestrator.py for the step mapping to archi-pt2).

POST /v1/bill-scan/read      multipart: image, audio? (recorded instruction), instruction? (typed), locale,
                             session_id?, trace_id?                  -> steps 1-5: ReadResult (show, let edit)
POST /v1/bill-scan/confirm   JSON: scan_id, edits?, instruction?, accept_suggestion?   -> steps 6-11
POST /v1/bill-scan/turn      JSON: session_id, text, locale, dialect?                   -> steps 6-11
GET  /health
"""

from __future__ import annotations

import base64
from functools import lru_cache
from typing import Any

from answer_engine.models import DialectInfo
from apertus_client import ApertusError
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .orchestrator import Orchestrator, ReadResult, TurnResult
from .services import ServiceError

MAX_IMAGE = 15 * 1024 * 1024
MAX_AUDIO = 10 * 1024 * 1024
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/heic", "image/tiff", "application/pdf")

app = FastAPI(title="bill-scan", version="0.2.0")


@lru_cache(maxsize=1)
def orchestrator() -> Orchestrator:
    return Orchestrator.from_settings()


class Confirm(BaseModel):
    scan_id: str = Field(..., max_length=64)
    edits: dict[str, Any] = Field(default_factory=dict, description="field key -> corrected value")
    instruction: str | None = Field(None, max_length=4000, description="the corrected instruction, if edited")
    accept_suggestion: bool = Field(True, description="the suggested franchise was confirmed on screen")
    channel: str = "voice"
    speak: bool = False


class Turn(BaseModel):
    session_id: str = Field(..., max_length=128)
    text: str = Field(..., min_length=1, max_length=4000, description="confirmed transcript or typed text")
    locale: str = "de-CH"
    dialect: DialectInfo | None = None
    channel: str = "voice"
    speak: bool = False


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/v1/bill-scan/read", response_model=ReadResult)
async def read(image: UploadFile = File(...), audio: UploadFile | None = File(None),
               instruction: str | None = Form(None), locale: str = Form("de-CH"),
               session_id: str | None = Form(None), trace_id: str | None = Form(None)) -> ReadResult:
    if image.content_type and image.content_type not in IMAGE_TYPES:
        raise HTTPException(415, f"unsupported image type {image.content_type}")
    data = await image.read()
    if not data or len(data) > MAX_IMAGE:
        raise HTTPException(413, "empty image or larger than 15 MB")
    sound = await audio.read() if audio else None
    if sound and len(sound) > MAX_AUDIO:
        raise HTTPException(413, "audio larger than 10 MB (max 60 s)")
    try:
        return orchestrator().read(data, image.filename or "", locale=locale, instruction=instruction,
                                   audio=sound or None, audio_name=(audio.filename if audio else "") or "audio",
                                   session_id=session_id, trace_id=trace_id)
    except (ApertusError, ServiceError) as exc:  # fail closed: no half-read bill goes on
        raise HTTPException(503, f"unavailable: {type(exc).__name__}") from exc


def _out(result: TurnResult) -> dict:
    out = result.model_dump()
    audio = out["speech"].pop("audio_mp3", None)
    if audio:
        out["speech"]["audio_mp3_base64"] = base64.b64encode(audio).decode()
    return out


@app.post("/v1/bill-scan/confirm")
def confirm(body: Confirm) -> dict:
    try:  # speak is per request: the orchestrator is shared between requests
        return _out(orchestrator().confirm(body.scan_id, edits=body.edits, instruction=body.instruction,
                                           accept_suggestion=body.accept_suggestion, channel=body.channel,
                                           speak=body.speak))
    except KeyError as exc:
        raise HTTPException(404, "scan expired or unknown: read the bill again") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (ApertusError, ServiceError) as exc:  # fail closed
        raise HTTPException(503, f"unavailable: {type(exc).__name__}") from exc


@app.post("/v1/bill-scan/turn")
def turn(body: Turn) -> dict:
    if not body.text.strip():
        raise HTTPException(422, "empty text")
    try:
        return _out(orchestrator().turn(body.session_id, body.text, locale=body.locale, dialect=body.dialect,
                                        channel=body.channel, speak=body.speak))
    except (ApertusError, ServiceError) as exc:  # fail closed
        raise HTTPException(503, f"unavailable: {type(exc).__name__}") from exc
