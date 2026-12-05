"""Speech endpoints: stream (low latency), download (complete file) and timed (PCM + word timings)."""

import asyncio
import base64
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from tts_api.api.deps import client_id, container
from tts_api.api.problems import PROBLEM_RESPONSES
from tts_api.audio.encoders import MEDIA_TYPES, encode_file, encode_stream
from tts_api.core.errors import TTSError
from tts_api.core.models import SpeechRequest, TimedSpeechOut
from tts_api.services.synthesis import SynthesisPlan, Timer, describe

router = APIRouter(prefix="/v1/speech", tags=["Speech"])

_STR = {"schema": {"type": "string"}}
_BINARY = {"schema": {"type": "string", "format": "binary"}}
AUDIO_RESPONSE = {
    200: {
        "description": "Audio. Response headers say which voice/provider was used and any fallback or warning.",
        "content": {"audio/mpeg": _BINARY, "audio/wav": _BINARY},
        "headers": {
            "X-Request-ID": {"description": "Correlation id (also in the audit log)", **_STR},
            "X-TTS-Provider": {"description": "elevenlabs | piper", **_STR},
            "X-TTS-Voice": {"description": "Catalog voice id used", **_STR},
            "X-TTS-Locale-Requested": {"description": "Locale from the request", **_STR},
            "X-TTS-Locale-Spoken": {"description": "Locale actually spoken (differs with safe_mode)", **_STR},
            "X-TTS-Fallbacks": {"description": "Compromises made, e.g. gender:female->male; provider_failed:x", **_STR},
            "X-TTS-Warnings": {"description": "Non-blocking quality/safety warnings", **_STR},
            "Content-Disposition": {"description": "Download endpoint only: attachment; filename=...", **_STR},
        },
    },
    **PROBLEM_RESPONSES,
}


def _audit(request: Request, plan: SynthesisPlan, mode: str, status: str, timer: Timer, nbytes: int, error=None):
    r = plan.resolution
    request.app.state.container.audit.record(
        text=plan.job.text,
        request_id=request.state.request_id, client=request.state.client_id, mode=mode, status=status,
        locale_requested=r.requested_locale, locale_spoken=r.spoken_locale, provider=plan.provider.name,
        voice=r.voice.id, voice_licence=r.voice.licence, gain_db=plan.gain_db or None, gender=plan.request.gender.value,
        tone=plan.request.tone.value, professionalism=plan.request.professionalism.value,
        format=plan.request.format.value, chars=len(plan.job.text), bytes=nbytes, duration_ms=timer.ms,
        fallbacks=r.fallbacks or None, warnings=len(plan.warnings) or None, error=error,
    )


def _plan_or_audit(request: Request, c, body: SpeechRequest, mode: str, timer: Timer) -> SynthesisPlan:
    """Plan the request; rejected requests (bad locale, no voice, bad text) are audited too."""
    try:
        return c.synthesis.plan(body)
    except TTSError as e:
        c.audit.record(
            request_id=request.state.request_id, client=request.state.client_id, mode=mode, status="rejected",
            locale_requested=body.locale, provider=body.provider.value, gender=body.gender.value,
            tone=body.tone.value, professionalism=body.professionalism.value, format=body.format.value,
            chars=len(body.text), duration_ms=timer.ms, error=f"{e.type}: {describe(e)}",
        )
        raise


@router.post(
    "/stream",
    summary="Stream speech (low latency)",
    description="Starts sending audio as soon as the first chunk is synthesized (chunked transfer). Use for live "
    "playback in the voicebot. Errors before the first chunk return problem+json (after trying the next provider "
    "when `provider=auto`); an error after streaming started ends the stream early and is audited.",
    responses=AUDIO_RESPONSE,
    response_class=StreamingResponse,
)
async def stream_speech(body: SpeechRequest, request: Request, _: str = Depends(client_id), c=Depends(container)):
    timer = Timer()
    plan = _plan_or_audit(request, c, body, "stream", timer)
    try:
        plan, pcm = await c.synthesis.open_stream(plan)
    except Exception as e:
        _audit(request, plan, "stream", "error", timer, 0, describe(e))
        raise

    async def audited() -> AsyncIterator[bytes]:
        n, status, error = 0, "ok", None
        try:
            async with aclosing(pcm), aclosing(encode_stream(pcm, body.format, plan.provider.sample_rate)) as enc:
                async for chunk in enc:
                    n += len(chunk)
                    yield chunk
        except (asyncio.CancelledError, GeneratorExit):  # client went away mid-stream
            status = "aborted"
            raise
        except Exception as e:  # stream already started: the status code can no longer change
            status, error = "error", describe(e)
            raise
        finally:
            _audit(request, plan, "stream", status, timer, n, error)

    return StreamingResponse(audited(), media_type=MEDIA_TYPES[body.format], headers=plan.headers)


@router.post(
    "",
    summary="Download speech (complete file)",
    description="Synthesizes the whole text, then returns it as a file download "
    "(`Content-Disposition: attachment`). WAV files carry an exact length header.",
    responses=AUDIO_RESPONSE,
    response_class=Response,
)
async def download_speech(body: SpeechRequest, request: Request, _: str = Depends(client_id), c=Depends(container)):
    timer = Timer()
    plan = _plan_or_audit(request, c, body, "download", timer)
    try:
        plan, pcm = await c.synthesis.open_stream(plan)
        async with aclosing(pcm):
            data = await encode_file(pcm, body.format, plan.provider.sample_rate)
    except (asyncio.CancelledError, GeneratorExit):
        _audit(request, plan, "download", "aborted", timer, 0)
        raise
    except Exception as e:
        _audit(request, plan, "download", "error", timer, 0, describe(e))
        raise
    _audit(request, plan, "download", "ok", timer, len(data))
    filename = f"tts-{plan.resolution.spoken_locale}-{request.state.request_id[:8]}.{body.format.value}"
    headers = {**plan.headers, "Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(data, media_type=MEDIA_TYPES[body.format], headers=headers)


TIMED_RESPONSE = {
    200: {
        "description": "PCM audio (base64) with word timings. Same X-TTS-* headers as the audio endpoints.",
        "headers": {k: v for k, v in AUDIO_RESPONSE[200]["headers"].items() if k != "Content-Disposition"},
    },
    **PROBLEM_RESPONSES,
}


@router.post(
    "/timed",
    summary="Speech with word timings (for lip sync)",
    description="Synthesizes the whole text and returns JSON: 16-bit mono PCM as base64, its sample rate, and the "
    "start and length of every word (ElevenLabs character timings grouped into words). Providers without timings "
    "(Piper) return `words: null`. `format` is ignored (always PCM). Voice choice, failover, loudness correction, "
    "`X-TTS-*` headers and the audit record are the same as for the other speech endpoints (audit mode `timed`).",
    response_model=TimedSpeechOut,
    responses=TIMED_RESPONSE,
)
async def timed_speech(body: SpeechRequest, request: Request, _: str = Depends(client_id), c=Depends(container)):
    timer = Timer()
    plan = _plan_or_audit(request, c, body, "timed", timer)
    try:
        plan, speech = await c.synthesis.synthesize_timed(plan)
    except (asyncio.CancelledError, GeneratorExit):
        _audit(request, plan, "timed", "aborted", timer, 0)
        raise
    except Exception as e:
        _audit(request, plan, "timed", "error", timer, 0, describe(e))
        raise
    _audit(request, plan, "timed", "ok", timer, len(speech.pcm))
    t = speech.timings
    out = TimedSpeechOut(
        audio_b64=base64.b64encode(speech.pcm).decode("ascii"), sample_rate=speech.sample_rate,
        duration_ms=round(len(speech.pcm) / 2 / speech.sample_rate * 1000),
        words=t.words if t else None, wtimes=t.wtimes if t else None, wdurations=t.wdurations if t else None,
        wchars=t.wchars if t else None,
    )
    return JSONResponse(out.model_dump(), headers=plan.headers)
