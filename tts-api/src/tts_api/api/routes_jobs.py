"""Async speech jobs: answer first, audio when ready (and frequent answers from the audio cache)."""

from __future__ import annotations

import time
from contextlib import aclosing

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from tts_api.api.deps import client_id, client_id_unmetered, container
from tts_api.api.problems import PROBLEM_RESPONSES
from tts_api.api.routes_speech import _plan_or_audit
from tts_api.audio.encoders import MEDIA_TYPES, encode_file
from tts_api.core.errors import NotFoundError
from tts_api.core.models import SpeechRequest
from tts_api.services.jobs import Audio, Job, cache_key
from tts_api.services.synthesis import SynthesisPlan, Timer, describe

router = APIRouter(prefix="/v1/speech/jobs", tags=["Speech"])


class JobOut(BaseModel):
    id: str
    status: str = Field(..., description="queued | running | done | error")
    cached: bool = Field(False, description="The audio came from the cache (no synthesis)")
    audio_url: str | None = Field(None, description="GET it when status is done")
    error: str | None = None


def _out(job: Job) -> JobOut:
    return JobOut(id=job.id, status=job.status, cached=job.cached, error=job.error,
                  audio_url=f"/v1/speech/jobs/{job.id}/audio" if job.status == "done" else None)


async def _run(c, job: Job, plan: SynthesisPlan, request_id: str, client: str) -> None:
    timer, job.status, n = Timer(), "running", 0
    status, error = "ok", None
    try:
        plan, pcm = await c.synthesis.open_stream(plan)
        async with aclosing(pcm):
            data = await encode_file(pcm, plan.request.format, plan.provider.sample_rate)
        n = len(data)
        c.audio_cache.put(job.key, Audio(data, MEDIA_TYPES[plan.request.format], plan.headers))
        job.status, job.media_type, job.headers = "done", MEDIA_TYPES[plan.request.format], plan.headers
    except Exception as e:  # noqa: BLE001 - reported on the job and in the audit log
        status, error = "error", describe(e)
        job.status, job.error = "error", error
    finally:
        job.finished = time.time()
        r = plan.resolution
        c.audit.record(text=plan.job.text, request_id=request_id, client=client, mode="job", status=status,
                       locale_requested=r.requested_locale, locale_spoken=r.spoken_locale,
                       provider=plan.provider.name, voice=r.voice.id, voice_licence=r.voice.licence,
                       gender=plan.request.gender.value, tone=plan.request.tone.value,
                       professionalism=plan.request.professionalism.value, format=plan.request.format.value,
                       chars=len(plan.job.text), bytes=n, duration_ms=timer.ms, fallbacks=r.fallbacks or None,
                       warnings=len(plan.warnings) or None, error=error)


@router.post("", status_code=202, response_model=JobOut, responses=PROBLEM_RESPONSES,
             summary="Start speech in the background",
             description="Returns at once with a job id; poll `GET /v1/speech/jobs/{id}`, then fetch `audio_url`. "
                         "The same text with the same settings is served from the audio cache (`cached: true`, "
                         "status `done` immediately). Invalid requests fail here, before a job exists.")
async def start_job(body: SpeechRequest, request: Request, background: BackgroundTasks,
                    _: str = Depends(client_id), c=Depends(container)) -> JSONResponse:
    key = cache_key(body)
    job = c.jobs.new(key)
    if (hit := c.audio_cache.get(key)) is not None:
        job.status, job.cached, job.media_type, job.headers = "done", True, hit.media_type, hit.headers
        job.finished = time.time()
    else:
        plan = _plan_or_audit(request, c, body, "job", Timer())
        background.add_task(_run, c, job, plan, request.state.request_id, request.state.client_id)
    return JSONResponse(_out(job).model_dump(), status_code=202,
                        headers={"Location": f"/v1/speech/jobs/{job.id}"})


@router.get("/{job_id}", response_model=JobOut, responses=PROBLEM_RESPONSES, summary="Status of a speech job")
async def job_status(job_id: str, _: str = Depends(client_id_unmetered), c=Depends(container)) -> JobOut:
    job = c.jobs.get(job_id)
    if job is None:
        raise NotFoundError("Unknown or expired job.")
    return _out(job)


@router.get("/{job_id}/audio", response_class=Response, responses=PROBLEM_RESPONSES,
            summary="The audio of a finished job")
async def job_audio(job_id: str, _: str = Depends(client_id_unmetered), c=Depends(container)) -> Response:
    job = c.jobs.get(job_id)
    audio = c.audio_cache.get(job.key) if job and job.status == "done" else None
    if audio is None:
        raise NotFoundError("No audio for this job (unknown, not finished, failed, or evicted from the cache).")
    return Response(audio.data, media_type=audio.media_type, headers=audio.headers)
