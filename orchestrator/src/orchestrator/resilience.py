"""What keeps a turn fast when a service is dead or slow: a circuit breaker per service and a deadline per turn.

    CircuitBreaker   one per service (on that service's client, so per app, never global). After `failures`
                     failed calls in a row it opens: calls fail at once (`circuit_open`, no network) for
                     `open_seconds`. Then it is half-open: one trial call goes through; success closes it, failure
                     opens it again. What counts as a failure: no connection, a timeout, a 5xx, a call cut by the
                     turn's deadline. A 4xx is the service answering, so it counts as a success.
    Deadline         one per turn (`turn_deadline` seconds, default 60). It is set for the turn's task in a context
                     variable; every service call made inside it is limited to the time left. A call cut by it, or
                     one that starts after it, fails with `deadline`, and policy.py picks the message as for any
                     other failure of that step.

Neither knows about HTTP or the pipeline: clients/base.py applies them to every service call. Time comes from a
`Clock` (time.monotonic by default) so tests move it forward instead of sleeping.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

from pydantic import BaseModel, Field

Clock = Callable[[], float]
BreakerStateName = Literal["closed", "open", "half_open"]


class BreakerState(BaseModel):
    """A breaker as /health shows it."""

    state: BreakerStateName
    failures: int = Field(description="failed calls in a row")
    retry_in_s: float | None = Field(None, description="open: seconds until the next trial call")


class CircuitBreaker:
    """Counts consecutive failures of one service. `failures=0` turns it off (every call goes through).

    Use: `if not breaker.allow(): fail fast`, then exactly one of `success()`, `failure()` or `release()` (a call
    that ended without telling anything about the service: cancelled, or never sent)."""

    def __init__(self, failures: int = 3, open_seconds: float = 20.0, clock: Clock = time.monotonic):
        self.threshold, self.open_seconds, self.clock = failures, open_seconds, clock
        self.failures = 0
        self._opened_at: float | None = None
        self._trial = False  # half-open: the one trial call is in flight

    @property
    def state(self) -> BreakerStateName:
        if self._opened_at is None:
            return "closed"
        return "half_open" if self.clock() - self._opened_at >= self.open_seconds else "open"

    def allow(self) -> bool:
        """May a call go out now? Half-open lets exactly one through until it reports back."""
        state = self.state
        if state == "closed":
            return True
        if state == "half_open" and not self._trial:
            self._trial = True
            return True
        return False

    def success(self) -> None:
        self.failures, self._opened_at, self._trial = 0, None, False

    def failure(self) -> None:
        self.failures += 1
        was_trial, self._trial = self._trial, False
        if self.threshold and (was_trial or self.failures >= self.threshold):
            self._opened_at = self.clock()

    def release(self) -> None:
        """The call ended without an outcome: a waiting trial slot is freed, nothing is counted."""
        self._trial = False

    def snapshot(self) -> BreakerState:
        state = self.state
        retry = None
        if state == "open" and self._opened_at is not None:
            retry = round(max(0.0, self._opened_at + self.open_seconds - self.clock()), 1)
        return BreakerState(state=state, failures=self.failures, retry_in_s=retry)


class Deadline:
    """The time one turn may still take. `remaining()` may be negative: the deadline has passed."""

    def __init__(self, seconds: float, clock: Clock = time.monotonic):
        self.seconds, self.clock = seconds, clock
        self.expires_at = clock() + seconds

    def remaining(self) -> float:
        return self.expires_at - self.clock()


_current: ContextVar[Deadline | None] = ContextVar("turn_deadline", default=None)


def current_deadline() -> Deadline | None:
    """The deadline of the turn this code runs in, or None (a call outside a turn: /health, /v1/speech, ...)."""
    return _current.get()


@contextmanager
def turn_deadline(deadline: Deadline) -> Iterator[Deadline]:
    """Every service call inside the block (and in tasks it starts) is limited by `deadline`."""
    token = _current.set(deadline)
    try:
        yield deadline
    finally:
        _current.reset(token)
