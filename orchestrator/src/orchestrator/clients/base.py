"""What every service client shares: one pooled httpx.AsyncClient, the timeout, one retry, typed errors.

Rules (the same for every service):
- one retry on a connection error only (the request never reached the service). Never on a timeout after the
  request was sent, never on 4xx or 5xx: those would repeat work (an Apertus call, a memory write) or a bug.
- every failure becomes a StepError(step, kind): the pipeline and the API never see an httpx exception.
- the response body is validated into a pydantic model; a body that does not fit is a `bad_response`.
- a circuit breaker per service (resilience.py): after N failed calls in a row the service is not called for a
  while; calls fail at once with `circuit_open`. Inside a turn, every call is limited to the time the turn has
  left (its deadline); a call cut by it fails with `deadline`.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterable, Callable, Mapping
from typing import Any, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..resilience import BreakerState, CircuitBreaker, current_deadline
from ..settings import ServiceSettings

ErrorKind = Literal["unreachable", "timeout", "http_4xx", "http_5xx", "bad_response", "cancelled", "internal",
                    "circuit_open", "deadline"]
# What says the service itself is not there (counted by its circuit breaker). A 4xx is an answer: not counted.
SERVICE_DOWN: frozenset[str] = frozenset({"unreachable", "timeout", "http_5xx"})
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
    breaker: BreakerState | None = None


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

    def __init__(self, http: httpx.AsyncClient, retries: int = 1, breaker: CircuitBreaker | None = None):
        self.http = http
        self.retries = retries
        self.breaker = breaker or CircuitBreaker(failures=0)  # none given: off (every call goes through)

    async def request(self, method: str, path: str, *, json: Any = None, content: Content | None = None,
                      params: Mapping[str, str] | None = None, headers: Mapping[str, str] | None = None,
                      timeout: float | None = None, stream: bool = False, allow_4xx: bool = False) -> httpx.Response:
        """Send one request; a 2xx response (or a 4xx with `allow_4xx`, for a proxy) or a StepError. The single
        place for retry, error mapping, the circuit breaker and the turn's deadline: the clients never see them.

        `content`: raw bytes, or a callable that returns the body for each attempt (a file read again, an upload
        stream), so a retry never sends a half-read stream. `stream=True`: the body is not read; the caller reads it
        and must close the response (`aclose`). An error response is closed here."""
        deadline = current_deadline()
        left = deadline.remaining() if deadline is not None else None
        if left is not None and left <= 0:  # the turn is out of time: not sent, not counted against the service
            raise StepError(self.step, "deadline")
        if not self.breaker.allow():  # the service failed again and again: fail at once, no network
            raise StepError(self.step, "circuit_open")
        try:
            async with asyncio.timeout(left):
                response = await self._send(method, path, json=json, content=content, params=params,
                                            headers=headers, timeout=timeout, stream=stream, allow_4xx=allow_4xx)
        except TimeoutError as exc:  # the turn's deadline cut this call (httpx's own timeouts are StepErrors)
            self.breaker.failure()  # it was in flight that long: as a timeout
            raise StepError(self.step, "deadline") from exc
        except StepError as exc:
            if exc.kind in SERVICE_DOWN:
                self.breaker.failure()
            else:  # it answered (a 4xx): alive
                self.breaker.success()
            raise
        except BaseException:  # cancelled (the client went away) or a bug: says nothing about the service
            self.breaker.release()
            raise
        self.breaker.success()
        return response

    async def _send(self, method: str, path: str, *, json: Any, content: Content | None,
                    params: Mapping[str, str] | None, headers: Mapping[str, str] | None, timeout: float | None,
                    stream: bool, allow_4xx: bool) -> httpx.Response:
        """One call with its retry and error mapping (`request` adds the breaker and the deadline)."""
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
        """GET `health_path` within `timeout`, with the breaker's state. Never raises: a dead service is `down`.
        The probe bypasses the breaker and never changes it: only real calls do."""
        started = time.perf_counter()
        breaker = self.breaker.snapshot()
        try:
            response = await self.http.get(self.health_path, timeout=timeout)
            body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        except (httpx.HTTPError, ValueError) as exc:
            return ServiceHealth(status="down", ms=_ms(started), detail={"error": type(exc).__name__},
                                 breaker=breaker)
        if response.status_code != 200:
            return ServiceHealth(status="down", ms=_ms(started), detail={"status_code": response.status_code},
                                 breaker=breaker)
        status = body.get("status", "ok") if isinstance(body, dict) else "ok"
        return ServiceHealth(status="ok" if status == "ok" else "degraded", ms=_ms(started),
                             detail=self.health_detail(body if isinstance(body, dict) else {}), breaker=breaker)

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        """What of the service's own /health body is worth showing (no secrets)."""
        return {k: body[k] for k in ("llm_configured",) if k in body}


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
