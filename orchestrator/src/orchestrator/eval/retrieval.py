"""Layer "Retrieval": was the right page found?

For each case with gold pages (`source_urls`) of the types the answerer grounds (the same five as `knowledge-api
eval`), the first turn is checked: did the Brain's retrieval for that turn bring one of the gold pages? "Found"
means: one of the pages answer-engine retrieved (its trace step `retrieve`, detail `pages`: content ids, best first)
is the gold page in any language. Each content id is resolved once per run through knowledge-api
`GET /v1/documents/{id}`, which lists the page's URL in every language (`translations`).

Two rates: the prefetch (the top results the compose step starts from, what knowledge-api's hit@k measures) and
prefetch plus the compose model's own `search_knowledge` calls. Gate: the prefetch rate is no worse than the last
`knowledge-api eval` run (its default variant's hit@5 on its eval split, read from knowledge-api/eval/results).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from .runner import CaseOutcome, TurnOutcome

TYPES = ("A_explain", "B_calculation", "C_clarify", "D_recommendation", "I_boundary")  # as knowledge-api eval
REFERENCE_VARIANT = "hybrid+focus+expansion"  # knowledge-api's shipped default


def norm_url(url: str) -> str:
    """Scheme and host lower-case, no query, fragment or trailing slash: the same page compares equal."""
    parts = urlsplit(url.strip())
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path.rstrip('/')}"


class PageResolver:
    """content id -> every URL of that page (all languages). One knowledge-api call per page per run."""

    def __init__(self, base_url: str, *, api_key: str | None = None, timeout: float = 10.0,
                 transport: httpx.AsyncBaseTransport | None = None, concurrency: int = 4):
        headers = {"X-API-Key": api_key} if api_key else {}
        self.http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout, headers=headers,
                                      transport=transport)
        self._cache: dict[str, set[str] | None] = {}
        self._gate = asyncio.Semaphore(concurrency)

    async def urls(self, content_id: str) -> set[str] | None:
        """None when knowledge-api cannot tell (down, unknown page)."""
        if content_id not in self._cache:
            async with self._gate:
                self._cache[content_id] = await self._fetch(content_id)
        return self._cache[content_id]

    async def _fetch(self, content_id: str) -> set[str] | None:
        try:
            response = await self.http.get(f"/v1/documents/{quote(content_id, safe=':/')}",
                                            params={"max_chars": 500})
        except httpx.HTTPError:
            return None
        if response.status_code != 200:
            return None
        body = response.json()
        found = {body.get("url") or "", *(body.get("translations") or {}).values()}
        return {norm_url(u) for u in found if u}

    async def aclose(self) -> None:
        await self.http.aclose()


def pages_of(turn: TurnOutcome) -> tuple[list[str] | None, list[str]]:
    """(prefetched pages or None when no retrieval ran, pages found by the model's tool searches)."""
    prefetch: list[str] | None = None
    tools: list[str] = []
    for span in turn.answer_spans:
        pages = span["detail"].get("pages") or []
        if span["name"] == "answer.retrieve":
            prefetch = [*(prefetch or []), *pages]
        elif span["name"].startswith("answer.tool."):
            tools += pages
    return prefetch, tools


def wanted(case: dict[str, Any]) -> bool:
    return case.get("type") in TYPES and bool(case.get("source_urls"))


async def annotate(outcomes: list[CaseOutcome], resolver: PageResolver) -> dict[str, Any]:
    """Sets `turn.retrieval` on the first turn of every wanted case. Returns run-level notes."""
    unresolved = 0
    for co in outcomes:
        if not wanted(co.case) or not co.turns:
            continue
        turn = co.turns[0]
        gold = {norm_url(u) for u in co.case["source_urls"]}
        prefetch, tools = pages_of(turn)
        if turn.result is None or prefetch is None:  # blocked, templated or failed: nothing was retrieved
            turn.retrieval = {"ran": False, "lang": co.case.get("answer_lang")}
            continue
        resolved = await asyncio.gather(*(resolver.urls(p) for p in dict.fromkeys(prefetch + tools)))
        urls = dict(zip(dict.fromkeys(prefetch + tools), resolved, strict=True))
        if any(v is None for v in urls.values()):
            unresolved += sum(v is None for v in urls.values())
        rank = next((i + 1 for i, p in enumerate(prefetch) if gold & (urls[p] or set())), None)
        with_tools = rank is not None or any(gold & (urls[p] or set()) for p in tools)
        turn.retrieval = {"ran": True, "hit": rank is not None, "rank": rank, "hit_with_tools": with_tools,
                          "pages": len(prefetch), "tool_pages": len(tools), "lang": co.case.get("answer_lang"),
                          "unresolved": sum(v is None for v in urls.values())}
    return {"unresolved_pages": unresolved}


def reference(results_dir: Path) -> dict[str, Any] | None:
    """The last `knowledge-api eval` run's default variant on its eval split: {hit_at_5, n, run}."""
    if not results_dir.is_dir():
        return None
    for path in sorted(results_dir.glob("*.json"), reverse=True):
        try:
            summary = json.loads(path.read_text(encoding="utf-8")).get("summary", {})
        except (OSError, ValueError):
            continue
        row = (summary.get("eval") or {}).get(REFERENCE_VARIANT)
        if row and "hit@5" in row:
            return {"hit_at_5": row["hit@5"], "n": row.get("n"), "run": path.name}
    return None
