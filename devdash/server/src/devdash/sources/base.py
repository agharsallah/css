"""The source plug-in interface. A source is one file in this folder:

    class MySource(Source):
        name = "mine"                       # its routes live under /api/mine
        poll_s = 5.0                        # refresh() runs this often in the background (0 = never)

        def __init__(self, ctx: Context): super().__init__(ctx); ...
        async def refresh(self) -> None: ...          # read what changed; publish live events with self.ctx.hub
        def routes(self, router: APIRouter) -> None:  # add read-only GET routes
            router.get("/things")(self.things)
        def info(self) -> dict: ...                   # shown on the Config view (files read, errors, counts)

and one line in `sources/__init__.py` (SOURCES). A source may use another through `ctx.source("traces")`.
Rules: read only (never write, delete or move a file; GET requests only), bounded memory, no secret read or shown
(.env files are never opened), text returned as data (the browser renders it as text).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from fastapi import APIRouter

from ..hub import Hub
from ..settings import Settings

log = logging.getLogger("devdash")


@dataclass
class Context:
    settings: Settings
    hub: Hub
    http: httpx.AsyncClient
    sources: dict[str, Source] = field(default_factory=dict)

    def source(self, name: str) -> Any:
        return self.sources.get(name)


class Source:
    name: str = ""
    poll_s: float = 0.0

    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.last_refresh: float | None = None
        self.last_error: str | None = None
        self.refresh_ms: int | None = None
        self._task: asyncio.Task[None] | None = None

    # --- to implement -------------------------------------------------------------------------------------
    async def refresh(self) -> None:
        """Read what changed since the last call (incremental). Called once at start, then every `poll_s`."""

    def routes(self, router: APIRouter) -> None:
        """Add GET routes; they are mounted under /api/<name>."""

    def info(self) -> dict[str, Any]:
        return {}

    # --- lifecycle (the app calls these) --------------------------------------------------------------------
    async def safe_refresh(self) -> None:
        t0 = time.perf_counter()
        try:
            await self.refresh()
            self.last_error = None
        except Exception as exc:  # a broken file or service must not stop the dashboard; it shows on /api/sources
            self.last_error = f"{type(exc).__name__}: {exc}"[:300]
            log.warning("source %s: %s", self.name, self.last_error)
        self.refresh_ms = int((time.perf_counter() - t0) * 1000)
        self.last_refresh = time.time()

    async def start(self, background: bool) -> None:
        await self.safe_refresh()
        if background and self.poll_s > 0:
            self._task = asyncio.create_task(self._loop(), name=f"devdash-{self.name}")

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self.poll_s)
            await self.safe_refresh()

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    def status(self) -> dict[str, Any]:
        return {"name": self.name, "poll_s": self.poll_s, "last_refresh": self.last_refresh,
                "refresh_ms": self.refresh_ms, "error": self.last_error, **self.info()}
