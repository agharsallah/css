"""HTTP to the gateway, in one place: authentication, retries, streaming.

Nothing else in the package uses httpx directly, so changing the gateway (e.g. to a local vLLM for an air-gapped
setup) only touches LLM_BASE_URL, and a test can swap the whole network for a fake httpx client.

Retries: a timeout, a lost connection, a 429 (rate limit) or a 5xx is retried with exponential backoff and a
little random jitter (so several modules do not retry in lockstep), honouring the gateway's Retry-After header.
Any other error (400, 401, 404...) fails at once: retrying would give the same answer.
"""

import json
import logging
import random
import time
from collections.abc import Iterator
from typing import Any

import httpx

from .errors import ConfigError, GatewayError, UnavailableError
from .settings import ApertusSettings

log = logging.getLogger("apertus_client")

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_WAIT_SECONDS = 30.0


class Transport:
    def __init__(self, settings: ApertusSettings, http: httpx.Client | None = None):
        self.settings = settings
        self._http = http or httpx.Client(timeout=settings.timeout)

    def close(self) -> None:
        self._http.close()

    # ---------- one answer ----------

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST and return the JSON answer, retrying when the gateway is busy or down."""
        url, headers = self._prepare(path)
        problem = ""
        for attempt in range(1, self.settings.max_retries + 2):
            started = time.perf_counter()
            try:
                response = self._http.post(url, json=payload, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                problem, retry_after = type(exc).__name__, None
            else:
                self._log(path, payload, response.status_code, started)
                if response.status_code == 200:
                    return response.json()
                if response.status_code not in RETRY_STATUS:
                    raise GatewayError(response.status_code, _error_detail(response))
                problem, retry_after = f"HTTP {response.status_code}", response.headers.get("retry-after")
            self._wait_before_retry(attempt, problem, retry_after)
        raise UnavailableError(f"Apertus unavailable after {self.settings.max_retries + 1} attempts ({problem})")

    # ---------- streamed answer ----------

    def stream(self, path: str, payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
        """POST with stream=true and yield each server-sent event as a dict.

        Retried only until the first event arrives: after that, part of the answer is already out,
        and starting again would repeat it.
        """
        url, headers = self._prepare(path)
        payload = {**payload, "stream": True, "stream_options": {"include_usage": True}}
        problem = ""
        for attempt in range(1, self.settings.max_retries + 2):
            started = time.perf_counter()
            try:
                with self._http.stream("POST", url, json=payload, headers=headers) as response:
                    if response.status_code != 200:
                        response.read()
                        self._log(path, payload, response.status_code, started)
                        if response.status_code not in RETRY_STATUS:
                            raise GatewayError(response.status_code, _error_detail(response))
                        problem = f"HTTP {response.status_code}"
                        retry_after = response.headers.get("retry-after")
                    else:
                        self._log(path, payload, 200, started)
                        yield from _server_sent_events(response.iter_lines())
                        return
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                problem, retry_after = type(exc).__name__, None
            self._wait_before_retry(attempt, problem, retry_after)
        raise UnavailableError(f"Apertus unavailable after {self.settings.max_retries + 1} attempts ({problem})")

    # ---------- helpers ----------

    def _prepare(self, path: str) -> tuple[str, dict[str, str]]:
        if not self.settings.configured:
            raise ConfigError("Apertus is not configured: set LLM_API_KEY (and LLM_BASE_URL) in .env")
        return self.settings.base_url + path, {"Authorization": f"Bearer {self.settings.api_key}"}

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
    def _log(path: str, payload: dict[str, Any], status: int, started: float) -> None:
        # Model, status and time only: never the messages, they can contain customer text.
        log.debug("POST %s model=%s status=%s %.0f ms", path, payload.get("model"), status,
                  (time.perf_counter() - started) * 1000)


def _error_detail(response: httpx.Response) -> str:
    """The gateway's own explanation, shortened. It describes the request, it does not echo the messages."""
    try:
        error = response.json().get("error")
        if isinstance(error, dict):
            return str(error.get("message", error))[:300]
        if error:
            return str(error)[:300]
    except (ValueError, AttributeError):
        pass
    return response.text[:300]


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
