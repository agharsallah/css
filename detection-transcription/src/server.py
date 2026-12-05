"""Speech-in HTTP service: steps 3 and 4 of the archi-pt2 sequence diagram.

  Orchestrator --(3) POST /v1/speech-in  audio (max 60 s)--------------------> Speech-in
  Orchestrator <--(4) 200 {text, language, locale, dialect {locale, label, id, confidence}, ...}

The orchestrator then shows `text` to the user as "Did I understand you correctly?" (step 5)
and sends the confirmed text to Safety-in. whisper-large-v3 is loaded once at start-up, except with
STT_BACKEND=scribe-only: then nothing is loaded and ElevenLabs Scribe does transcription and language ID.

Locale codes are the repo-wide ones from config/locales.yaml (gsw-BS, gsw-BE, gsw-VS, gsw-LU, fr-CH, ...).
Hints accept any spelling that file knows (gsw-LU, LU, innerschweiz, "Innerschweiz-gsw-LU").

Request, either form works:
  multipart/form-data   audio=<file>   [lang=de|fr|it|en|<locale>] [dialect=<locale>] [trace_id=...]
  raw body              Content-Type: audio/*   hints as query parameters (?lang=&dialect=&trace_id=)

Errors: 400 no or undecodable audio, 413 longer than 60 s or file too big, 422 unknown hint,
503 model still loading, or (scribe-only) ElevenLabs down or no ELEVENLABS_API_KEY.

Usage:
  python src/server.py            # http://127.0.0.1:8001  (SPEECH_IN_HOST / SPEECH_IN_PORT to change)
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from speech_in import (  # noqa: E402
    MAX_AUDIO_S,
    SAMPLE_RATE,
    SCRIBE_ONLY,
    SUPPORTED,
    SpeechIn,
    SttUnavailable,
    load_audio,
    stt_backend,
)
from css_config import locales  # noqa: E402
from css_config.locales import resolve  # noqa: E402

from starlette.applications import Starlette  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import JSONResponse  # noqa: E402
from starlette.routing import Route  # noqa: E402

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 60 s of 48 kHz stereo 16-bit wav is ~11 MB

log = logging.getLogger("speech_in")
state: dict = {"speech": None}
gpu_lock = threading.Lock()  # one transcription at a time on the GPU


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def read_request(request: Request) -> tuple[bytes, dict]:
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        form = await request.form(max_part_size=MAX_UPLOAD_BYTES)
        upload = form.get("audio")
        data = await upload.read() if hasattr(upload, "read") else b""
        hints = {k: form.get(k) for k in ("lang", "dialect", "trace_id")}
    else:
        data = await request.body()
        hints = {k: request.query_params.get(k) for k in ("lang", "dialect", "trace_id")}
    return data, {k: (v.strip() if isinstance(v, str) and v.strip() else None) for k, v in hints.items()}


async def speech_in(request: Request) -> JSONResponse:
    speech: SpeechIn | None = state["speech"]
    if speech is None:
        return error(503, "model is still loading")
    if int(request.headers.get("content-length") or 0) > MAX_UPLOAD_BYTES:
        return error(413, f"upload larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")

    data, hints = await read_request(request)
    if not data:
        return error(400, "no audio: send a multipart field 'audio' or a raw audio body")
    if len(data) > MAX_UPLOAD_BYTES:
        return error(413, f"upload larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    lang = hints["lang"].lower() if hints["lang"] else None
    if lang and lang not in SUPPORTED:
        if not (code := resolve(lang)):
            return error(422, f"lang must be one of {sorted(SUPPORTED)} or a locale: {locales.load().codes()}")
        lang = locales.get(code).language
    dialect = resolve(hints["dialect"])
    if hints["dialect"] and not dialect:
        return error(422, f"dialect must be a locale from config/locales.yaml: {locales.load().codes()}")

    try:
        audio = await run_in_threadpool(load_audio, data)
    except Exception as exc:  # PyAV raises several error types for bad input
        return error(400, f"could not decode audio: {exc.__class__.__name__}")
    duration = len(audio) / SAMPLE_RATE
    if duration < 0.3:
        return error(400, "audio is empty or shorter than 0.3 s")
    if duration > MAX_AUDIO_S + 0.5:
        return error(413, f"audio is {duration:.0f} s; the limit is {MAX_AUDIO_S} s")

    def run():
        with gpu_lock if speech.model is not None else nullcontext():  # scribe-only: no local model to share
            return speech.process(audio, lang_hint=lang, dialect_hint=dialect, trace_id=hints["trace_id"])

    t0 = time.perf_counter()
    try:
        result = await run_in_threadpool(run)
    except SttUnavailable as exc:
        log.warning("trace=%s speech-to-text unavailable: %s", hints["trace_id"], exc)
        return error(503, "speech-to-text service unavailable")
    body = result.to_response()
    log.info("trace=%s lang=%s dialect=%s(%.2f,%s) stt_conf=%.2f %.1fs audio in %.1fs",
             body["trace_id"], body["language"], body["locale"], body["dialect"]["confidence"],
             body["dialect"]["source"], body["stt"]["confidence"], duration, time.perf_counter() - t0)
    return JSONResponse(body)


async def health(request: Request) -> JSONResponse:
    speech: SpeechIn | None = state["speech"]
    # scribe-only without a key cannot transcribe at all: not ok
    usable = bool(speech) and (speech.backend != SCRIBE_ONLY or speech.remote is not None)

    def writer(lang: str) -> str:  # which model writes the text (whisper wherever the engine is off or not configured)
        return speech.remote_name if speech.remote and lang in speech.remote_languages else speech.model_name

    return JSONResponse({
        "status": "ok" if usable else "no_stt" if speech else "loading",
        "model": speech.model_name if speech else None,
        "stt_backend": speech.backend if speech else None,  # STT_BACKEND: scribe / scribe-only / whisper / nemotron
        "language_id": speech.language_id_model if speech else None,
        "transcription": {lang: writer(lang) for lang in sorted(SUPPORTED)} if speech else {},
        "swiss_german_model": writer("de") if speech else None,
        # scribe-only: the laptop classifier counts once its encoder is loaded (dialect_status: off | loading |
        # ready | failed); the other backends read whisper-large-v3's encoder, loaded at start-up.
        "dialect_classifier": bool(speech and speech.dialects and (
            speech.backend != SCRIBE_ONLY or speech.dialect_status == "ready")),
        "dialect_classifier_validated": bool(speech and speech.dialects and speech.dialects.validated),
        "dialect_tags": speech.dialects.tags if speech and speech.dialects else [],
        "dialect_regions_validated": speech.dialects.validated_regions if speech and speech.dialects else [],
        "dialect_encoder": speech.dialects.encoder if speech and speech.dialects else None,
        "dialect_status": (speech.dialect_status if speech.backend == SCRIBE_ONLY else
                           "ready" if speech.dialects else "off") if speech else None,
        # the text dialect ID (dialect_text.py): the region from the words of the transcript
        "dialect_text": bool(speech and speech.text_dialects),
        "dialect_text_regions_validated": speech.text_dialects.validated_regions if speech and speech.text_dialects
        else [],
        "max_audio_s": MAX_AUDIO_S,
    }, status_code=200 if usable else 503)


@asynccontextmanager
async def lifespan(app):
    log.info("starting Speech-in, STT_BACKEND=%s ...", stt_backend())
    state["speech"] = await run_in_threadpool(SpeechIn)
    log.info("ready")
    yield
    state["speech"] = None


app = Starlette(routes=[
    Route("/v1/speech-in", speech_in, methods=["POST"]),
    Route("/health", health, methods=["GET"]),
], lifespan=lifespan)


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(app, host=os.environ.get("SPEECH_IN_HOST", "127.0.0.1"),
                port=int(os.environ.get("SPEECH_IN_PORT", "8001")))
