"""HTTP interface (port 8060). The browser talks only to this service.

    POST   /v1/turn                 one turn; JSON, or Server-Sent Events with `Accept: text/event-stream`
    GET    /health                  every service's /health, checked at the same time
    GET    /v1/config               locales (css_config) and which features are up
    GET    /v1/traces/{trace_id}    the spans of one turn
    DELETE /v1/sessions/{id}        forget a conversation (here and in answer-engine)
    POST   /v1/transcribe           recording -> transcript (Speech-in)          routes/speech.py
    POST   /v1/speech               answer -> audio stream or PCM + word timings  routes/speech.py
    *      /v1/sign/*               sign-api relay (sign-in, compose, vocabulary) routes/sign.py
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Annotated, Any

import httpx
from css_config import locales
from fastapi import Depends, FastAPI, HTTPException, Path, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from .clients import Services
from .clients.base import StepError
from .models import ID_PATTERN, ConfigInfo, HealthReport, LocaleInfo, TurnError, TurnRequest, TurnResult
from .pipeline import Pipeline, new_id
from .routes import sign, speech
from .sessions import SessionHistory
from .settings import Settings
from .trace import TraceRecord, TraceStore
from .voice import VoiceService

log = logging.getLogger("orchestrator")


def create_app(settings: Settings | None = None,
               transports: Mapping[str, httpx.AsyncBaseTransport] | None = None) -> FastAPI:
    """`transports` replaces the network per service (tests: httpx.MockTransport)."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        services = Services.open(settings, transports)
        store = TraceStore(settings.traces_dir, settings.trace_cache_size)
        history = SessionHistory(settings.history_messages, settings.max_sessions, settings.session_ttl_seconds)
        app.state.pipeline = Pipeline(services, store, history, settings)
        app.state.voice = VoiceService(services, store, settings, app.state.pipeline)
        try:
            yield
        finally:
            await store.flush()
            await services.aclose()

    app = FastAPI(title="orchestrator", version="0.1.0", lifespan=lifespan,
                  description="One traced turn: privacy-filter -> guardrails -> answer-engine.")

    def pipeline(request: Request) -> Pipeline:
        return request.app.state.pipeline

    @app.post("/v1/turn", response_model=TurnResult,
              responses={502: {"model": TurnError}, 503: {"model": TurnError}},
              openapi_extra={"requestBody": {"required": True, "content": {
                  "application/json": {"schema": TurnRequest.model_json_schema()}}}})
    async def turn(request: Request, body: Annotated[TurnRequest, Depends(_json_body)]) -> Any:
        body = body.model_copy(update={"trace_id": body.trace_id or new_id(),
                                       "session_id": body.session_id or new_id()})
        if "text/event-stream" in request.headers.get("accept", ""):
            return StreamingResponse(_events(pipeline(request), body), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        try:
            return await pipeline(request).run_turn(body)
        except StepError as exc:
            error = _turn_error(exc, body)
            return JSONResponse(status_code=_status(exc), content={"error": error.model_dump()})
        except Exception:  # a bug: logged here, codes only on the wire (no stack trace reaches the screen)
            log.exception("turn %s failed", body.trace_id)
            return JSONResponse(status_code=500, content={"error": _turn_error(RuntimeError(), body).model_dump()})

    @app.get("/health", response_model=HealthReport)
    async def health(request: Request) -> HealthReport:
        services = await pipeline(request).services.health()
        statuses = {s.status for s in services.values()}
        status = "ok" if statuses == {"ok"} else "down" if statuses == {"down"} else "degraded"
        return HealthReport(status=status, services=services)

    @app.get("/v1/config", response_model=ConfigInfo)
    async def config(request: Request) -> ConfigInfo:
        services = await pipeline(request).services.health()
        up = {name: s.status != "down" for name, s in services.items()}
        return ConfigInfo(
            locales=[LocaleInfo(code=loc.code, id=loc.id, label=loc.label, language=loc.language, kind=loc.kind)
                     for loc in locales.load()],
            default_locale=settings.default_locale,
            features={"text": all(up[n] for n in ("privacy", "guardrails", "answer")),
                      "voice": up.get("speech_in", False), "speech_out": up.get("tts", False),
                      "sign": up.get("sign", False)},
            services={name: s.status for name, s in services.items()})

    @app.get("/v1/traces/{trace_id}", response_model=TraceRecord)
    async def get_trace(request: Request, trace_id: str = Path(..., pattern=ID_PATTERN)) -> TraceRecord:
        record = await pipeline(request).store.get(trace_id)
        if record is None:
            raise HTTPException(status_code=404, detail="unknown trace")
        return record

    @app.delete("/v1/sessions/{session_id}", status_code=204, responses={404: {}, 503: {"model": TurnError}})
    async def forget(request: Request, session_id: str = Path(..., pattern=ID_PATTERN)) -> Response:
        try:
            known = await pipeline(request).forget(session_id)
        except StepError as exc:
            return JSONResponse(status_code=_status(exc), content={"error": {"step": exc.step, "kind": exc.kind}})
        if not known:
            raise HTTPException(status_code=404, detail="unknown or expired session")
        return Response(status_code=204)

    app.include_router(speech.router)
    app.include_router(sign.router)
    return app


async def _json_body(request: Request) -> TurnRequest:
    """The body is read as JSON whatever its Content-Type says (`curl -d '{...}'` sends a form type)."""
    raw = await request.body()
    try:
        return TurnRequest.model_validate_json(raw)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False, include_input=False)) from exc


def _status(exc: StepError) -> int:
    """503: the service is not there (down, slow). 502: it answered, but not with something usable."""
    return 503 if exc.kind in ("unreachable", "timeout", "http_5xx") else 502


def _turn_error(exc: BaseException, body: TurnRequest) -> TurnError:
    step, kind = (exc.step, exc.kind) if isinstance(exc, StepError) else (None, "internal")
    return TurnError(step=step, kind=kind, trace_id=body.trace_id or "", session_id=body.session_id or "")


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _events(pipeline: Pipeline, body: TurnRequest) -> AsyncIterator[str]:
    """`stage` events (privacy, guard, answer) as each step starts, then one `result` or `error`.
    If the client goes away, the turn is cancelled: its downstream calls stop and the trace says `cancelled`."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    ids = {"trace_id": body.trace_id, "session_id": body.session_id}

    async def on_stage(name: str) -> None:
        await queue.put(_sse("stage", {"stage": name, **ids}))

    async def run() -> None:
        try:
            result = await pipeline.run_turn(body, on_stage)
            await queue.put(_sse("result", result.model_dump(mode="json")))
        except StepError as exc:
            await queue.put(_sse("error", _turn_error(exc, body).model_dump()))
        except Exception:
            log.exception("turn %s failed", body.trace_id)
            await queue.put(_sse("error", _turn_error(RuntimeError(), body).model_dump()))
        finally:
            await queue.put(None)

    task = asyncio.create_task(run())
    try:
        while (event := await queue.get()) is not None:
            yield event
    finally:
        if not task.done():
            task.cancel()
