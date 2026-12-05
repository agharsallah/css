"""The FastAPI app: every registered source under /api/<name>, the live stream, and (when built) the web app."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .hub import Hub, stream
from .settings import Settings
from .sources import SOURCES, Context

WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or Settings()
    hub = Hub()
    http = httpx.AsyncClient(transport=transport, follow_redirects=False,
                             headers={"user-agent": f"devdash/{__version__}"})
    ctx = Context(settings=settings, hub=hub, http=http)
    for cls in SOURCES:
        ctx.sources[cls.name] = cls(ctx)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        for src in ctx.sources.values():
            await src.start(settings.background)
        yield
        for src in ctx.sources.values():
            await src.stop()
        await http.aclose()

    app = FastAPI(title="devdash", version=__version__, lifespan=lifespan,
                  description="Read-only developer dashboard of the voicebot: traces, evals, logs, health, config.")
    app.state.ctx = ctx

    for src in ctx.sources.values():
        router = APIRouter(prefix=f"/api/{src.name}", tags=[src.name])
        src.routes(router)
        app.include_router(router)

    @app.get("/api/sources", tags=["meta"])
    async def sources() -> dict[str, Any]:
        return {"sources": [s.status() for s in ctx.sources.values()], "subscribers": hub.subscribers,
                "published": hub.published}

    @app.get("/api/meta", tags=["meta"])
    async def meta() -> dict[str, Any]:
        return {"version": __version__, "now_ms": int(time.time() * 1000), "repo_root": str(settings.repo_root),
                "sources": list(ctx.sources), "cost_per_1k_tokens": settings.cost_per_1k_tokens}

    @app.get("/api/stream", tags=["meta"])
    async def live(request: Request, topics: str = Query("trace,health,log,eval",
                                                         description="comma-separated: trace, health, log, eval")):
        wanted = frozenset(t for t in topics.split(",") if t)
        hello = {"now_ms": int(time.time() * 1000), "topics": sorted(wanted)}
        return StreamingResponse(stream(hub, wanted, request.is_disconnected, hello),
                                 media_type="text/event-stream",
                                 headers={"cache-control": "no-cache", "x-accel-buffering": "no"})

    if WEB_DIST.is_dir():  # `pnpm build` output: one origin, no proxy needed
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            if path == "api" or path.startswith("api/"):  # an unknown API path is a 404, never the page
                raise HTTPException(404, "not found")
            target = (WEB_DIST / path).resolve()
            if path and target.is_file() and WEB_DIST in target.parents:
                return FileResponse(target)
            return FileResponse(WEB_DIST / "index.html")

    return app
