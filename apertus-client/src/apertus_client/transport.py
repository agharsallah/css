"""HTTP to the gateway, in one place: authentication, retries, streaming, error codes.

Nothing else in the package uses httpx directly, so changing the gateway (e.g. to a local vLLM for an air-gapped
setup) only touches LLM_BASE_URL, and a test can swap the whole network for a fake httpx client.

Retries: a timeout, a lost connection, a 429 (rate limit) or a 5xx is retried with exponential backoff and a
little random jitter (so several modules do not retry in lockstep), honouring the gateway's Retry-After header.
Any other error (400, 401, 404...) fails at once: retrying would give the same answer. So does a used-up budget,
credit or daily/monthly quota (402, 429 *_quota_exceeded): it resets in hours or days, not seconds.

Keera error codes and headers: https://docs.keera.ch/reference/errors and https://docs.keera.ch/use/api
"""

import json
import logging
import random
import time
from collections.abc import Callable, Iterator
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import httpx

from .errors import QUOTA_CODES, ConfigError, ContextLengthError, GatewayError, QuotaError, UnavailableError
from .messages import GatewayMeta
from .settings import ApertusSettings

log = logging.getLogger("apertus_client")

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_WAIT_SECONDS = 30.0

try:
    CLIENT_NAME = f"apertus-client/{version('apertus-client')}"
except PackageNotFoundError:  # running from a source tree that is not installed
    CLIENT_NAME = "apertus-client"


class Transport:
    def __init__(self, settings: ApertusSettings, http: httpx.Client | None = None):
        self.settings = settings
        self._http = http or httpx.Client(timeout=settings.timeout)

    def close(self) -> None:
        self._http.close()

    # ---------- one answer ----------

    def post(
        self, path: str, payload: dict[str, Any], session: str | None = None
    ) -> tuple[dict[str, Any], GatewayMeta]:
        """POST and return the JSON answer and the gateway's headers, retrying when the gateway is busy or down."""
        return self.request("POST", path, payload, session)

    def get(self, path: str) -> tuple[dict[str, Any], GatewayMeta]:
        return self.request("GET", path)

    def request(
        self, method: str, path: str, payload: dict[str, Any] | None = None, session: str | None = None
    ) -> tuple[dict[str, Any], GatewayMeta]:
        url, headers = self._prepare(path, session)
        problem = ""
        for attempt in range(1, self.settings.max_retries + 2):
            started = time.perf_counter()
            try:
                response = self._http.request(method, url, json=payload, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                problem, retry_after = type(exc).__name__, None
            else:
                self._log(method, path, payload, response, started)
                if response.status_code == 200:
                    return response.json(), GatewayMeta.from_headers(response.headers)
                problem = _raise_unless_retryable(response)
                retry_after = response.headers.get("retry-after")
            self._wait_before_retry(attempt, problem, retry_after)
        raise UnavailableError(f"Apertus unavailable after {self.settings.max_retries + 1} attempts ({problem})")

    # ---------- streamed answer ----------

    def stream(
        self,
        path: str,
        payload: dict[str, Any],
        session: str | None = None,
        on_meta: Callable[[GatewayMeta], None] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """POST with stream=true and yield each server-sent event as a dict.

        Retried only until the first event arrives: after that, part of the answer is already out,
        and starting again would repeat it. `on_meta` receives the gateway's headers once the stream starts.
        """
        url, headers = self._prepare(path, session)
        payload = {**payload, "stream": True, "stream_options": {"include_usage": True}}
        problem = ""
        for attempt in range(1, self.settings.max_retries + 2):
            started = time.perf_counter()
            try:
                with self._http.stream("POST", url, json=payload, headers=headers) as response:
                    self._log("POST", path, payload, response, started)
                    if response.status_code != 200:
                        response.read()
                        problem = _raise_unless_retryable(response)
                        retry_after = response.headers.get("retry-after")
                    else:
                        if on_meta:
                            on_meta(GatewayMeta.from_headers(response.headers))
                        yield from _server_sent_events(response.iter_lines())
                        return
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                problem, retry_after = type(exc).__name__, None
            self._wait_before_retry(attempt, problem, retry_after)
        raise UnavailableError(f"Apertus unavailable after {self.settings.max_retries + 1} attempts ({problem})")

    # ---------- helpers ----------

    def _prepare(self, path: str, session: str | None) -> tuple[str, dict[str, str]]:
        if not self.settings.configured:
            raise ConfigError("Apertus is not configured: set LLM_API_KEY (and LLM_BASE_URL) in .env")
        headers = {"Authorization": f"Bearer {self.settings.api_key}", "X-Keera-Client": CLIENT_NAME}
        if session:
            headers["X-Keera-Session"] = session  # groups a conversation's requests in the gateway's logs
        return self.settings.base_url + path, headers

    def _wait_before_retry(self, attempt: int, problem: str, retry_after: str | None) -> None:
        if attempt > self.settings.max_retries:
            return  # no retry left: the caller raises
        wait = 2 ** (attempt - 1) + random.uniform(0, 0.25)  # 1 s, 2 s, 4 s... plus jitter
        if retry_after and retry_after.replace(".", "", 1).isdigit():
            wait = max(wait, float(retry_after))
        wait = min(wait, MAX_WAIT_SECONDS)
        attempts = self.settings.max_retries + 1
        log.warning("Apertus %s (attempt %d/%d), retrying in %.1f s", problem, attempt, attempts, wait)
        time.sleep(wait)

    @staticmethod
    def _log(method: str, path: str, payload: dict[str, Any] | None, response: httpx.Response, started: float) -> None:
        # Model, status, request id and time only: never the messages, they can contain customer text.
        log.debug("%s %s model=%s status=%s request=%s %.0f ms", method, path, (payload or {}).get("model"),
                  response.status_code, response.headers.get("x-request-id"), (time.perf_counter() - started) * 1000)


def _raise_unless_retryable(response: httpx.Response) -> str:
    """Raise the right error for a failed response, or return a short description if it is worth retrying."""
    status = response.status_code
    code, detail = _error_code_and_detail(response)
    request_id = response.headers.get("x-request-id")
    if status == 402 or code in QUOTA_CODES:
        raise QuotaError(status, detail, code, request_id)
    if code == "context_length_exceeded":
        raise ContextLengthError(status, detail, code, request_id)
    if status not in RETRY_STATUS:
        raise GatewayError(status, detail, code, request_id)
    return f"HTTP {status}" + (f" {code}" if code else "")


def _error_code_and_detail(response: httpx.Response) -> tuple[str | None, str]:
    """The gateway's error code and explanation, shortened. It describes the request, it does not echo the messages.

    OpenAI-style bodies: {"error": {"message": ..., "code": ...}}. Anthropic-style: {"error": {"type": ...}}.
    """
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return None, response.text[:300]
    if isinstance(error, dict):
        code = error.get("code") or error.get("type")
        return (str(code) if code else None), str(error.get("message", error))[:300]
    if error:
        return None, str(error)[:300]
    return None, response.text[:300]


def _server_sent_events(lines: Iterator[str]) -> Iterator[dict[str, Any]]:
    """Parse 'data: {...}' lines; stop at 'data: [DONE]'."""
    for line in lines:
        if not line.startswith("data:"):
            continue  # blank lines and ': keep-alive' comments
        data = line[5:].strip()
        if data == "[DONE]":
            return
        if data:
            yield json.loads(data)
