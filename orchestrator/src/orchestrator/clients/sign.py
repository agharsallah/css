"""sign-api (port 8050): the few endpoints the voicebot UI needs, relayed as they are.
Contract: sign-language/README.md (POST /v1/sign-in, POST /v1/compose, GET /v1/vocabulary)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from .base import ServiceClient


class SignClient(ServiceClient):
    step = "sign"

    async def forward(self, method: str, path: str, *, body: bytes | None = None,
                      params: Mapping[str, str] | None = None, content_type: str | None = None) -> httpx.Response:
        """sign-api's answer, 2xx or 4xx (its validation `detail` is what the sign UI shows). 5xx, down or slow:
        StepError."""
        headers = {"Content-Type": content_type} if content_type else None
        return await self.request(method, path, content=body or None, params=params, headers=headers, allow_4xx=True)

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        return {k: body[k] for k in ("locale", "composer") if k in body}
