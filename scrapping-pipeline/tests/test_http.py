"""PoliteClient: rate limit, robots.txt, retries and the circuit breaker, against httpx.MockTransport and a fake
clock (sleeping advances the clock, so no test waits)."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from bag_corpus.domain.ports import FetchDisallowed, SiteUnavailable
from bag_corpus.infrastructure.http import MAX_RETRY_AFTER, Disallowed, PoliteClient

SITE = "https://www.bag.admin.ch"


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Server:
    """Answers from a queue of responses per path; records (path, time) for every request it receives."""

    def __init__(self, clock: FakeClock, robots: str | None = None) -> None:
        self.clock = clock
        self.robots = robots
        self.responses: dict[str, list[httpx.Response | Exception]] = {}
        self.received: list[tuple[str, float]] = []

    def queue(self, path: str, *responses: httpx.Response | Exception) -> None:
        self.responses.setdefault(path, []).extend(responses)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.received.append((request.url.path, self.clock()))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=self.robots) if self.robots is not None else httpx.Response(404)
        queue = self.responses.get(request.url.path) or [httpx.Response(200, text="ok")]
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def times(self, path: str) -> list[float]:
        return [t for p, t in self.received if p == path]


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_client(clock: FakeClock) -> Callable[..., tuple[PoliteClient, Server]]:
    clients: list[PoliteClient] = []

    def make(*, robots: str | None = None, respect_robots: bool = True, **kwargs) -> tuple[PoliteClient, Server]:
        server = Server(clock, robots)
        options = {"requests_per_second": 2.0, "max_retries": 2, "abort_after_consecutive_errors": 25} | kwargs
        client = PoliteClient(user_agent="bag-corpus-test/1.0", transport=httpx.MockTransport(server),
                              sleep=clock.sleep, clock=clock, jitter=0.0, respect_robots=respect_robots, **options)
        clients.append(client)
        return client, server

    yield make
    for c in clients:
        c.close()


# ---------------------------------------------------------------- rate limit
def test_requests_to_one_host_are_spaced_by_the_minimum_interval(make_client, clock) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False, requests_per_second=2.0)

    client.get(f"{SITE}/de/page", purpose="page")
    client.get(f"{SITE}/de/page", purpose="page")
    client.get(f"{SITE}/de/page", purpose="page")

    assert clock.sleeps == [0.5, 0.5]
    assert server.times("/de/page") == [1000.0, 1000.5, 1001.0]


def test_time_already_elapsed_counts_towards_the_interval(make_client, clock) -> None:  # noqa: ANN001
    client, _ = make_client(respect_robots=False, requests_per_second=1.0)

    client.get(f"{SITE}/a", purpose="page")
    clock.advance(0.75)
    client.get(f"{SITE}/b", purpose="page")
    clock.advance(5.0)
    client.get(f"{SITE}/c", purpose="page")

    assert clock.sleeps == [pytest.approx(0.25)]


def test_different_hosts_do_not_wait_for_each_other(make_client, clock) -> None:  # noqa: ANN001
    client, _ = make_client(respect_robots=False)

    client.get(f"{SITE}/x", purpose="page")
    client.get("https://d-nsbc-p.admin.ch/v1/search", purpose="news-search")

    assert clock.sleeps == []


# ---------------------------------------------------------------- robots.txt
def test_robots_disallow_raises_without_requesting_the_url(make_client) -> None:  # noqa: ANN001
    client, server = make_client(robots="User-agent: *\nDisallow: /private/\n")

    with pytest.raises(Disallowed) as excinfo:
        client.get(f"{SITE}/private/report.pdf", purpose="document")

    assert isinstance(excinfo.value, FetchDisallowed)
    assert [p for p, _ in server.received] == ["/robots.txt"]


def test_robots_allows_other_paths_and_is_read_once_per_origin(make_client) -> None:  # noqa: ANN001
    client, server = make_client(robots="User-agent: *\nDisallow: /private/\n")

    client.get(f"{SITE}/de/a", purpose="page")
    client.get(f"{SITE}/de/b", purpose="page")

    assert [p for p, _ in server.received] == ["/robots.txt", "/de/a", "/de/b"]


def test_robots_crawl_delay_slows_requests_to_that_host(make_client) -> None:  # noqa: ANN001
    client, server = make_client(robots="User-agent: *\nCrawl-delay: 5\n", requests_per_second=2.0)

    client.get(f"{SITE}/de/page", purpose="page")
    client.get(f"{SITE}/de/page", purpose="page")
    client.get(f"{SITE}/de/page", purpose="page")

    times = server.times("/de/page")
    assert [b - a for a, b in zip(times, times[1:], strict=False)] == [5.0, 5.0]


def test_missing_robots_txt_allows_everything(make_client) -> None:  # noqa: ANN001
    client, _ = make_client(robots=None)

    assert client.get(f"{SITE}/private/x", purpose="page").status == 200


# ---------------------------------------------------------------- retries
def test_503_is_retried_and_retry_after_is_honoured(make_client, clock) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False)
    server.queue("/de/page", httpx.Response(503, headers={"Retry-After": "7"}), httpx.Response(200, text="hello"))

    result = client.get(f"{SITE}/de/page", purpose="page")

    assert (result.status, result.text) == (200, "hello")
    assert 7.0 in clock.sleeps
    assert len(server.times("/de/page")) == 2


def test_retry_after_is_capped(make_client, clock) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False)
    server.queue("/x", httpx.Response(429, headers={"Retry-After": "86400"}), httpx.Response(200))

    client.get(f"{SITE}/x", purpose="page")

    assert max(clock.sleeps) == MAX_RETRY_AFTER


def test_backoff_without_retry_after_grows_exponentially(make_client, clock) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False, requests_per_second=100.0, max_retries=2)
    server.queue("/x", httpx.Response(502), httpx.Response(502), httpx.Response(200))

    client.get(f"{SITE}/x", purpose="page")

    backoffs = [s for s in clock.sleeps if s >= 1]
    assert len(backoffs) == 2
    assert 2 <= backoffs[0] < 3 and 4 <= backoffs[1] < 5


def test_when_retries_run_out_the_last_status_is_returned(make_client) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False, max_retries=2)
    server.queue("/x", httpx.Response(503))

    result = client.get(f"{SITE}/x", purpose="page")

    assert result.status == 503
    assert len(server.times("/x")) == 3


def test_404_is_returned_without_retry(make_client) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False)
    server.queue("/gone", httpx.Response(404))

    assert client.get(f"{SITE}/gone", purpose="page").status == 404
    assert len(server.times("/gone")) == 1


# ---------------------------------------------------------------- circuit breaker
def test_consecutive_failures_open_the_circuit(make_client) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False, max_retries=0, abort_after_consecutive_errors=3)
    server.queue("/x", httpx.Response(500))

    client.get(f"{SITE}/x", purpose="page")
    client.get(f"{SITE}/x", purpose="page")
    with pytest.raises(SiteUnavailable):
        client.get(f"{SITE}/x", purpose="page")


def test_a_successful_answer_resets_the_failure_count(make_client) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False, max_retries=0, abort_after_consecutive_errors=3)
    server.queue("/x", httpx.Response(500), httpx.Response(500), httpx.Response(404), httpx.Response(500),
                 httpx.Response(500))

    statuses = [client.get(f"{SITE}/x", purpose="page").status for _ in range(5)]

    assert statuses == [500, 500, 404, 500, 500]


def test_transport_errors_are_retried_then_raised_and_count_towards_the_circuit(make_client) -> None:  # noqa: ANN001
    client, server = make_client(respect_robots=False, max_retries=1, abort_after_consecutive_errors=2)
    server.queue("/x", httpx.ConnectError("refused"))

    with pytest.raises(httpx.ConnectError):
        client.get(f"{SITE}/x", purpose="page")
    with pytest.raises(SiteUnavailable):
        client.get(f"{SITE}/x", purpose="page")
    assert len(server.times("/x")) == 4


# ---------------------------------------------------------------- audit hook
def test_every_request_including_robots_and_retries_is_reported(make_client) -> None:  # noqa: ANN001
    records: list[dict] = []
    client, server = make_client(robots="User-agent: *\nAllow: /\n", on_fetch=records.append)
    client.run_id = 42
    server.queue("/de/page", httpx.Response(503, headers={"Retry-After": "1"}), httpx.Response(200, text="body"))
    server.queue("/de/gone", httpx.Response(404))

    client.get(f"{SITE}/de/page", purpose="page")
    client.get(f"{SITE}/de/gone", purpose="page")

    assert [(r["url"], r["purpose"], r["status"], r["outcome"], r["attempt"]) for r in records] == [
        (f"{SITE}/robots.txt", "robots", 200, "ok", 1),
        (f"{SITE}/de/page", "page", 503, "retry", 1),
        (f"{SITE}/de/page", "page", 200, "ok", 2),
        (f"{SITE}/de/gone", "page", 404, "not_found", 1),
    ]
    assert {r["run_id"] for r in records} == {42}
    assert records[2]["bytes"] == 4
    assert client.requests_made == 4


def test_transport_error_is_reported_with_its_message(make_client) -> None:  # noqa: ANN001
    records: list[dict] = []
    client, server = make_client(respect_robots=False, max_retries=0, on_fetch=records.append)
    server.queue("/x", httpx.ReadTimeout("too slow"))

    with pytest.raises(httpx.ReadTimeout):
        client.get(f"{SITE}/x", purpose="document")

    assert [(r["outcome"], r["status"], r["error"]) for r in records] == [("error", None, "ReadTimeout: too slow")]
