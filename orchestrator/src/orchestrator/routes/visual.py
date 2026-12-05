"""POST /v1/visual: the chart or slides offered with a turn (TurnResult.visual), drawn by extra_generation. See
visuals.py."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from ..models import VisualAsk, VisualReply
from .common import json_body

router = APIRouter(tags=["visual"])


@router.post(
    "/v1/visual", response_model=VisualReply,
    summary="The chart or slides offered with a turn (extra_generation)",
    description="Call it once the turn's answer is shown, when `TurnResult.visual` is set, with that turn's "
    "`trace_id` and `session_id`. extra_generation draws answer-engine's plan from the answer's own masked text "
    "(1.6-4 s; a repair round adds 2-6 s). Always 200 for an offered visual: `ok: false` and a `reason` when there is "
    "none (the answer stands alone; nothing to show). 404 when no visual was offered for that turn and session. "
    "Validate `visual` before drawing it (renderVisual does).",
    responses={404: {"description": "no visual was offered for this trace_id and session_id (or it expired)"}},
    openapi_extra={"requestBody": {"required": True, "content": {
        "application/json": {"schema": VisualAsk.model_json_schema()}}}})
async def visual(request: Request, body: Annotated[VisualAsk, Depends(json_body(VisualAsk))]) -> VisualReply:
    reply = await request.app.state.pipeline.visuals.make(body)
    if reply is None:
        raise HTTPException(status_code=404, detail="no visual was offered for this turn")
    return reply
