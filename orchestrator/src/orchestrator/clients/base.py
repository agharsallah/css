"""What every service client shares: one pooled httpx.AsyncClient, the timeout, one retry, typed errors.

Rules (the same for every service):
- one retry on a connection error only (the request never reached the service). Never on a timeout after the
  request was sent, never on 4xx or 5xx: those would repeat work (an Apertus call, a memory write) or a bug.
- every failure becomes a StepError(step, kind): the pipeline and the API never see an httpx exception.
- the response body is validated into a pydantic model; a body that does not fit is a `bad_response`.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterable, Callable, Mapping
from typing import Any, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..settings import ServiceSettings

ErrorKind = Literal["unreachable", "timeout", "http_4xx", "http_5xx", "bad_response", "cancelled", "internal"]
M = TypeVar("M", bound=BaseModel)
Content = bytes | Callable[[], bytes | AsyncIterable[bytes]]


class StepError(Exception):
    """A step of the turn failed. `kind` says how; `status` is the HTTP status when there was one.
    The message never contains user text."""

    def __init__(self, step: str, kind: ErrorKind, status: int | None = None, detail: str = ""):
        self.step, self.kind, self.status, self.detail = step, kind, status, detail
        super().__init__(f"{step}: {kind}" + (f" ({status})" if status else "") + (f" {detail}" if detail else ""))


class ServiceHealth(BaseModel):
    status: Literal["ok", "degraded", "down"]
    ms: int
    detail: dict[str, Any] = {}


def build_http(settings: ServiceSettings, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """The one connection pool for a service, created in the app's lifespan and closed with it."""
    return httpx.AsyncClient(
        base_url=settings.url,
        timeout=httpx.Timeout(settings.timeout, connect=settings.connect_timeout),
        limits=httpx.Limits(max_connections=settings.max_connections,
                            max_keepalive_connections=settings.max_connections),
        transport=transport,
    )


class ServiceClient:
    """Base of the per-service clients. `step` names the service in errors and traces."""

    step: str = "service"
    health_path: str = "/health"

    def __init__(self, http: httpx.AsyncClient, retries: int = 1):
        self.http = http
        self.retries = retries

    async def request(self, method: str, path: str, *, json: Any = None, content: Content | None = None,
                      params: Mapping[str, str] | None = None, headers: Mapping[str, str] | None = None,
                      timeout: float | None = None, stream: bool = False, allow_4xx: bool = False) -> httpx.Response:
        """Send one request; a 2xx response (or a 4xx with `allow_4xx`, for a proxy) or a StepError. Single place
        for retry and error mapping, so later steps can add a circuit breaker or a deadline here without touching
        the clients.

        `content`: raw bytes, or a callable that returns the body for each attempt (a file read again, an upload
        stream), so a retry never sends a half-read stream. `stream=True`: the body is not read; the caller reads it
        and must close the response (`aclose`). An error response is closed here."""
        extra: dict[str, Any] = {} if timeout is None else {"timeout": timeout}
        for attempt in range(self.retries + 1):
            body = content() if callable(content) else content
            try:
                req = self.http.build_request(method, path, json=json, content=body, params=params,
                                              headers=headers, **extra)
                response = await self.http.send(req, stream=stream)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                if attempt < self.retries:
                    continue
                raise StepError(self.step, "unreachable", detail=type(exc).__name__) from exc
            except httpx.TimeoutException as exc:
                raise StepError(self.step, "timeout", detail=type(exc).__name__) from exc
            except httpx.TransportError as exc:  # connection dropped mid-request: not retried (may have run)
                raise StepError(self.step, "unreachable", detail=type(exc).__name__) from exc
            except httpx.StreamError as exc:  # a one-shot body was already read by an earlier attempt
                raise StepError(self.step, "unreachable", detail=type(exc).__name__) from exc
            status = response.status_code
            if status >= 500 or (status >= 400 and not allow_4xx):
                if stream:
                    await response.aclose()
                raise StepError(self.step, "http_5xx" if status >= 500 else "http_4xx", status=status)
            return response
        raise AssertionError("unreachable")  # pragma: no cover

    async def post_model(self, path: str, payload: BaseModel, result: type[M]) -> M:
        response = await self.request("POST", path, json=payload.model_dump(mode="json", exclude_none=True))
        return self.parse(response, result)

    def parse(self, response: httpx.Response, result: type[M]) -> M:
        try:
            return result.model_validate_json(response.content)
        except ValidationError as exc:
            raise StepError(self.step, "bad_response", status=response.status_code,
                            detail=f"{exc.error_count()} validation errors") from exc

    async def health(self, timeout: float) -> ServiceHealth:
        """GET `health_path` within `timeout`. Never raises: a dead service is `down`."""
        started = time.perf_counter()
        try:
            response = await self.http.get(self.health_path, timeout=timeout)
            body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        except (httpx.HTTPError, ValueError) as exc:
            return ServiceHealth(status="down", ms=_ms(started), detail={"error": type(exc).__name__})
        if response.status_code != 200:
            return ServiceHealth(status="down", ms=_ms(started), detail={"status_code": response.status_code})
        status = body.get("status", "ok") if isinstance(body, dict) else "ok"
        return ServiceHealth(status="ok" if status == "ok" else "degraded", ms=_ms(started),
                             detail=self.health_detail(body if isinstance(body, dict) else {}))

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        """What of the service's own /health body is worth showing (no secrets)."""
        return {k: body[k] for k in ("llm_configured",) if k in body}


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
