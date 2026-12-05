"""Errors, grouped (Sentry-like): every failure signature seen in the traces (span errors such as
`answer:timeout`, answer-engine's `fail_reason`, a retrieval `KnowledgeError`, fail-closed `checks_failed`) and every
error signature of the logs, with counts over time and example traces or log lines. Reads the `traces` and `logs`
sources; reads no file of its own.
"""

from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter

from ..util import now_ms, parse_time
from .base import Source
from .logs import histogram
from .traces import TraceFilter


class ErrorsSource(Source):
    name = "errors"

    def routes(self, router: APIRouter) -> None:
        router.get("")(self.groups)

    def trace_groups(self, since: str | None, source: str | None) -> list[dict[str, Any]]:
        traces = self.ctx.source("traces")
        if traces is None:
            return []
        groups: dict[tuple[str, str], dict[str, Any]] = {}
        for r in traces.select(TraceFilter(since=since, source=source)):  # newest first
            for sig in r.signatures:
                key = (sig.service, sig.kind)
                g = groups.get(key)
                if g is None:
                    g = groups[key] = {
                        "id": "trace:" + hashlib.sha1(f"{sig.service}:{sig.kind}".encode()).hexdigest()[:12],
                        "origin": "trace", "service": sig.service, "kind": sig.kind,
                        "title": f"{sig.service} {sig.kind}", "count": 0, "first_ms": r.started_ms,
                        "last_ms": r.started_ms, "times": [], "examples": [], "turn_failed": 0,
                        "sources": {}}
                g["count"] += 1
                g["first_ms"] = min(g["first_ms"], r.started_ms)
                g["times"].append(r.started_ms)
                g["turn_failed"] += not r.ok
                g["sources"][r.source] = g["sources"].get(r.source, 0) + 1
                if len(g["examples"]) < 5:
                    g["examples"].append({"trace_id": r.trace_id, "started_ms": r.started_ms, "label": r.label,
                                          "template": r.template, "session_id": r.session_id})
        return list(groups.values())

    async def groups(self, since: str | None = None, source: str | None = None,
                     origin: str | None = None) -> dict[str, Any]:
        out: list[dict[str, Any]] = []
        if origin in (None, "", "trace"):
            out += self.trace_groups(since, source)
        logs = self.ctx.source("logs")
        if logs is not None and origin in (None, "", "log"):
            out += logs.error_groups(since)
        times = [t for g in out for t in g["times"]]
        lo = parse_time(since) or (min(times) if times else now_ms())
        hi = max([now_ms() if since else 0, *times]) if times else now_ms()
        for g in out:
            g["bucket_start"], g["histogram"] = histogram(g.pop("times"), lo, hi)
        out.sort(key=lambda g: (g["last_ms"] or 0), reverse=True)
        return {"total": sum(g["count"] for g in out), "groups": out, "from_ms": lo, "to_ms": hi}
