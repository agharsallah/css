"""Health: every service's health endpoint (GET only, all at once, short timeouts) every `health_poll_s`, plus the
orchestrator's /health for its circuit breakers. Keeps a short history per service (status, ms) and publishes a
`health` event when a status or breaker state changes. "Up since" is what the dashboard observed (the services do
not report their uptime).
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any

import httpx
from fastapi import APIRouter

from .base import Context, Source

# detail fields worth showing per service (health bodies hold no secrets; this keeps the payload small)
_SKIP = {"status"}


class HealthSource(Source):
    name = "health"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.poll_s = ctx.settings.health_poll_s
        self.specs = ctx.settings.service_specs()
        self.current: dict[str, dict[str, Any]] = {}
        self.history: dict[str, deque[tuple[float, str, int | None]]] = {
            n: deque(maxlen=ctx.settings.health_history) for n in self.specs}
        self.up_since: dict[str, float | None] = {}
        self.breakers: dict[str, dict[str, Any]] = {}
        self.breaker_opens: dict[str, int] = {}
        self.overall: str = "unknown"
        self.checked_at: float | None = None

    async def probe(self, name: str) -> dict[str, Any]:
        spec = self.specs[name]
        t0 = time.perf_counter()
        try:
            resp = await self.ctx.http.get(spec.url + spec.health_path, timeout=self.ctx.settings.health_timeout_s)
            ms = int((time.perf_counter() - t0) * 1000)
            body: Any = None
            if "json" in resp.headers.get("content-type", ""):
                try:
                    body = resp.json()
                except ValueError:
                    body = None
            if resp.status_code >= 400:
                return {"status": "down", "ms": ms, "http": resp.status_code, "detail": {}}
            detail = {k: v for k, v in body.items() if k not in _SKIP} if isinstance(body, dict) else {}
            reported = body.get("status") if isinstance(body, dict) else None
            status = "ok" if reported in (None, "ok", "healthy", "up") else "degraded" if reported in (
                "degraded", "loading", "starting") else "down" if reported in ("down", "error") else "ok"
            return {"status": status, "ms": ms, "http": resp.status_code, "detail": detail}
        except httpx.TimeoutException:
            return {"status": "down", "ms": int((time.perf_counter() - t0) * 1000), "error": "timeout", "detail": {}}
        except httpx.HTTPError as exc:
            return {"status": "down", "ms": None, "error": type(exc).__name__, "detail": {}}

    async def refresh(self) -> None:
        names = list(self.specs)
        results = await asyncio.gather(*(self.probe(n) for n in names))
        now = time.time()
        changed = []
        for name, res in zip(names, results, strict=True):
            prev = self.current.get(name, {}).get("status")
            if res["status"] == "ok":
                self.up_since[name] = self.up_since.get(name) or now
            else:
                self.up_since[name] = None
            self.history[name].append((now, res["status"], res.get("ms")))
            self.current[name] = res
            if prev != res["status"]:
                changed.append(name)
        # the orchestrator's view: breakers per service
        orch = self.current.get("orchestrator", {}).get("detail", {})
        services = orch.get("services") if isinstance(orch, dict) else None
        if isinstance(services, dict):
            for svc, h in services.items():
                br = h.get("breaker") if isinstance(h, dict) else None
                if not isinstance(br, dict):
                    continue
                before = self.breakers.get(svc, {}).get("state")
                if br.get("state") == "open" and before != "open":
                    self.breaker_opens[svc] = self.breaker_opens.get(svc, 0) + 1
                if before != br.get("state"):
                    changed.append(f"breaker:{svc}")
                self.breakers[svc] = br
        statuses = [r["status"] for n, r in self.current.items() if n not in ("web", "mcp")]  # entrances
        self.overall = "ok" if all(s == "ok" for s in statuses) else "down" if all(
            s == "down" for s in statuses) else "degraded"
        self.checked_at = now
        if changed and self.last_refresh is not None:
            self.ctx.hub.publish("health", self.snapshot())

    def snapshot(self) -> dict[str, Any]:
        """The current state; every time in epoch milliseconds, like the rest of the API."""
        def ms(t: float | None) -> int | None:
            return int(t * 1000) if t else None

        out = {}
        for name, spec in self.specs.items():
            cur = self.current.get(name, {"status": "unknown", "detail": {}})
            out[name] = {**cur, "label": spec.label or name, "url": spec.url, "port": spec.port, "role": spec.role,
                         "health_path": spec.health_path, "up_since": ms(self.up_since.get(name)),
                         "breaker": self.breakers.get(name), "breaker_opens": self.breaker_opens.get(name, 0),
                         "history": [{"t": ms(t), "status": s, "ms": took}
                                     for t, s, took in self.history.get(name, [])]}
        return {"status": self.overall, "checked_at": ms(self.checked_at), "services": out}

    def info(self) -> dict[str, Any]:
        return {"services": len(self.specs), "status": self.overall}

    def routes(self, router: APIRouter) -> None:
        router.get("")(self.get)

    async def get(self) -> dict[str, Any]:
        return self.snapshot()
