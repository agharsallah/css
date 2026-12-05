"""HTTP interface (FastAPI): the contract endpoints, API-key check, problem+json errors and request timing.

Privacy: queries are masked transcripts but still personal-ish; they are never logged at INFO (only lengths and
timings).
"""

from __future__ import annotations

import hmac
import logging
import re
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from ..application.container import Container
from ..application.documents import DocumentNotFound, SectionNotFound
from ..domain.models import DocumentResponse, Health, SearchRequest, SearchResponse, normalize_lang
from ..domain.ports import StoreUnavailable
from ..settings import Settings
from .tools import tool_schemas

log = logging.getLogger("knowledge_api.http")
PROBLEM = "application/problem+json"


def problem(status: int, title: str, detail: str | None = None, *, type_: str = "about:blank",
            instance: str | None = None, **extra: Any) -> JSONResponse:
    """An RFC 9457 problem+json response."""
    body = {"type": type_, "title": title, "status": status}
    if detail:
        body["detail"] = detail
    if instance:
        body["instance"] = instance
    body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM)


def create_app(settings: Settings | None = None, *, container: Container | None = None,
               container_factory: Callable[[Settings], Container] | None = None) -> FastAPI:
    """Build the app. Tests pass a ready ``container`` (fakes); the server builds one at startup (models are loaded
    and warmed up before the first request)."""
    from ..settings import get_settings

    settings = settings or (container.settings if container else get_settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "container", None) is None:
            from ..application.container import build

            app.state.container = (container_factory or build)(settings)
            for w in app.state.container.startup_warnings:
                log.warning("startup: %s", w)
        yield
        app.state.container.close()

    app = FastAPI(title="knowledge-api", version=__version__, lifespan=lifespan,
                  description="Retrieval tool for the CSS voicebot: hybrid search over the BAG and css.ch corpus. "
                              "See docs/API.md.")
    app.state.container = container

    if settings.cors_origins.strip():
        app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                           allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-API-Key"])

    @app.middleware("http")
    async def auth_and_timing(request: Request, call_next):
        t = time.perf_counter()
        request.state.trace_id = trace_id_of(request.headers.get("x-trace-id"))
        if settings.api_key and request.url.path.startswith("/v1/"):
            given = request.headers.get("x-api-key", "")
            if not hmac.compare_digest(given.encode(), settings.api_key.encode()):
                return problem(401, "Unauthorized", "missing or wrong X-API-Key header", instance=request.url.path)
        response = await call_next(request)
        ms = (time.perf_counter() - t) * 1000
        response.headers["Server-Timing"] = f"app;dur={ms:.1f}"
        response.headers["X-Response-Time-Ms"] = f"{ms:.0f}"
        trace = getattr(request.state, "trace_id", None)  # the search body's trace_id may have set it
        if trace:
            response.headers["X-Trace-Id"] = trace
        log.info("%s %s %d %.0fms trace=%s", request.method, request.url.path, response.status_code, ms,
                 trace or "-")
        return response

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError):
        errors = [{"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
        return problem(422, "Invalid request", "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}"
                                                         for e in errors), instance=request.url.path, errors=errors)

    @app.exception_handler(StoreUnavailable)
    async def _unavailable(request: Request, exc: StoreUnavailable):
        log.error("store unavailable: %s", exc)
        return problem(503, "Knowledge store unavailable", "the corpus database cannot be reached; retry later",
                       instance=request.url.path)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        return problem(exc.status_code, _title(exc.status_code), str(exc.detail) if exc.detail else None,
                       instance=request.url.path)

    @app.exception_handler(Exception)
    async def _crash(request: Request, exc: Exception):
        log.exception("unhandled error on %s", request.url.path)
        return problem(500, "Internal error", exc.__class__.__name__, instance=request.url.path)

    def c(request: Request) -> Container:
        return request.app.state.container

    @app.post("/v1/search", response_model=SearchResponse, response_model_exclude_none=False,
              summary="Find the most relevant passages for a question")
    def search(body: SearchRequest, request: Request) -> SearchResponse:
        cont = c(request)
        trace = body.trace_id or request.state.trace_id
        request.state.trace_id = trace
        resp = cont.search.search(body)
        if cont.startup_warnings:
            resp.warnings = list(dict.fromkeys(resp.warnings + cont.startup_warnings))
        resp.trace_id = trace
        # counts and timings only: the query is a masked transcript, still never logged
        log.info("search trace=%s lang=%s results=%d chars=%d took_ms=%d", trace or "-", resp.lang,
                 len(resp.results), resp.total_chars, resp.took_ms)
        return resp

    @app.get("/v1/documents/{content_id:path}", response_model=DocumentResponse,
             summary="Read a page (or one section) found by search")
    def document(content_id: str, request: Request, lang: Annotated[str | None, Query()] = None,
                 section: Annotated[str | None, Query(max_length=500)] = None,
                 max_chars: Annotated[int, Query(ge=500, le=20000)] = 6000) -> DocumentResponse | JSONResponse:
        try:
            lang_n = normalize_lang(lang)
        except ValueError as e:
            return problem(422, "Invalid request", str(e), instance=request.url.path)
        try:
            return c(request).documents.read(content_id, lang=lang_n, section=section, max_chars=max_chars)
        except DocumentNotFound:
            return problem(404, "Not found", f"no document {content_id!r}", instance=request.url.path)
        except SectionNotFound:
            return problem(404, "Section not found", f"no section {section!r} in {content_id!r}",
                           instance=request.url.path)

    @app.get("/v1/tools", summary="OpenAI-format tool schemas (search, read_document)")
    def tools() -> list[dict]:
        return tool_schemas()

    @app.get("/health", response_model=Health, summary="Liveness and dependencies")
    def health(request: Request) -> Health:
        cont = c(request)
        pg = cont.store.healthy()
        qd = bool(cont.semantic and cont.semantic.healthy())
        emb = cont.embedder.model_name if cont.embedder else "none"
        ok = pg and qd and cont.embedder is not None
        return Health(status="ok" if ok else "degraded", postgres=pg, qdrant=qd, embedder=emb,
                      reranker=cont.reranker.name if cont.reranker else None, version=__version__)

    return app


_TRACE_ID = re.compile(r"^[A-Za-z0-9._:\-]{1,128}$")


def trace_id_of(value: str | None) -> str | None:
    """A caller's trace id (X-Trace-Id), if it is a plain id: anything else is ignored, never logged."""
    return value if value and _TRACE_ID.match(value) else None


def _title(status: int) -> str:
    from http import HTTPStatus

    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"
