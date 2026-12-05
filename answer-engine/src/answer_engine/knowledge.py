"""Retrieval: the knowledge-api over HTTP (the fixed contract), or a static fact sheet for offline work.

Contract (knowledge-api): POST /v1/search, GET /v1/documents/{content_id}, GET /health. Unknown fields in the
answers (translation_group, source, signals.*, analysis, timings_ms ...) are ignored, so knowledge-api may add fields
without breaking this client. content_ids may contain "/" (css_page:de/...) and passage ids may look like
"<content_id>#w<n>" (pages without chunks): the id is only used as an opaque key, the content_id is URL-encoded.
GET /v1/tools is not used: the compose tools are defined here, with this module's own descriptions.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

import httpx

log = logging.getLogger(__name__)


class KnowledgeError(RuntimeError):
    """knowledge-api unreachable, too slow, or answered with an error: the engine fails closed (or, with
    retrieval.fallback=static, FallbackKnowledge answers from the fact sheet when `unavailable` is set).

    `reason` is a short label for traces (timeout, unreachable, http_401, http_503 ...), never a URL or a body."""

    def __init__(self, message: str, *, reason: str = "error", unavailable: bool = False):
        super().__init__(message)
        self.reason = reason
        self.unavailable = unavailable


@dataclass
class Passage:
    id: str
    content_id: str
    title: str
    url: str
    text: str
    section: str = ""
    url_in_lang: str = ""
    site: str = ""
    publisher: str = ""
    kind: str = ""
    lang: str = ""
    score: float = 0.0
    updated_at: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Passage:
        return cls(
            id=str(data.get("id", "")), content_id=str(data.get("content_id", "")), title=data.get("title") or "",
            url=data.get("url") or "", text=data.get("text") or "", section=data.get("section") or "",
            url_in_lang=data.get("url_in_lang") or data.get("url") or "", site=data.get("site") or "",
            publisher=data.get("publisher") or "", kind=data.get("kind") or "", lang=data.get("lang") or "",
            score=float(data.get("score") or 0.0), updated_at=data.get("updated_at"),
        )


@dataclass
class SearchResult:
    query: str
    passages: list[Passage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    took_ms: int = 0
    source: str = ""  # who answered: "knowledge-api", "static" or "static-fallback"
    fallback_reason: str | None = None  # why knowledge-api was not used (FallbackKnowledge), e.g. "timeout"

    def source_note(self) -> dict[str, Any]:
        """The trace fields for this result: which source answered and, after a fallback, why."""
        note: dict[str, Any] = {"source": self.source} if self.source else {}
        if self.fallback_reason:
            note["fallback_reason"] = self.fallback_reason
        return note


# HTTP statuses that mean "the service is not usable now" (not "this request was wrong"): fall back on them.
UNAVAILABLE_STATUSES = frozenset({401, 403, 408, 429})


@dataclass
class Document:
    content_id: str
    title: str
    url: str
    text: str
    publisher: str = ""
    lang: str = ""
    truncated: bool = False
    sections: list[str] = field(default_factory=list)


class Knowledge(Protocol):
    """`trace_id`: the turn's id, so knowledge-api's log lines can be joined to the orchestrator's trace."""

    def search(self, query: str, *, lang: str | None = None, top_k: int = 5, max_chars: int = 6000,
               exclude_ids: list[str] | None = None, trace_id: str | None = None) -> SearchResult: ...

    def read_document(self, content_id: str, *, lang: str | None = None, section: str | None = None,
                      max_chars: int = 6000, trace_id: str | None = None) -> Document: ...

    def health(self) -> dict[str, Any]: ...


class HttpKnowledge:
    """The knowledge-api service (default http://127.0.0.1:8030)."""

    def __init__(self, url: str, *, api_key: str | None = None, timeout: float = 8.0, insurance_focus: bool = True,
                 expand_context: bool = True, http: httpx.Client | None = None):
        headers = {"X-API-Key": api_key} if api_key else {}
        # a dead host fails in 3 s, not after the whole read timeout (the fallback then answers sooner)
        self.http = http or httpx.Client(base_url=url.rstrip("/"), headers=headers,
                                         timeout=httpx.Timeout(timeout, connect=min(3.0, timeout)))
        if http is not None:
            self.http.base_url = url.rstrip("/")
            self.http.headers.update(headers)
        self.insurance_focus = insurance_focus
        self.expand_context = expand_context

    def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self.http.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise KnowledgeError(f"knowledge-api timed out: {type(exc).__name__}", reason="timeout",
                                 unavailable=True) from exc
        except httpx.HTTPError as exc:
            raise KnowledgeError(f"knowledge-api unreachable: {type(exc).__name__}", reason="unreachable",
                                 unavailable=True) from exc
        status = response.status_code
        if status >= 400:
            raise KnowledgeError(f"knowledge-api answered {status} on {path}",
                                 reason=f"http_{status}", unavailable=status >= 500 or status in UNAVAILABLE_STATUSES)
        try:
            return response.json()
        except ValueError as exc:
            raise KnowledgeError("knowledge-api answered non-JSON", reason="bad_response", unavailable=True) from exc

    def search(self, query: str, *, lang: str | None = None, top_k: int = 5, max_chars: int = 6000,
               exclude_ids: list[str] | None = None, trace_id: str | None = None) -> SearchResult:
        body = {"query": query[:500], "lang": lang, "top_k": max(1, min(top_k, 15)),
                "max_chars": max(500, min(max_chars, 20000)), "insurance_focus": self.insurance_focus,
                "expand_context": self.expand_context, "exclude_ids": list(exclude_ids or [])}
        if trace_id:
            body["trace_id"] = trace_id
        data = self._call("POST", "/v1/search", json=body, headers=_trace_header(trace_id))
        return SearchResult(query=query, passages=[Passage.from_api(r) for r in data.get("results") or []],
                            warnings=list(data.get("warnings") or []), took_ms=int(data.get("took_ms") or 0),
                            source="knowledge-api")

    def read_document(self, content_id: str, *, lang: str | None = None, section: str | None = None,
                      max_chars: int = 6000, trace_id: str | None = None) -> Document:
        params: dict[str, Any] = {"max_chars": max(500, min(max_chars, 20000))}
        if lang:
            params["lang"] = lang
        if section:
            params["section"] = section
        data = self._call("GET", f"/v1/documents/{quote(content_id, safe=':/')}", params=params,
                          headers=_trace_header(trace_id))
        return Document(content_id=str(data.get("content_id", content_id)), title=data.get("title") or "",
                        url=data.get("url") or "", text=data.get("text") or "", publisher=data.get("publisher") or "",
                        lang=data.get("lang") or "", truncated=bool(data.get("truncated")),
                        sections=list(data.get("sections") or []))

    def health(self) -> dict[str, Any]:
        try:
            return self._call("GET", "/health")
        except KnowledgeError as exc:
            return {"status": "down", "error": str(exc)}


def _trace_header(trace_id: str | None) -> dict[str, str]:
    return {"X-Trace-Id": trace_id} if trace_id else {}


class StaticKnowledge:
    """A small Markdown fact sheet (Evals/facts.md) as the knowledge base: for offline development, tests and the
    eval when knowledge-api is not running. Each section is one passage; the sheet is small, so search ranks the
    sections by word overlap and returns them within max_chars (usually all of them)."""

    def __init__(self, facts_file: Path, sources_file: Path | None = None):
        sources = {}
        if sources_file and sources_file.is_file():
            sources = json.loads(sources_file.read_text(encoding="utf-8"))
        self.passages = _parse_fact_sheet(facts_file.read_text(encoding="utf-8"), sources)

    def search(self, query: str, *, lang: str | None = None, top_k: int = 5, max_chars: int = 6000,
               exclude_ids: list[str] | None = None, trace_id: str | None = None) -> SearchResult:
        words = {w for w in re.findall(r"\w{3,}", query.lower())}
        scored = []
        for i, p in enumerate(self.passages):
            if p.id in (exclude_ids or []):
                continue
            hay = set(re.findall(r"\w{3,}", (p.text + " " + p.section).lower()))
            overlap = len(words & hay)
            scored.append((overlap, -i, p))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        out, used = [], 0
        best = max((s for s, _, _ in scored), default=0) or 1
        for overlap, _, p in scored[:top_k]:
            if used + len(p.text) > max_chars:
                break
            used += len(p.text)
            out.append(Passage(**{**p.__dict__, "score": round(0.3 + 0.7 * overlap / best, 3)}))
        return SearchResult(query=query, passages=out, source="static")

    def read_document(self, content_id: str, *, lang: str | None = None, section: str | None = None,
                      max_chars: int = 6000, trace_id: str | None = None) -> Document:
        rows = [p for p in self.passages if p.content_id == content_id]
        if not rows:
            raise KnowledgeError(f"unknown document {content_id}")
        text = "\n".join(p.text for p in rows)[:max_chars]
        return Document(content_id=content_id, title=rows[0].title, url=rows[0].url, text=text,
                        publisher=rows[0].publisher, lang="en")

    def health(self) -> dict[str, Any]:
        return {"status": "ok", "backend": "static", "passages": len(self.passages)}


class FallbackKnowledge:
    """knowledge-api first, the fact sheet when knowledge-api is unavailable (retrieval.fallback: static).

    Unavailable = connection error, timeout, 5xx, 401/403 (wrong or missing key), 408/429, or a non-JSON answer
    (KnowledgeError.unavailable). Such a search is answered by the fact sheet: `source` "static-fallback" and
    `fallback_reason` (timeout, unreachable, http_401 ...) on the result, which the engine writes to the trace. For
    `cooldown_s` after a failure knowledge-api is not called at all (reason "cooldown after <reason>"), so a dead
    endpoint costs one timeout per cooldown, not one per turn. A request knowledge-api rejects as wrong (400, 404,
    422) is not an outage and raises as before. Sources stay mandatory: when the fact sheet has nothing either, this
    raises KnowledgeError and the engine fails closed."""

    def __init__(self, primary: Knowledge, fallback: Knowledge, *, cooldown_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic):
        self.primary, self.fallback = primary, fallback
        self.cooldown_s, self.clock = cooldown_s, clock
        self._lock = threading.Lock()
        self._down_until = 0.0
        self._down_reason = ""

    def _cooldown(self) -> str | None:
        """The reason knowledge-api is skipped right now, else None."""
        with self._lock:
            if self.clock() < self._down_until:
                return f"cooldown after {self._down_reason}"
        return None

    def _mark_down(self, reason: str) -> None:
        with self._lock:
            self._down_until, self._down_reason = self.clock() + self.cooldown_s, reason
        log.warning("knowledge-api unavailable (%s): the fact sheet answers for the next %.0f s", reason,
                    self.cooldown_s)

    def search(self, query: str, *, lang: str | None = None, top_k: int = 5, max_chars: int = 6000,
               exclude_ids: list[str] | None = None, trace_id: str | None = None) -> SearchResult:
        kwargs = dict(lang=lang, top_k=top_k, max_chars=max_chars, exclude_ids=exclude_ids, trace_id=trace_id)
        reason = self._cooldown()
        if reason is None:
            try:
                result = self.primary.search(query, **kwargs)
                result.source = result.source or "knowledge-api"
                return result
            except KnowledgeError as exc:
                if not exc.unavailable:
                    raise
                reason = exc.reason
                self._mark_down(reason)
        result = self.fallback.search(query, **kwargs)
        if not result.passages:
            raise KnowledgeError(f"knowledge-api unavailable ({reason}) and the fact sheet has nothing",
                                 reason=reason)
        result.source, result.fallback_reason = "static-fallback", reason
        return result

    def read_document(self, content_id: str, *, lang: str | None = None, section: str | None = None,
                      max_chars: int = 6000, trace_id: str | None = None) -> Document:
        kwargs = dict(lang=lang, section=section, max_chars=max_chars, trace_id=trace_id)
        if content_id.startswith("static:"):  # a fact-sheet passage found during a fallback
            return self.fallback.read_document(content_id, **kwargs)
        if reason := self._cooldown():
            raise KnowledgeError(f"knowledge-api unavailable ({reason})", reason=reason, unavailable=True)
        try:
            return self.primary.read_document(content_id, **kwargs)
        except KnowledgeError as exc:
            if exc.unavailable:
                self._mark_down(exc.reason)
            raise

    def health(self) -> dict[str, Any]:
        reason = self._cooldown()
        primary = {"status": "down", "error": reason} if reason else self.primary.health()
        if primary.get("status") in ("ok", "degraded"):
            return primary
        return {"status": "degraded", "backend": "static-fallback", "knowledge_api": primary,
                "fallback": self.fallback.health()}


def _parse_fact_sheet(markdown: str, sources: dict[str, Any]) -> list[Passage]:
    """One passage per section of the fact sheet (rows "fact: value"), cited with the section's main source."""
    sections: list[tuple[str, list[str], list[str]]] = []
    for line in markdown.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), [], []))
            continue
        if not sections or not line.startswith("|") or set(line) <= set("|-: "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        keys = re.findall(r"`([a-z_]+)`", cells[-1]) if len(cells) >= 3 else []
        if not keys or cells[0].lower() == "fact":
            continue
        sections[-1][1].append(f"- {cells[0]}: {cells[1]}")
        sections[-1][2].extend(keys)
    passages = []
    for title, rows, keys in sections:
        if not rows:
            continue
        key = max(set(keys), key=keys.count)
        src = sources.get(key, {})
        passages.append(Passage(
            id=f"static:{len(passages) + 1}", content_id=f"static:{key}", title=src.get("title", key),
            url=src.get("url", ""), url_in_lang=src.get("url", ""), text="\n".join(rows), section=title,
            site="css.ch" if key.startswith("css_") else "bag.admin.ch",
            publisher="CSS" if key.startswith("css_") else "BAG", kind="page", lang="en",
        ))
    return passages
