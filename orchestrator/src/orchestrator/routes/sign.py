"""/v1/sign/* -> sign-api: the endpoints the voicebot's sign panel needs, nothing else (no sample editing).

    POST /v1/sign/sign-in      -> POST /v1/sign-in      landmark frames -> signs -> German sentence
    POST /v1/sign/compose      -> POST /v1/compose      glosses picked one by one -> German sentence
    GET  /v1/sign/vocabulary   -> GET  /v1/vocabulary   the signs it knows
    GET  /v1/sign/health       -> GET  /health

`/v1/sign/v1/sign-in` works too, so the sign frontend's `SignApi` (which calls `<base>/v1/sign-in`) runs unchanged
with its base URL set to `/api/v1/sign`. Bodies and sign-api's answers (4xx included: the sign UI shows their
`detail`) pass through as they are; sign-api down or failing: 503 `service_unavailable`. Landmarks are never logged.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from ..clients.base import StepError
from ..voice import VoiceError, VoiceErrorBody
from .common import voice_error

router = APIRouter(tags=["sign"])
ROUTES = {("POST", "sign-in"): "/v1/sign-in", ("POST", "compose"): "/v1/compose",
          ("GET", "vocabulary"): "/v1/vocabulary", ("GET", "health"): "/health"}


@router.api_route("/v1/sign/{tail:path}", methods=["GET", "POST"],
                  summary="sign-api relay: sign-in, compose, vocabulary, health",
                  responses={404: {}, 413: {}, 503: {"model": VoiceErrorBody, "description": "service_unavailable"}})
async def sign(request: Request, tail: str) -> Any:
    target = ROUTES.get((request.method, tail.strip("/").removeprefix("v1/")))
    if target is None:
        raise HTTPException(status_code=404, detail="not a sign endpoint of the voicebot")
    services, settings = request.app.state.pipeline.services, request.app.state.pipeline.settings
    body = await request.body() if request.method == "POST" else None
    if body is not None and len(body) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="body too large")
    try:
        upstream = await services.sign.forward(request.method, target, body=body, params=request.query_params,
                                               content_type=request.headers.get("content-type"))
    except StepError as exc:
        return voice_error(VoiceError("service_unavailable", exc.step, exc.kind, exc.status))
    return Response(upstream.content, status_code=upstream.status_code,
                    media_type=upstream.headers.get("content-type"))
