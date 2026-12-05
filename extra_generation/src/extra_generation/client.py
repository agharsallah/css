"""Calling extra_generation from another module (answer-engine, the orchestrator) over HTTP.

    from extra_generation.client import VisualService

    visuals = VisualService("http://127.0.0.1:8045")          # or EXTRA_GEN_URL
    result = visuals.generate({"text": answer.display_text, "locale": "gsw-BE", "form": "bar", "data": timeline})
    if result.ok:
        turn.visual = result.visual                            # -> web/: renderVisual(el, turn.visual)

It never raises: an unreachable service or a bad status is `ok: false, reason: "service_unavailable"`, because the
answer must never fail for want of a picture. Standard library + httpx only, so a caller can also copy this file.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from .models import VisualRequest, VisualResult

DEFAULT_URL = "http://127.0.0.1:8045"


class VisualService:
    def __init__(self, base_url: str | None = None, timeout: float = 60.0, client: httpx.Client | None = None):
        self.base_url = (base_url or os.environ.get("EXTRA_GEN_URL") or DEFAULT_URL).rstrip("/")
        self._http = client or httpx.Client(timeout=timeout)

    def generate(self, request: VisualRequest | dict[str, Any]) -> VisualResult:
        body = request.model_dump(exclude_none=True) if isinstance(request, VisualRequest) else request
        try:
            r = self._http.post(f"{self.base_url}/v1/visual", json=body)
            r.raise_for_status()
            return VisualResult.model_validate(r.json())
        except (httpx.HTTPError, ValueError) as exc:
            detail = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else str(exc)
            return VisualResult(ok=False, reason="service_unavailable", errors=[f"{type(exc).__name__}: {detail}"])

    def close(self) -> None:
        self._http.close()
