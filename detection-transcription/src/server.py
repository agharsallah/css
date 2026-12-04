"""Speech-in HTTP service: steps 3 and 4 of the archi-pt2 sequence diagram.

  Orchestrator --(3) POST /v1/speech-in  audio (max 60 s)--------------------> Speech-in
  Orchestrator <--(4) 200 {text, language, dialect {tag, confidence}, ...}---- Speech-in

The orchestrator then shows `text` to the user as "Did I understand you correctly?" (step 5)
and sends the confirmed text to Safety-in. whisper-large-v3 is loaded once at start-up.

Request, either form works:
  multipart/form-data   audio=<file>   [lang=de|fr|it|en] [dialect=BS|BE|VS|IS|ZH] [trace_id=...]
  raw body              Content-Type: audio/*   hints as query parameters (?lang=&dialect=&trace_id=)

Errors: 400 no or undecodable audio, 413 longer than 60 s or file too big, 422 unknown hint,
503 model still loading.

Usage:
  python src/server.py            # http://127.0.0.1:8001  (SPEECH_IN_HOST / SPEECH_IN_PORT to change)
                                  # open that URL in a browser for the test page
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from speech_in import (DATA, MAX_AUDIO_S, MODEL_NAME, SAMPLE_RATE, SUPPORTED, SpeechIn,  # noqa: E402
                       load_audio, load_references)
from dialect_id import TAG_LABELS, tag_from_filename  # noqa: E402
import recorder  # noqa: E402

from starlette.applications import Starlette  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import FileResponse, JSONResponse  # noqa: E402
from starlette.routing import Mount, Route  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 60 s of 48 kHz stereo 16-bit wav is ~11 MB
DIALECT_HINTS = {t for t in TAG_LABELS if t != "CH-DE"}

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
        return error(422, f"lang must be one of {sorted(SUPPORTED)}")
    dialect = hints["dialect"].upper() if hints["dialect"] else None
    if dialect and dialect not in DIALECT_HINTS:
        return error(422, f"dialect must be one of {sorted(DIALECT_HINTS)}")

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
        with gpu_lock:
            return speech.process(audio, lang_hint=lang, dialect_hint=dialect, trace_id=hints["trace_id"])

    t0 = time.perf_counter()
    result = await run_in_threadpool(run)
    body = result.to_response()
    log.info("trace=%s lang=%s dialect=%s(%.2f,%s) stt_conf=%.2f %.1fs audio in %.1fs",
             body["trace_id"], body["language"], body["dialect"]["tag"], body["dialect"]["confidence"],
             body["dialect"]["source"], body["stt"]["confidence"], duration, time.perf_counter() - t0)
    return JSONResponse(body)


async def samples(request: Request) -> JSONResponse:
    """The bundled test clips with their expected dialect and reference text, for the test page."""
    refs = load_references()
    out = []
    for wav in sorted(DATA.glob("*.wav")):
        num = int(wav.name[:2]) if wav.name[:2].isdigit() else None
        ref = refs.get(num, {})
        tag = tag_from_filename(wav) or {"fr": "FR", "it": "IT"}.get(ref.get("lang"), "")
        out.append({"file": wav.name, "url": f"/samples/{wav.name}", "dialect": tag,
                    "label": TAG_LABELS.get(tag, tag), "reference": ref.get("ref"), "lang": ref.get("lang")})
    return JSONResponse(out)


async def index(request: Request) -> FileResponse:
    return FileResponse(STATIC / "index.html")


async def health(request: Request) -> JSONResponse:
    speech: SpeechIn | None = state["speech"]
    return JSONResponse({
        "status": "ok" if speech else "loading",
        "model": MODEL_NAME,
        "swiss_german_model": ("Flurin17/nemotron-3.5-transcribe-swiss-german"
                               if speech and speech.remote else MODEL_NAME),
        "dialect_classifier": bool(speech and speech.dialects),
        "dialect_tags": speech.dialects.tags if speech and speech.dialects else [],
        "max_audio_s": MAX_AUDIO_S,
    }, status_code=200 if speech else 503)


@asynccontextmanager
async def lifespan(app):
    log.info("loading %s ...", MODEL_NAME)
    state["speech"] = await run_in_threadpool(SpeechIn)
    log.info("ready")
    yield
    state["speech"] = None


app = Starlette(routes=[
    Route("/v1/speech-in", speech_in, methods=["POST"]),
    Route("/health", health, methods=["GET"]),
    # Test page: pick a test clip, upload or record, see what the orchestrator would get back.
    Route("/", index, methods=["GET"]),
    Route("/v1/samples", samples, methods=["GET"]),
    Mount("/samples", StaticFiles(directory=DATA), name="samples"),
    # Team recordings for fine-tuning (recorder.py); saved under recordings/, never committed.
    Route("/record", recorder.page, methods=["GET"]),
    Route("/v1/recordings/sentences", recorder.list_sentences, methods=["GET"]),
    Route("/v1/recordings/stats", recorder.stats, methods=["GET"]),
    Route("/v1/recordings", recorder.save, methods=["POST"]),
], lifespan=lifespan)


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(app, host=os.environ.get("SPEECH_IN_HOST", "127.0.0.1"),
                port=int(os.environ.get("SPEECH_IN_PORT", "8001")))
