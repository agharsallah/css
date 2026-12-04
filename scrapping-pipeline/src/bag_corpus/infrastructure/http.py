"""A deliberately slow HTTP client: the only way this project talks to the network.

Politeness rules, all enforced here so no caller can forget them:
- one request at a time (no concurrency), at most ``requests_per_second`` per host, with ±25 % jitter;
- robots.txt is read once per origin; a disallowed URL is not fetched, and a ``Crawl-delay`` slows us further;
- 429 and 5xx are retried with exponential backoff, honouring ``Retry-After`` (capped);
- after ``abort_after_consecutive_errors`` failures in a row the client raises ``SiteUnavailable``: the run
  stops instead of hammering a site that is down or blocking us;
- every request (including retries and robots.txt) is reported to ``on_fetch`` for the audit log.
"""

from __future__ import annotations

import random
import time
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx
import structlog

from bag_corpus.domain.model import DocumentRef, FetchedFile, FetchOutcome, sha256_bytes
from bag_corpus.domain.ports import FetchDisallowed, SiteUnavailable

log = structlog.get_logger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER = 120.0


class Disallowed(FetchDisallowed):
    pass


@dataclass(slots=True)
class FetchResult:
    url: str
    status: int
    content: bytes
    headers: httpx.Headers
    elapsed_ms: int

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self):  # noqa: ANN201
        import json

        return json.loads(self.content)

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class PoliteClient:
    def __init__(
        self,
        *,
        user_agent: str,
        requests_per_second: float = 1.0,
        timeout: float = 30.0,
        max_retries: int = 4,
        respect_robots: bool = True,
        abort_after_consecutive_errors: int = 25,
        on_fetch: Callable[[dict], None] | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: float = 0.25,
    ) -> None:
        self._client = httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)),
            headers={"User-Agent": user_agent, "Accept-Language": "de,fr;q=0.9,it;q=0.8,en;q=0.7"},
            transport=transport,
        )
        self.user_agent = user_agent
        self.min_interval = 1.0 / requests_per_second
        self.max_retries = max_retries
        self.respect_robots = respect_robots
        self.abort_after = abort_after_consecutive_errors
        self.on_fetch = on_fetch
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._next_slot: dict[str, float] = {}
        self._host_interval: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.consecutive_errors = 0
        self.requests_made = 0
        self.bytes_received = 0
        self.run_id: int | None = None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------ public
    def get(self, url: str, *, purpose: str, headers: dict | None = None, retry: bool = True) -> FetchResult:
        """GET with politeness. Returns any final status (404, 304 included); raises only on transport failure
        after retries, on a robots.txt disallow, or when the circuit breaker opens."""
        self._check_robots(url)
        attempts = self.max_retries + 1 if retry else 1
        last_exc: Exception | None = None
        for attempt in range(1, attempts + 1):
            self._wait_for_slot(url)
            started = self._clock()
            try:
                response = self._client.get(url, headers=headers)
                content = response.content
            except httpx.HTTPError as exc:
                last_exc = exc
                self._report(url, purpose, None, "error", 0, started, attempt, f"{type(exc).__name__}: {exc}")
                if attempt < attempts:
                    self._backoff(attempt, None)
                    continue
                self._failure()
                raise
            result = FetchResult(str(response.url), response.status_code, content, response.headers,
                                 int((self._clock() - started) * 1000))
            if response.status_code in RETRY_STATUSES and attempt < attempts:
                self._report(url, purpose, result.status, "retry", len(content), started, attempt, None)
                self._backoff(attempt, response.headers.get("Retry-After"))
                continue
            outcome = ("ok" if result.ok else "not_modified" if result.status == 304
                       else "not_found" if result.status in (404, 410) else "error")
            self._report(url, purpose, result.status, outcome, len(content), started, attempt, None)
            if outcome == "error":
                self._failure()
            else:
                self.consecutive_errors = 0
            return result
        assert last_exc is not None  # pragma: no cover - loop always returns or raises
        raise last_exc

    # ------------------------------------------------------------ politeness
    def _host(self, url: str) -> str:
        return urlsplit(url).netloc

    def _wait_for_slot(self, url: str) -> None:
        host = self._host(url)
        now = self._clock()
        slot = self._next_slot.get(host, now)
        if slot > now:
            self._sleep(slot - now)
        interval = self._host_interval.get(host, self.min_interval)
        jitter = interval * self._jitter * (2 * random.random() - 1)
        self._next_slot[host] = max(now, slot) + interval + jitter

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        wait = min(2 ** attempt + random.random(), 60.0)
        if retry_after:
            parsed = _parse_retry_after(retry_after)
            if parsed is not None:
                wait = max(wait, min(parsed, MAX_RETRY_AFTER))
        log.warning("http.backoff", seconds=round(wait, 1), attempt=attempt)
        self._sleep(wait)

    def _failure(self) -> None:
        self.consecutive_errors += 1
        if self.consecutive_errors >= self.abort_after:
            raise SiteUnavailable(f"{self.consecutive_errors} failed requests in a row: stopping to spare the site")

    def _check_robots(self, url: str) -> None:
        if not self.respect_robots:
            return
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            self._robots[origin] = self._load_robots(origin)
        rp = self._robots[origin]
        if rp is None:
            return
        if not rp.can_fetch(self.user_agent, url):
            raise Disallowed(f"robots.txt disallows {url}")

    def _load_robots(self, origin: str) -> urllib.robotparser.RobotFileParser | None:
        url = f"{origin}/robots.txt"
        self._wait_for_slot(url)
        started = self._clock()
        try:
            response = self._client.get(url)
        except httpx.HTTPError as exc:
            self._report(url, "robots", None, "error", 0, started, 1, str(exc))
            return None
        self._report(url, "robots", response.status_code, "ok" if response.is_success else "not_found",
                     len(response.content), started, 1, None)
        if not response.is_success:
            return None   # no robots.txt: everything allowed (RFC 9309)
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(response.text.splitlines())
        delay = rp.crawl_delay(self.user_agent)
        if delay:
            host = urlsplit(origin).netloc
            self._host_interval[host] = max(self.min_interval, float(delay))
            log.info("robots.crawl_delay", host=host, seconds=float(delay))
        return rp

    def _report(self, url: str, purpose: str, status: int | None, outcome: str, size: int, started: float,
                attempt: int, error: str | None) -> None:
        self.requests_made += 1
        self.bytes_received += size
        elapsed = int((self._clock() - started) * 1000)
        log.debug("http.fetch", url=url, purpose=purpose, status=status, outcome=outcome, bytes=size, ms=elapsed)
        if self.on_fetch:
            self.on_fetch({"run_id": self.run_id, "at": datetime.now(UTC), "url": url, "purpose": purpose,
                           "status": status, "outcome": outcome, "bytes": size, "elapsed_ms": elapsed,
                           "attempt": attempt, "error": error})


def _parse_retry_after(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())


def fetch_file(http: PoliteClient, ref: DocumentRef, *, etag: str | None, last_modified: str | None) -> FetchedFile:
    """A linked file by plain (conditional) GET: any site's documents download the same way."""
    headers = {}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    r = http.get(ref.download_url, purpose="document", headers=headers or None)
    if r.status == 304:
        return FetchedFile(ref, FetchOutcome.NOT_MODIFIED, etag=etag, last_modified=last_modified)
    if r.status in (404, 410):
        return FetchedFile(ref, FetchOutcome.NOT_FOUND)
    if not r.ok:
        return FetchedFile(ref, FetchOutcome.ERROR)
    return FetchedFile(ref, FetchOutcome.OK, content=r.content, sha256=sha256_bytes(r.content),
                       etag=r.headers.get("etag"), last_modified=r.headers.get("last-modified"))
