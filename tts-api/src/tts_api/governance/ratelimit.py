"""Sliding-window rate limit per bucket. In-memory: per instance. Behind a gateway, enforce it there too."""

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, per_minute: int, window_s: float = 60.0):
        self.per_minute = per_minute
        self._window = window_s
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def allow(self, key: str) -> tuple[bool, int]:
        """Return (allowed, seconds until a slot frees up)."""
        now = time.monotonic()
        with self._lock:
            self._sweep(now)
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self._window:
                q.popleft()
            if len(q) >= self.per_minute:
                return False, max(1, int(self._window - (now - q[0])) + 1)
            q.append(now)
            return True, 0

    def _sweep(self, now: float) -> None:
        """Drop idle buckets so memory stays bounded by active clients."""
        if now - self._last_sweep < self._window:
            return
        self._last_sweep = now
        for k in [k for k, q in self._hits.items() if not q or now - q[-1] >= self._window]:
            del self._hits[k]
