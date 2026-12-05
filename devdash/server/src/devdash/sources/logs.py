"""Logs: one file per service, `<DEVDASH_LOG_DIR>/<service>.log` (the convention; `make dev` can tee into it).

Tailed like the traces: each file's offset is remembered, only appended bytes are read (a file that shrank was
rotated: read from 0), at start only the last `log_initial_bytes` of a file. The newest `log_max_lines` lines over
all files stay in memory. Lines are parsed leniently: JSON lines ({"level", "msg"|"message", "ts"|"time"}),
uvicorn ("INFO:     ..."), Python logging ("2026-12-05 10:00:00,123 ERROR name: msg") or plain text. A traceback's
lines join its error line. Errors are grouped by a signature: the message with numbers, ids and quoted values
replaced (Sentry-like). New lines go out live (topic `log`).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query

from ..util import bucket_seconds, iso_to_ms, now_ms, parse_time
from .base import Context, Source

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_LEVEL_ALIASES = {"WARN": "WARNING", "FATAL": "CRITICAL", "ERR": "ERROR", "TRACE": "DEBUG", "EXCEPTION": "ERROR"}
_UVICORN = re.compile(r"^(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL):\s+(.*)$")
_PYLOG = re.compile(r"^(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s*"
                    r"(?:\[?(?P<level>DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL)\]?)?\s*(?P<msg>.*)$")
_LEVEL_WORD = re.compile(r"\b(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL)\b")
_EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Timeout))(?::\s*(.*))?$")
_TRACEBACK_CONT = re.compile(r"^(\s+|Traceback \(most recent call last\)|During handling|The above exception)")
# what changes between two occurrences of the same error
_NORMALIZE = (
    (re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I), "<uuid>"),
    (re.compile(r"\b[0-9a-f]{16,}\b", re.I), "<id>"),
    (re.compile(r"'[^']*'|\"[^\"]*\""), "<str>"),
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"\b[\w-]*\d[\w.:-]*"), "<n>"),  # numbers and words with digits (t0005, 8030, v2)
)


def normalize(message: str) -> str:
    out = message.strip()
    for pattern, repl in _NORMALIZE:
        out = pattern.sub(repl, out)
    return re.sub(r"\s+", " ", out)[:200]


@dataclass(slots=True)
class LogLine:
    seq: int
    service: str
    ts_ms: int | None
    level: str
    message: str
    exception: str | None = None
    extra: list[str] = field(default_factory=list)  # traceback lines

    @property
    def is_error(self) -> bool:
        return self.level in ("ERROR", "CRITICAL") or self.exception is not None

    def signature(self) -> str:
        base = self.exception or normalize(self.message)
        return f"{self.service}:{base}"

    def as_dict(self) -> dict[str, Any]:
        return {"seq": self.seq, "service": self.service, "ts_ms": self.ts_ms, "level": self.level,
                "message": self.message[:4000], "exception": self.exception, "traceback": self.extra[-40:],
                "signature": hashlib.sha1(self.signature().encode()).hexdigest()[:12] if self.is_error else None}


def parse_line(raw: str) -> tuple[int | None, str, str]:
    """(timestamp ms or None, level, message) of one log line."""
    line = raw.rstrip("\r\n")
    if line.startswith("{"):
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                level = str(obj.get("level") or obj.get("levelname") or obj.get("severity") or "INFO").upper()
                msg = obj.get("msg") or obj.get("message") or obj.get("event") or line
                ts = obj.get("ts") or obj.get("time") or obj.get("timestamp") or obj.get("asctime")
                ts_ms = iso_to_ms(ts) if isinstance(ts, str) else int(ts * 1000) if isinstance(ts, (int, float)) \
                    else None
                return ts_ms, _LEVEL_ALIASES.get(level, level if level in LEVELS else "INFO"), str(msg)
        except ValueError:
            pass
    if m := _UVICORN.match(line):
        level = m.group(1)
        return None, _LEVEL_ALIASES.get(level, level), m.group(2)
    if m := _PYLOG.match(line):
        ts = m.group("ts").replace(",", ".").replace(" ", "T")
        level = m.group("level")
        msg = m.group("msg")
        if not level and (w := _LEVEL_WORD.search(msg[:40])):
            level = w.group(1)
        level = _LEVEL_ALIASES.get(level or "INFO", level or "INFO")
        return iso_to_ms(ts), level, msg
    w = _LEVEL_WORD.search(line[:40])
    level = _LEVEL_ALIASES.get(w.group(1), w.group(1)) if w else "INFO"
    return None, level, line


class LogsSource(Source):
    name = "logs"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.poll_s = ctx.settings.log_poll_s
        self.directory: Path = ctx.settings.path(ctx.settings.log_dir)
        self.lines: deque[LogLine] = deque(maxlen=ctx.settings.log_max_lines)
        self.offsets: dict[str, int] = {}
        self.partial: dict[str, bytes] = {}
        self.seq = 0
        self._initial = True

    def files(self) -> list[Path]:
        if not self.directory.is_dir():
            return []
        return sorted(p for p in self.directory.iterdir() if p.suffix == ".log" and p.is_file())

    def read_new(self, path: Path) -> list[LogLine]:
        key = str(path)
        size = path.stat().st_size
        if key not in self.offsets:
            self.offsets[key] = max(0, size - self.ctx.settings.log_initial_bytes)
            skip_first = self.offsets[key] > 0  # started mid-line
        else:
            skip_first = False
        offset = self.offsets[key]
        if size < offset:  # rotated or truncated
            offset, self.partial[key] = 0, b""
        if size == offset:
            return []
        with path.open("rb") as fh:
            fh.seek(offset)
            data = self.partial.pop(key, b"") + fh.read(size - offset)
        self.offsets[key] = size
        parts = data.split(b"\n")
        self.partial[key] = parts.pop()  # no newline yet: wait for it
        if skip_first and parts:
            parts = parts[1:]
        service = path.stem
        out: list[LogLine] = []
        for raw in parts:
            text = raw.decode("utf-8", errors="replace")
            if not text.strip():
                continue
            prev = out[-1] if out else (self.lines[-1] if self.lines and self.lines[-1].service == service else None)
            exc = _EXC_LINE.match(text.strip())
            if prev is not None and (_TRACEBACK_CONT.match(text) or (exc and prev.extra)):
                prev.extra.append(text[:500])
                if exc and not text.startswith(" "):
                    prev.exception = exc.group(1)
                    if prev.level not in ("ERROR", "CRITICAL"):
                        prev.level = "ERROR"
                continue
            ts, level, msg = parse_line(text)
            self.seq += 1
            line = LogLine(self.seq, service, ts, level, msg)
            if exc:
                line.exception, line.level = exc.group(1), "ERROR"
            if msg.startswith("Traceback (most recent call last)"):
                line.level = "ERROR"
            out.append(line)
        return out

    async def refresh(self) -> None:
        new = await asyncio.to_thread(lambda: [ln for p in self.files() for ln in self.read_new(p)])
        now = now_ms()
        for ln in new:
            if ln.ts_ms is None:
                ln.ts_ms = now if not self._initial else None
            self.lines.append(ln)
        if not self._initial:
            for ln in new[-500:]:
                self.ctx.hub.publish("log", ln.as_dict())
        self._initial = False

    def info(self) -> dict[str, Any]:
        return {"dir": str(self.directory), "files": [Path(k).name for k in self.offsets], "lines": len(self.lines),
                "max_lines": self.lines.maxlen, "convention": "<log dir>/<service>.log"}

    def routes(self, router: APIRouter) -> None:
        router.get("")(self.tail)
        router.get("/errors")(self.errors)

    def select(self, level: str | None, service: str | None, q: str | None, since: str | None) -> list[LogLine]:
        min_level = LEVELS.index(level.upper()) if level and level.upper() in LEVELS else 0
        services = {s for s in (service or "").split(",") if s}
        needle = (q or "").lower()
        since_ms = parse_time(since)
        out = []
        for ln in self.lines:
            if LEVELS.index(ln.level) < min_level if ln.level in LEVELS else False:
                continue
            if services and ln.service not in services:
                continue
            if needle and needle not in ln.message.lower() and needle not in (ln.exception or "").lower():
                continue
            if since_ms is not None and ln.ts_ms is not None and ln.ts_ms < since_ms:
                continue
            out.append(ln)
        return out

    async def tail(self, level: str | None = None, service: str | None = None, q: str | None = None,
                   since: str | None = None, before: int | None = Query(None, description="seq: older lines"),
                   limit: int = Query(500, ge=1, le=5000)) -> dict[str, Any]:
        rows = self.select(level, service, q, since)
        if before is not None:
            rows = [r for r in rows if r.seq < before]
        services = Counter(ln.service for ln in self.lines)
        return {"total": len(rows), "rows": [r.as_dict() for r in rows[-limit:]],
                "services": sorted(services), "files": self.info()["files"]}

    def error_groups(self, since: str | None = None, service: str | None = None) -> list[dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for ln in self.select("DEBUG", service, None, since):
            if not ln.is_error:
                continue
            sig = ln.signature()
            g = groups.get(sig)
            if g is None:
                g = groups[sig] = {"id": "log:" + hashlib.sha1(sig.encode()).hexdigest()[:12], "origin": "log",
                                   "service": ln.service, "kind": ln.exception or ln.level,
                                   "title": ln.exception or normalize(ln.message), "count": 0,
                                   "first_ms": ln.ts_ms, "last_ms": ln.ts_ms, "times": [], "examples": []}
            g["count"] += 1
            g["last_ms"] = ln.ts_ms or g["last_ms"]
            if ln.ts_ms:
                g["times"].append(ln.ts_ms)
            g["examples"] = (g["examples"] + [ln.as_dict()])[-3:]
        return list(groups.values())

    async def errors(self, since: str | None = None, service: str | None = None) -> dict[str, Any]:
        groups = self.error_groups(since, service)
        for g in groups:
            g.pop("times", None)
        groups.sort(key=lambda g: g["count"], reverse=True)
        return {"groups": groups}


def histogram(times: list[int], lo: int, hi: int, n: int = 30) -> tuple[int, list[int]]:
    """Counts of `times` in about n buckets between lo and hi: (bucket ms, counts)."""
    bucket = bucket_seconds(max(1, hi - lo), n) * 1000
    start = lo - lo % bucket
    k = int((hi - start) // bucket) + 1
    counts = [0] * k
    for t in times:
        i = int((t - start) // bucket)
        if 0 <= i < k:
            counts[i] += 1
    return start, counts
