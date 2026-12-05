"""Traces: the orchestrator's day files (`<DEVDASH_TRACE_DIR>/<YYYY-MM-DD>.jsonl`), indexed incrementally.

- Each file's read offset is remembered: a refresh reads only the bytes appended since (a partial last line waits
  for the next refresh). A file that shrank was replaced: it is read again from 0 (phases already seen are skipped).
- Memory is bounded: one small summary row per trace_id (at most `trace_max_rows`, the oldest dropped) plus where
  its lines are; the full record is read back from the file by offset when a trace is opened.
- New traces are published live (topic `trace`).
- Holdout eval traces (eval-<stamp>-<case id>, the case in the holdout split) never show their text.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..util import bucket_seconds, now_ms, parse_time, pcts, rate
from .base import Context, Source
from .trace_model import Loc, Row, merge_phase, merge_records, redact

DAY_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.jsonl$")
MULTI = ("verdict", "label", "template", "input_mode", "locale", "dialect", "source", "behaviour")
STEP_ORDER = ("total", "speech_in", "privacy", "guardrails", "answer", "answer.understand", "answer.calculator",
              "answer.retrieve", "answer.compose", "answer.repair", "answer.dialect", "answer.template", "tts")


class TraceFilter:
    """The filters every trace endpoint takes (list, stats, service map, errors)."""

    def __init__(self, since: str | None = None, until: str | None = None, session: str | None = None,
                 verdict: str | None = None, label: str | None = None, template: str | None = None,
                 input_mode: str | None = None, locale: str | None = None, dialect: str | None = None,
                 source: str | None = None, behaviour: str | None = None, status: str | None = None,
                 failure: str | None = None, min_ms: int | None = None, q: str | None = None,
                 now: int | None = None):
        self.since, self.until = parse_time(since, now=now), parse_time(until, now=now)
        self.session = session or None
        self.sets: dict[str, set[str]] = {}
        for name, value in (("verdict", verdict), ("label", label), ("template", template),
                            ("input_mode", input_mode), ("locale", locale), ("dialect", dialect),
                            ("source", source), ("behaviour", behaviour)):
            if value:
                self.sets[name] = {v.strip() for v in value.split(",") if v.strip()}
        self.status = {v for v in (status or "").split(",") if v}
        self.failure = {v for v in (failure or "").split(",") if v}
        self.min_ms = min_ms
        self.q = (q or "").strip().lower() or None

    def match(self, r: Row) -> bool:
        if self.since is not None and r.started_ms < self.since:
            return False
        if self.until is not None and r.started_ms > self.until:
            return False
        if self.session and r.session_id != self.session:
            return False
        for name, allowed in self.sets.items():
            value = getattr(r, name)
            if (value if value is not None else "none") not in allowed:
                return False
        if self.status and r.status not in self.status and not ("failed" in self.status and r.status != "ok"):
            return False
        if self.failure and not (self.failure & r.failure_kinds()):
            return False
        if self.min_ms is not None and r.total_ms < self.min_ms:
            return False
        if self.q:
            hay = (r.text or "").lower()
            if self.q not in hay and not r.trace_id.startswith(self.q) and not (r.session_id or "").startswith(self.q):
                return False
        return True


def filter_params(
    since: str | None = Query(None, description="15m, 24h, 7d, an ISO time or epoch ms"),
    until: str | None = None, session: str | None = None, verdict: str | None = None, label: str | None = None,
    template: str | None = None, input_mode: str | None = None, locale: str | None = None,
    dialect: str | None = None, source: str | None = Query(None, description="live, mcp, eval, dialects"),
    behaviour: str | None = None, status: str | None = Query(None, description="ok, degraded, error, failed"),
    failure: str | None = Query(None, description="a failure kind: timeout, circuit_open, KnowledgeError..."),
    min_ms: int | None = None, q: str | None = Query(None, description="text search over masked text and ids"),
) -> TraceFilter:
    return TraceFilter(since, until, session, verdict, label, template, input_mode, locale, dialect, source,
                       behaviour, status, failure, min_ms, q)


class TracesSource(Source):
    name = "traces"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.poll_s = ctx.settings.trace_poll_s
        self.directory: Path = ctx.settings.path(ctx.settings.trace_dir)
        self.max_rows = ctx.settings.trace_max_rows
        self.rows: dict[str, Row] = {}
        self.offsets: dict[str, int] = {}
        self.lines_read = 0
        self.bad_lines = 0
        self.dropped = 0
        self.version = 0
        self._sorted: list[Row] = []
        self._sorted_version = -1
        self._lock = asyncio.Lock()
        self._initial = True

    # --- indexing ---------------------------------------------------------------------------------------------
    def day_files(self) -> list[Path]:
        if not self.directory.is_dir():
            return []
        return sorted(p for p in self.directory.iterdir() if DAY_FILE.match(p.name))

    def read_new(self, path: Path) -> list[Row]:
        """Read what was appended to `path` since the last call; return the rows that got a new phase."""
        key = str(path)
        size = path.stat().st_size
        offset = self.offsets.get(key, 0)
        if size < offset:  # replaced or truncated: read again (already seen phases are skipped)
            offset = 0
        if size == offset:
            self.offsets[key] = offset
            return []
        changed: dict[str, Row] = {}
        with path.open("rb") as fh:
            fh.seek(offset)
            data = fh.read(size - offset)
        end = data.rfind(b"\n")
        if end < 0:  # only a partial line so far
            self.offsets[key] = offset
            return []
        pos = 0
        for raw in data[: end + 1].split(b"\n")[:-1]:
            line_offset, length = offset + pos, len(raw)
            pos += length + 1
            if not raw.strip():
                continue
            self.lines_read += 1
            try:
                rec = json.loads(raw)
                trace_id = rec["trace_id"]
            except (ValueError, KeyError, TypeError):
                self.bad_lines += 1
                continue
            if not isinstance(trace_id, str):
                self.bad_lines += 1
                continue
            row = self.rows.get(trace_id)
            if row is None:
                row = self.rows[trace_id] = Row(trace_id=trace_id)
            if merge_phase(row, rec, Loc(key, line_offset, length)):
                changed[trace_id] = row
        self.offsets[key] = offset + end + 1
        return list(changed.values())

    async def refresh(self) -> None:
        async with self._lock:
            changed = await asyncio.to_thread(self._scan)
        if changed:
            self.version += 1
            self._evict()
            if not self._initial:
                for row in changed[-200:]:
                    if row.trace_id in self.rows:
                        self.ctx.hub.publish("trace", row.summary())
        self._initial = False

    def _scan(self) -> list[Row]:
        changed: list[Row] = []
        for path in self.day_files():
            changed += self.read_new(path)
        return changed

    def _evict(self) -> None:
        if len(self.rows) <= self.max_rows:
            return
        for row in sorted(self.rows.values(), key=lambda r: r.started_ms)[: len(self.rows) - self.max_rows]:
            del self.rows[row.trace_id]
            self.dropped += 1
        self.version += 1

    def sorted_rows(self) -> list[Row]:
        """Every row, newest first (cached until the index changes)."""
        if self._sorted_version != self.version:
            self._sorted = sorted(self.rows.values(), key=lambda r: r.started_ms, reverse=True)
            self._sorted_version = self.version
        return self._sorted

    def select(self, f: TraceFilter) -> list[Row]:
        return [r for r in self.sorted_rows() if f.match(r)]

    def info(self) -> dict[str, Any]:
        return {"dir": str(self.directory), "files": len(self.offsets), "traces": len(self.rows),
                "lines_read": self.lines_read, "bad_lines": self.bad_lines, "dropped": self.dropped,
                "max_rows": self.max_rows}

    # --- full records -------------------------------------------------------------------------------------
    def read_record(self, row: Row) -> dict[str, Any]:
        records = []
        for loc in row.locs:
            with open(loc.file, "rb") as fh:
                fh.seek(loc.offset)
                records.append(json.loads(fh.read(loc.length)))
        record = merge_records(records)
        return redact(record) if row.holdout else record

    # --- routes -------------------------------------------------------------------------------------------
    def routes(self, router: APIRouter) -> None:
        router.get("")(self.list_traces)
        router.get("/facets")(self.facets)
        router.get("/stats")(self.stats)
        router.get("/servicemap")(self.service_map)
        router.get("/sessions")(self.sessions)
        router.get("/sessions/{session_id}")(self.session)
        router.get("/{trace_id}")(self.trace)

    async def list_traces(self, since: str | None = None, until: str | None = None, session: str | None = None,
                          verdict: str | None = None, label: str | None = None, template: str | None = None,
                          input_mode: str | None = None, locale: str | None = None, dialect: str | None = None,
                          source: str | None = None, behaviour: str | None = None, status: str | None = None,
                          failure: str | None = None, min_ms: int | None = None, q: str | None = None,
                          sort: str = "started", order: str = "desc", limit: int = Query(100, ge=1, le=1000),
                          offset: int = Query(0, ge=0)) -> dict[str, Any]:
        f = filter_params(since, until, session, verdict, label, template, input_mode, locale, dialect, source,
                          behaviour, status, failure, min_ms, q)
        rows = self.select(f)
        if sort == "total_ms":
            rows = sorted(rows, key=lambda r: r.total_ms, reverse=order != "asc")
        elif sort == "tokens":
            rows = sorted(rows, key=lambda r: r.tokens, reverse=order != "asc")
        elif order == "asc":
            rows = rows[::-1]
        return {"total": len(rows), "offset": offset, "rows": [r.summary() for r in rows[offset: offset + limit]]}

    async def facets(self, since: str | None = None, source: str | None = None) -> dict[str, Any]:
        rows = self.select(TraceFilter(since=since, source=source))
        out: dict[str, Counter[str]] = {k: Counter() for k in (*MULTI, "status", "failure")}
        for r in rows:
            for k in MULTI:
                out[k][getattr(r, k) or "none"] += 1
            out["status"][r.status] += 1
            for kind in r.failure_kinds():
                out["failure"][kind] += 1
        return {"total": len(rows), "facets": {k: c.most_common() for k, c in out.items()}}

    async def trace(self, trace_id: str) -> dict[str, Any]:
        row = self.rows.get(trace_id)
        if row is None:
            raise HTTPException(404, "unknown trace")
        record = await asyncio.to_thread(self.read_record, row)
        prev_id = next_id = None
        if row.session_id:
            turns = sorted((r for r in self.rows.values() if r.session_id == row.session_id),
                           key=lambda r: r.started_ms)
            i = next((k for k, r in enumerate(turns) if r.trace_id == trace_id), 0)
            prev_id = turns[i - 1].trace_id if i > 0 else None
            next_id = turns[i + 1].trace_id if i + 1 < len(turns) else None
            position = {"turn": i + 1, "of": len(turns)}
        else:
            position = None
        return {"summary": row.summary(), "record": record, "prev": prev_id, "next": next_id, "position": position}

    # --- stats ----------------------------------------------------------------------------------------------
    async def stats(self, since: str | None = None, until: str | None = None, session: str | None = None,
                    verdict: str | None = None, label: str | None = None, template: str | None = None,
                    input_mode: str | None = None, locale: str | None = None, dialect: str | None = None,
                    source: str | None = None, behaviour: str | None = None, status: str | None = None,
                    failure: str | None = None, min_ms: int | None = None, q: str | None = None,
                    buckets: int = Query(60, ge=5, le=400)) -> dict[str, Any]:
        f = filter_params(since, until, session, verdict, label, template, input_mode, locale, dialect, source,
                          behaviour, status, failure, min_ms, q)
        return compute_stats(self.select(f), f, buckets, self.ctx.settings.cost_per_1k_tokens)

    async def service_map(self, since: str | None = None, until: str | None = None,
                          source: str | None = None) -> dict[str, Any]:
        return compute_service_map(self.select(TraceFilter(since=since, until=until, source=source)))

    # --- sessions -------------------------------------------------------------------------------------------
    async def sessions(self, since: str | None = None, source: str | None = None, q: str | None = None,
                       status: str | None = None, limit: int = Query(100, ge=1, le=1000),
                       offset: int = Query(0, ge=0)) -> dict[str, Any]:
        groups: dict[str, list[Row]] = defaultdict(list)
        for r in self.select(TraceFilter(since=since, source=source)):
            if r.session_id:
                groups[r.session_id].append(r)
        out = []
        needle = (q or "").lower()
        for sid, rows in groups.items():
            rows.sort(key=lambda r: r.started_ms)
            errors = sum(1 for r in rows if r.status != "ok")
            if needle and needle not in sid.lower() and not any(needle in (r.text or "").lower() for r in rows):
                continue
            if status == "failed" and not errors:
                continue
            out.append({"session_id": sid, "first_ms": rows[0].started_ms, "last_ms": rows[-1].started_ms,
                        "turns": len(rows), "errors": errors, "labels": [r.label for r in rows][:30],
                        "locale": rows[-1].locale, "dialect": rows[-1].dialect, "input_mode": rows[-1].input_mode,
                        "source": rows[0].source, "holdout": rows[0].holdout,
                        "total_ms": sum(r.total_ms for r in rows), "tokens": sum(r.tokens for r in rows),
                        "first_text": rows[0].text})
        out.sort(key=lambda s: s["last_ms"], reverse=True)
        return {"total": len(out), "rows": out[offset: offset + limit]}

    async def session(self, session_id: str) -> dict[str, Any]:
        rows = sorted((r for r in self.rows.values() if r.session_id == session_id), key=lambda r: r.started_ms)
        if not rows:
            raise HTTPException(404, "unknown session")
        rows = rows[-200:]
        records = await asyncio.to_thread(lambda: [self.read_record(r) for r in rows])
        turns = []
        for r, rec in zip(rows, records, strict=True):
            turns.append({**r.summary(), "hints": memory_hints(rec)})
        return {"session_id": session_id, "source": rows[0].source, "holdout": rows[0].holdout, "turns": turns}


def memory_hints(record: dict[str, Any]) -> dict[str, Any]:
    """What a turn shows of the conversation's state: slots the model filled, the calculator's inputs, a pending
    question, retrieved pages. Names and counts only (traces hold no values)."""
    hints: dict[str, Any] = {}
    for s in record.get("spans") or []:
        d = s.get("detail") or {}
        name = s.get("name")
        if name == "answer.understand":
            hints["understood"] = d.get("behaviour")
            hints["slots"] = d.get("slots") or []
            for k in ("pending_question", "additional_bill", "queries"):
                if d.get(k) is not None:
                    hints[k] = d.get(k)
        elif name == "answer.calculator":
            hints["calculator_inputs"] = d.get("inputs") or []
        elif name == "answer.retrieve":
            hints["retrieved"] = d.get("kept")
            if isinstance(d.get("pages"), list):
                hints["pages"] = len(d["pages"])
        elif name == "answer.template":
            hints["template_key"] = d.get("key")
        elif name == "guardrails":
            hints["history"] = d.get("history")
    return hints


def compute_stats(rows: list[Row], f: TraceFilter, n_buckets: int, cost_per_1k: float) -> dict[str, Any]:
    if not rows:
        return {"total": 0, "bucket_s": None, "series": [], "steps": {}, "distributions": {}, "errors": {},
                "apertus": {}, "tts": {}, "kpis": {"turns": 0}}
    lo = f.since if f.since is not None else min(r.started_ms for r in rows)
    hi = f.until if f.until is not None else max(now_ms(), max(r.started_ms for r in rows))
    if f.since is None:
        hi = max(r.started_ms for r in rows)
    bucket = bucket_seconds(max(1, hi - lo), n_buckets) * 1000
    start = lo - lo % bucket
    n = int((hi - start) // bucket) + 1
    per: list[dict[str, Any]] = [{"t": start + i * bucket, "turns": 0, "errors": 0, "degraded": 0, "tokens": 0,
                                  "apertus": 0, "_lat": defaultdict(list)} for i in range(n)]
    steps: dict[str, list[int]] = defaultdict(list)
    dist: dict[str, Counter[str]] = defaultdict(Counter)
    svc_calls: Counter[str] = Counter()
    svc_errors: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    calls, tokens = [], []
    tts_providers: Counter[str] = Counter()
    fallbacks = breaker_opens = 0
    for r in rows:
        i = int((r.started_ms - start) // bucket)
        if 0 <= i < n:
            b = per[i]
            b["turns"] += 1
            b["errors"] += r.status == "error"
            b["degraded"] += r.status == "degraded"
            b["tokens"] += r.tokens
            b["apertus"] += r.apertus_calls
            b["_lat"]["total"].append(r.total_ms)
            for k in ("privacy", "guardrails", "answer", "answer.compose", "answer.retrieve"):
                if k in r.steps:
                    b["_lat"][k].append(r.steps[k])
        steps["total"].append(r.total_ms)
        for k, ms in r.steps.items():
            steps[k].append(ms)
            svc_calls[k] += 1
        for e in r.errors:
            name, kind = e.split(":", 1)
            svc_errors[name] += 1
            kinds[kind] += 1
            breaker_opens += kind == "circuit_open"
        for g in r.signatures:
            if f"{g.service}:{g.kind}" not in r.errors:
                kinds[g.kind] += 1
        for k in MULTI:
            dist[k][getattr(r, k) or "none"] += 1
        dist["status"][r.status] += 1
        dist["guard_rule"][r.guard_rule or "none"] += 1
        for c in r.failed_checks:
            dist["failed_checks"][c] += 1
        for c in r.pii_categories:
            dist["pii_categories"][c] += 1
        calls.append(r.apertus_calls)
        tokens.append(r.tokens)
        if r.tts_provider:
            tts_providers[r.tts_provider] += 1
        fallbacks += r.tts_fallbacks
    series = []
    for b in per:
        lat = b.pop("_lat")
        b["latency"] = {k: pcts(v) for k, v in lat.items()}
        series.append(b)
    total = len(rows)
    errors = sum(1 for r in rows if r.status == "error")
    degraded = sum(1 for r in rows if r.status == "degraded")
    span_min = max(1.0, (hi - lo) / 60000)
    tok_total = sum(tokens)
    ordered = {k: pcts(steps[k]) for k in STEP_ORDER if k in steps}
    ordered.update({k: pcts(v) for k, v in sorted(steps.items()) if k not in ordered})
    return {
        "total": total, "bucket_s": bucket // 1000, "from_ms": lo, "to_ms": hi, "series": series, "steps": ordered,
        "distributions": {k: c.most_common() for k, c in dist.items()},
        "errors": {"by_service": [{"service": k, "calls": svc_calls[k], "errors": v, "rate": rate(v, svc_calls[k])}
                                  for k, v in svc_errors.most_common()],
                   "by_kind": kinds.most_common(), "circuit_open": breaker_opens},
        "apertus": {"calls": sum(calls), "calls_per_turn": round(sum(calls) / total, 2), **{
            f"calls_{k}": v for k, v in pcts(calls).items() if k in ("p50", "p95")},
            "tokens": tok_total, "tokens_per_turn": round(tok_total / total), **{
            f"tokens_{k}": v for k, v in pcts(tokens).items() if k in ("p50", "p95")},
            "cost_per_1k": cost_per_1k or None,
            "cost": round(tok_total / 1000 * cost_per_1k, 2) if cost_per_1k else None},
        "tts": {"providers": tts_providers.most_common(), "fallbacks": fallbacks},
        "kpis": {"turns": total, "turns_per_min": round(total / span_min, 2), "errors": errors,
                 "degraded": degraded, "error_rate": rate(errors, total), "degraded_rate": rate(degraded, total),
                 "p50_ms": ordered["total"]["p50"], "p95_ms": ordered["total"]["p95"],
                 "sessions": len({r.session_id for r in rows if r.session_id}),
                 "live": sum(1 for r in rows if r.source == "live")},
    }


# The architecture's edges, and how a trace shows traffic on each: (from, to, span or rule)
EDGES = (
    ("browser", "orchestrator", "total"),  # the web app's turns
    ("mcp", "orchestrator", "mcp_total"),  # turns asked by an MCP client through mcp-server
    ("orchestrator", "speech_in", "speech_in"),
    ("orchestrator", "privacy", "privacy"),
    ("orchestrator", "guardrails", "guardrails"),
    ("orchestrator", "answer", "answer"),
    ("orchestrator", "tts", "tts"),
    ("orchestrator", "sign", "sign"),
    ("answer", "knowledge", "answer.retrieve"),
    ("answer", "apertus", "answer.compose"),
    ("guardrails", "apertus", "guard_llm"),
    ("privacy", "apertus", "privacy_llm"),
)


def compute_service_map(rows: list[Row]) -> dict[str, Any]:
    lat: dict[str, list[int]] = defaultdict(list)
    errs: Counter[str] = Counter()
    for r in rows:
        lat["mcp_total" if r.source == "mcp" else "total"].append(r.total_ms)
        for k, ms in r.steps.items():
            lat[k].append(ms)
        for name in {e.split(":", 1)[0] for e in r.errors}:
            errs[name] += 1
        if r.guard_rule == "apertus":
            lat["guard_llm"].append(r.steps.get("guardrails", 0))
        if r.privacy_llm:
            lat["privacy_llm"].append(r.steps.get("privacy", 0))
    edges = []
    for src, dst, key in EDGES:
        p = pcts(lat.get(key, []))
        if key in ("total", "mcp_total"):  # an entrance edge: its turns that ended in an error
            errors = sum(1 for r in rows if not r.ok and (r.source == "mcp") == (key == "mcp_total"))
        else:
            errors = errs.get(key, 0)
        edges.append({"from": src, "to": dst, "calls": p["n"], "p50": p["p50"], "p95": p["p95"], "errors": errors})
    return {"turns": len(rows), "edges": edges,
            "apertus_calls": sum(r.apertus_calls for r in rows), "tokens": sum(r.tokens for r in rows)}
