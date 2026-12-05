"""POST /v1/transcribe (recording -> transcript), POST /v1/speech (answer -> audio) and POST /v1/respeak (an answer in
the dialect the caller chose afterwards). See voice/service.py."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from starlette.datastructures import UploadFile

from ..pipeline import new_id
from ..voice import (
    RespeakRequest,
    RespeakResult,
    SpeechRequest,
    TimedSpeechResult,
    TranscribeHints,
    TranscribeResult,
    VoiceError,
    VoiceErrorBody,
    VoiceService,
)
from .common import json_body, validate, voice_error

router = APIRouter(tags=["voice"])
CHUNK = 64 * 1024
HINTS = ("lang", "dialect", "trace_id", "session_id")


def _voice(request: Request) -> VoiceService:
    return request.app.state.voice


async def _file_chunks(upload: UploadFile) -> AsyncIterator[bytes]:
    await upload.seek(0)
    while chunk := await upload.read(CHUNK):
        yield chunk


def _once(stream: AsyncIterator[bytes]) -> Callable[[], AsyncIterator[bytes]]:
    """The request body can be read once: a retry after a refused connection (nothing read yet) gets the same
    stream; after a partial read the client reports it instead of sending half a recording."""
    return lambda: stream


@router.post(
    "/v1/transcribe", response_model=TranscribeResult,
    summary="Recording -> transcript, language and dialect (Speech-in)",
    description="Send the browser's recording (webm/opus from Chrome, mp4/aac from Safari, wav, ...) either as "
    "multipart form field `audio` with the hints as form fields, or as the raw body (Content-Type `audio/*`) with the "
    "hints as query parameters. Hints: `lang`, `dialect` (the UI picker), `trace_id`, `session_id`. The recording is "
    "relayed to Speech-in, never stored or logged. Returns Speech-in's body plus `trace_id`: send that trace_id with "
    "the confirmed text to /v1/turn and with the answer to /v1/speech.",
    responses={413: {"model": VoiceErrorBody}, 422: {"model": VoiceErrorBody, "description": "not_understood"},
               503: {"model": VoiceErrorBody, "description": "speech_in_unavailable"}},
    openapi_extra={"requestBody": {"required": True, "content": {
        "multipart/form-data": {"schema": {"type": "object", "required": ["audio"], "properties": {
            "audio": {"type": "string", "format": "binary"}, **{h: {"type": "string"} for h in HINTS}}}},
        "audio/*": {"schema": {"type": "string", "format": "binary"}}}}})
async def transcribe(request: Request) -> Any:
    voice = _voice(request)
    limit = voice.settings.max_upload_bytes
    declared = int(request.headers.get("content-length") or 0)
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/form-data"):
        async with request.form(max_files=1, max_fields=len(HINTS) + 1) as form:
            hints = validate(TranscribeHints, {k: form.get(k) for k in HINTS if isinstance(form.get(k), str)})
            hints = hints.model_copy(update={"trace_id": hints.trace_id or new_id()})
            upload = form.get("audio")
            if not isinstance(upload, UploadFile):
                return voice_error(VoiceError("not_understood", "speech_in", "empty_audio"), hints.trace_id,
                                   hints.session_id)
            size = upload.size if upload.size is not None else declared
            return await _transcribe(voice, hints, lambda: _file_chunks(upload),
                                     upload.content_type or "application/octet-stream", size, limit)
    hints = validate(TranscribeHints, {k: request.query_params.get(k) for k in HINTS})
    hints = hints.model_copy(update={"trace_id": hints.trace_id or new_id()})
    size = declared if "content-length" in request.headers else None
    return await _transcribe(voice, hints, _once(request.stream()), content_type or "application/octet-stream",
                             size, limit)


async def _transcribe(voice: VoiceService, hints: TranscribeHints, audio: Callable[[], AsyncIterator[bytes]],
                      content_type: str, size: int | None, limit: int) -> Any:
    if size is not None and size > limit:
        return voice_error(VoiceError("not_understood", "speech_in", "too_large"), hints.trace_id, hints.session_id)
    try:
        return await voice.transcribe(audio, content_type, hints, size)
    except VoiceError as exc:
        return voice_error(exc, hints.trace_id, hints.session_id)


@router.post(
    "/v1/speech",
    summary="Answer text -> speech (tts-api), streamed; or PCM with word timings (`timed`)",
    description="Speaks the answer's `speech_text` in its `speech_locale_used` with `style.tts`. A Swiss German "
    "dialect is spoken only when this turn's trace shows the answer was rendered in it; otherwise its safe fallback "
    "(de-CH). Default: the audio is relayed as tts-api produces it (`audio/mpeg` or `audio/wav`, X-TTS-* headers). "
    "`timed: true`: JSON with 16-bit PCM (base64) and word timings for the avatar. tts-api down: 503 "
    "`tts_unavailable` (the turn's text answer stands).",
    responses={200: {"content": {"audio/mpeg": {"schema": {"type": "string", "format": "binary"}},
                                 "audio/wav": {"schema": {"type": "string", "format": "binary"}},
                                 "application/json": {"schema": TimedSpeechResult.model_json_schema()}}},
               503: {"model": VoiceErrorBody, "description": "tts_unavailable"}},
    openapi_extra={"requestBody": {"required": True, "content": {
        "application/json": {"schema": SpeechRequest.model_json_schema()}}}})
async def speech(request: Request, body: Annotated[SpeechRequest, Depends(json_body(SpeechRequest))]) -> Any:
    voice = _voice(request)
    body = body.model_copy(update={"trace_id": body.trace_id or new_id()})
    try:
        if body.timed:
            return await voice.speak_timed(body)
        stream = await voice.open_speech(body)
    except VoiceError as exc:
        return voice_error(exc, body.trace_id, body.session_id)
    return StreamingResponse(stream, media_type=stream.media_type, headers=stream.headers)


@router.post(
    "/v1/respeak", response_model=RespeakResult,
    summary="Speak an answer again in the dialect the caller chose afterwards (answer-engine /v1/dialect)",
    description="The caller corrected the detected dialect after the answer (the UI's dialect widget). Send the "
    "answer's `speech_text_standard` and the chosen `locale`: answer-engine renders it in that dialect with the same "
    "checks as a turn (numbers, terms, negations) and falls back to Standard German when they fail. Then call "
    "/v1/speech with the returned `speech_text`, `speech_locale_used` and `trace_id`. answer-engine down: 503 "
    "`service_unavailable`.",
    responses={503: {"model": VoiceErrorBody, "description": "service_unavailable"}},
    openapi_extra={"requestBody": {"required": True, "content": {
        "application/json": {"schema": RespeakRequest.model_json_schema()}}}})
async def respeak(request: Request, body: Annotated[RespeakRequest, Depends(json_body(RespeakRequest))]) -> Any:
    body = body.model_copy(update={"trace_id": body.trace_id or new_id()})
    try:
        return await _voice(request).respeak(body)
    except VoiceError as exc:
        return voice_error(exc, body.trace_id, body.session_id)
