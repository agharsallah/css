"""The orchestrator's HTTP API, as this server uses it. Nothing else is called: the raw question never reaches a
service before privacy-filter, exactly as for the browser."""

from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

DEFAULT_URL = "http://127.0.0.1:8060"
# The orchestrator's own turn deadline is 60 s; leave it room to answer with its reviewed message.
DEFAULT_TIMEOUT_S = 75.0

StageCallback = Callable[[str], Awaitable[None]]


class OrchestratorError(Exception):
    """The orchestrator could not be reached or answered with an error. `code` is stable, the message is English."""

    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.status = status


class Orchestrator:
    def __init__(self, base_url: str | None = None, *, timeout_s: float | None = None,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = (base_url or os.environ.get("ORCHESTRATOR_URL") or DEFAULT_URL).rstrip("/")
        timeout = timeout_s or float(os.environ.get("CSS_MCP_TIMEOUT_S") or DEFAULT_TIMEOUT_S)
        self._http = httpx.AsyncClient(base_url=self.base_url, timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def turn(self, body: dict[str, Any], on_stage: StageCallback | None = None) -> dict[str, Any]:
        """POST /v1/turn as Server-Sent Events: `stage` events (privacy, guard, answer) go to `on_stage`, the
        `result` event is returned. A failed step is still a result (fallback: true, a reviewed message)."""
        try:
            async with self._http.stream("POST", "/v1/turn", json=body,
                                         headers={"Accept": "text/event-stream"}) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    raise _http_error(resp)
                if "text/event-stream" not in resp.headers.get("content-type", ""):
                    await resp.aread()
                    return resp.json()
                event, data = "message", []
                async for line in resp.aiter_lines():
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data.append(line[5:].strip())
                    elif not line and data:
                        payload = json.loads("\n".join(data))
                        if event == "result":
                            return payload
                        if event == "error":
                            err = payload.get("error", payload)
                            raise OrchestratorError(err.get("kind", "internal"),
                                                    f"turn failed at step {err.get('step')}: {err.get('kind')}")
                        if event == "stage" and on_stage:
                            await on_stage(payload.get("stage", ""))
                        event, data = "message", []
        except httpx.TimeoutException as exc:
            raise OrchestratorError("timeout", "the orchestrator did not answer in time") from exc
        except httpx.TransportError as exc:
            raise OrchestratorError("unreachable", f"orchestrator unreachable at {self.base_url}") from exc
        raise OrchestratorError("bad_response", "the turn stream ended without a result")

    async def get(self, path: str, **params: Any) -> Any:
        return await self._request("GET", path, params={k: v for k, v in params.items() if v is not None})

    async def delete(self, path: str) -> None:
        await self._request("DELETE", path)

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            resp = await self._http.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise OrchestratorError("timeout", "the orchestrator did not answer in time") from exc
        except httpx.TransportError as exc:
            raise OrchestratorError("unreachable", f"orchestrator unreachable at {self.base_url}") from exc
        if resp.status_code >= 400:
            raise _http_error(resp)
        return resp.json() if resp.content else None


def _http_error(resp: httpx.Response) -> OrchestratorError:
    if resp.status_code == 404:
        return OrchestratorError("not_found", "not found", resp.status_code)
    if resp.status_code == 422:
        return OrchestratorError("invalid_request", f"rejected by the orchestrator: {resp.text[:300]}", 422)
    return OrchestratorError("http_error", f"orchestrator answered HTTP {resp.status_code}", resp.status_code)
