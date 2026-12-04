"""Python client for other modules (answer-engine, eval scripts).

```python
from knowledge_api.client import KnowledgeClient

with KnowledgeClient() as kc:                      # KNOWLEDGE_API_URL, KNOWLEDGE_API_KEY from the environment
    res = kc.search("Franchise wechseln Frist", lang="fr", top_k=5)
    for p in res.results:
        print(p.title, p.url_in_lang)
    doc = kc.read_document(res.results[0].content_id, lang="fr")
    tools = kc.tools()                              # OpenAI tool schemas for the LLM
    out = kc.call_tool("search", {"query": "Prämienverbilligung"})   # dispatch an LLM tool call
```
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any

import httpx

from .domain.models import DocumentResponse, Health, SearchResponse

DEFAULT_URL = "http://127.0.0.1:8030"


class KnowledgeAPIError(RuntimeError):
    """A non-2xx answer; ``problem`` is the RFC 9457 body (``title``, ``detail``, ``status``)."""

    def __init__(self, status: int, problem: dict[str, Any]) -> None:
        self.status = status
        self.problem = problem
        super().__init__(f"{status} {problem.get('title', '')}: {problem.get('detail', '')}".strip())


class KnowledgeClient:
    """Synchronous HTTP client of the knowledge API (httpx)."""

    def __init__(self, base_url: str | None = None, *, api_key: str | None = None, timeout: float = 15.0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = (base_url or os.environ.get("KNOWLEDGE_API_URL") or DEFAULT_URL).rstrip("/")
        key = api_key if api_key is not None else os.environ.get("KNOWLEDGE_API_KEY")
        headers = {"X-API-Key": key} if key else {}
        self._http = httpx.Client(base_url=self.base_url, headers=headers, timeout=timeout, transport=transport)

    def __enter__(self) -> KnowledgeClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _check(self, r: httpx.Response) -> httpx.Response:
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {"title": r.reason_phrase, "detail": r.text[:200]}
            raise KnowledgeAPIError(r.status_code, body if isinstance(body, dict) else {"detail": str(body)})
        return r

    def search(self, query: str, *, lang: str | None = None, top_k: int = 5, max_chars: int = 6000,
               sites: list[str] | None = None, content_types: list[str] | None = None, mode: str = "hybrid",
               insurance_focus: bool = True, expand_context: bool = True, exclude_ids: list[str] | None = None,
               published_after: date | str | None = None, **extra: Any) -> SearchResponse:
        """``POST /v1/search``. Extra keyword arguments are sent as is (e.g. ``rerank=True``)."""
        body: dict[str, Any] = {"query": query, "lang": lang, "top_k": top_k, "max_chars": max_chars,
                                "sites": sites, "content_types": content_types, "mode": mode,
                                "insurance_focus": insurance_focus, "expand_context": expand_context,
                                "exclude_ids": exclude_ids or [],
                                "published_after": str(published_after) if published_after else None, **extra}
        return SearchResponse.model_validate(self._check(self._http.post("/v1/search", json=body)).json())

    def read_document(self, content_id: str, *, lang: str | None = None, section: str | None = None,
                      max_chars: int = 6000) -> DocumentResponse:
        """``GET /v1/documents/{content_id}``."""
        params = {k: v for k, v in {"lang": lang, "section": section, "max_chars": max_chars}.items() if v}
        r = self._http.get(f"/v1/documents/{content_id}", params=params)
        return DocumentResponse.model_validate(self._check(r).json())

    def tools(self) -> list[dict[str, Any]]:
        """``GET /v1/tools``: the OpenAI tool schemas to pass to the LLM."""
        return self._check(self._http.get("/v1/tools")).json()

    def health(self) -> Health:
        return Health.model_validate(self._check(self._http.get("/health")).json())

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Execute an LLM tool call (``search`` or ``read_document``) and return the JSON to give back to it."""
        if name == "search":
            return self.search(**arguments).model_dump(mode="json")
        if name == "read_document":
            args = dict(arguments)
            return self.read_document(args.pop("content_id"), **args).model_dump(mode="json")
        raise ValueError(f"unknown tool {name!r}")
