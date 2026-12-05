"""HTTP interface (port 8060). The browser talks only to this service.

    POST   /v1/turn                 one turn; JSON, or Server-Sent Events with `Accept: text/event-stream`
    GET    /health                  every service's /health, checked at the same time
    GET    /v1/config               locales (css_config) and which features are up
    GET    /v1/traces?session_id=   the traces of one conversation, newest first (summaries, from memory)
    GET    /v1/traces/{trace_id}    the spans of one turn
    DELETE /v1/sessions/{id}        forget a conversation (here and in answer-engine)
    POST   /v1/transcribe           recording -> transcript (Speech-in)          routes/speech.py
    POST   /v1/speech               answer -> audio stream or PCM + word timings  routes/speech.py
    POST   /v1/respeak              an answer again, in the dialect chosen after it routes/speech.py
    *      /v1/sign/*               sign-api relay (sign-in, compose, vocabulary) routes/sign.py
    POST   /v1/visual               the chart or slides offered with a turn (extra_generation) routes/visual.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Coroutine, Mapping
from contextlib import asynccontextmanager
from typing import Annotated, Any

import httpx
from css_config import locales
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from .clients import Services
from .clients.base import StepError
from .models import ID_PATTERN, ConfigInfo, HealthReport, LocaleInfo, TurnError, TurnRequest, TurnResult
from .pipeline import Pipeline, new_id
from .resilience import Clock
from .routes import sign, speech, visual
from .sessions import SessionHistory
from .settings import Settings
from .trace import TraceRecord, TraceStore
from .trace_index import MAX_LIMIT, TraceIndex, TraceList
from .voice import VoiceService

log = logging.getLogger("orchestrator")


def create_app(settings: Settings | None = None,
               transports: Mapping[str, httpx.AsyncBaseTransport] | None = None,
               clock: Clock = time.monotonic) -> FastAPI:
    """`transports` replaces the network per service (tests: httpx.MockTransport); `clock` drives the circuit
    breakers and the turn deadline (tests: a fake clock)."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        services = Services.open(settings, transports, clock)
        store = TraceStore(settings.traces_dir, settings.trace_cache_size,
                           TraceIndex(settings.trace_index_sessions), settings.trace_index_days)
        history = SessionHistory(settings.history_messages, settings.max_sessions, settings.session_ttl_seconds)
        app.state.pipeline = Pipeline(services, store, history, settings, clock=clock)
        app.state.voice = VoiceService(services, store, settings, app.state.pipeline)
        try:
            yield
        finally:
            await app.state.pipeline.visuals.aclose()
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
            return StreamingResponse(_events(request, pipeline(request), body), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        try:
            return await _unless_disconnected(request, pipeline(request).run_turn(body))
        except ClientGone:  # nobody is listening: the turn was cancelled and traced, nothing is sent
            return Response(status_code=CLIENT_CLOSED)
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
            locales=[LocaleInfo(code=loc.code, id=loc.id, label=loc.label, name=loc.name, language=loc.language,
                                kind=loc.kind)
                     for loc in locales.load()],
            default_locale=settings.default_locale,
            features={"text": all(up[n] for n in ("privacy", "guardrails", "answer")),
                      "voice": up.get("speech_in", False), "speech_out": up.get("tts", False),
                      "sign": up.get("sign", False), "visual": up.get("visual", False)},
            services={name: s.status for name, s in services.items()})

    @app.get("/v1/traces", response_model=TraceList,
             summary="The traces of one conversation, newest first (summaries; the spans: /v1/traces/{trace_id})")
    async def list_traces(request: Request, session_id: str = Query(..., pattern=ID_PATTERN),
                          limit: int = Query(50, ge=1, le=MAX_LIMIT)) -> TraceList:
        traces = await pipeline(request).store.recent(session_id, limit)
        return TraceList(session_id=session_id, traces=traces)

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
    app.include_router(visual.router)
    return app


async def _json_body(request: Request) -> TurnRequest:
    """The body is read as JSON whatever its Content-Type says (`curl -d '{...}'` sends a form type)."""
    raw = await request.body()
    try:
        return TurnRequest.model_validate_json(raw)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False, include_input=False)) from exc


def _status(exc: StepError) -> int:
    """503: the service is not there (down, slow, its breaker open, out of time). 502: it answered, but not with
    something usable."""
    return 503 if exc.kind in ("unreachable", "timeout", "http_5xx", "circuit_open", "deadline") else 502


class ClientGone(Exception):
    """The client closed the connection before the turn ended."""


CLIENT_CLOSED = 499  # nginx's "client closed request": never seen by the client, it shows in the access log


async def _disconnected(request: Request) -> None:
    """Returns when the client goes away. Called once the request body has been read, so the only message left
    is `http.disconnect` (uvicorn and the TestClient both wait for it)."""
    while (await request.receive())["type"] != "http.disconnect":
        pass


async def _unless_disconnected[T](request: Request, work: Coroutine[Any, Any, T]) -> T:
    """Run `work`; if the client goes away first, cancel it (its downstream httpx calls are cancelled with it,
    its trace says `cancelled`) and raise ClientGone."""
    task = asyncio.ensure_future(work)
    gone = asyncio.ensure_future(_disconnected(request))
    try:
        await asyncio.wait({task, gone}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        if not task.done():  # the client went away, or this handler itself was cancelled
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)  # the trace is written before we return
        gone.cancel()
    if task.cancelled():
        raise ClientGone
    return task.result()


def _turn_error(exc: BaseException, body: TurnRequest) -> TurnError:
    step, kind = (exc.step, exc.kind) if isinstance(exc, StepError) else (None, "internal")
    return TurnError(step=step, kind=kind, trace_id=body.trace_id or "", session_id=body.session_id or "")


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _events(request: Request, pipeline: Pipeline, body: TurnRequest) -> AsyncIterator[str]:
    """`stage` events (privacy, guard, answer) as each step starts, then one `result` or `error`.
    If the client goes away, the turn is cancelled: its downstream calls stop and the trace says `cancelled`.
    The disconnect is watched here, not only by Starlette (which, on ASGI 2.4 servers, notices it only at the next
    write, so a turn waiting on answer-engine would run on to its end)."""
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
    gone = asyncio.create_task(_disconnected(request))
    # the client went away: cancel the turn; run() then ends the stream (its `finally`)
    gone.add_done_callback(lambda g: None if g.cancelled() else task.cancel())
    try:
        while (event := await queue.get()) is not None:
            yield event
    finally:
        gone.cancel()
        if not task.done():
            task.cancel()
