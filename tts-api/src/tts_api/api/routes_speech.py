"""Speech endpoints: stream (low latency) and download (complete file)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, StreamingResponse

from tts_api.api.deps import client_id, container
from tts_api.api.problems import PROBLEM_RESPONSES
from tts_api.audio.encoders import MEDIA_TYPES, encode_file, encode_stream
from tts_api.core.errors import TTSError
from tts_api.core.models import SpeechRequest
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
