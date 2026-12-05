"""In-process publish/subscribe for live events, and the SSE stream over it (`GET /api/stream?topics=trace,health`).

Sources publish small JSON events (`trace`, `health`, `log`, `eval`); each browser tab is one subscriber with a
bounded queue: a slow tab loses its oldest events (and is told so with a `dropped` count), it never slows a source.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

HEARTBEAT_S = 15.0


@dataclass(eq=False)
class Subscriber:
    topics: frozenset[str]
    queue: asyncio.Queue[tuple[str, Any]] = field(default_factory=lambda: asyncio.Queue(maxsize=500))
    dropped: int = 0

    def offer(self, topic: str, data: Any) -> None:
        if self.topics and topic not in self.topics:
            return
        if self.queue.full():
            self.queue.get_nowait()
            self.dropped += 1
        self.queue.put_nowait((topic, data))


class Hub:
    def __init__(self) -> None:
        self._subs: set[Subscriber] = set()
        self.published: dict[str, int] = {}

    def publish(self, topic: str, data: Any) -> None:
        self.published[topic] = self.published.get(topic, 0) + 1
        for sub in list(self._subs):
            sub.offer(topic, data)

    def subscribe(self, topics: frozenset[str] = frozenset()) -> Subscriber:
        sub = Subscriber(topics)
        self._subs.add(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        self._subs.discard(sub)

    @property
    def subscribers(self) -> int:
        return len(self._subs)


def sse(topic: str, data: Any) -> str:
    """One Server-Sent Event. The data is JSON on one line (json.dumps escapes newlines)."""
    return f"event: {topic}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"


async def stream(hub: Hub, topics: frozenset[str], is_disconnected: Callable[[], Awaitable[bool]],
                 hello: dict[str, Any] | None = None, heartbeat_s: float = HEARTBEAT_S) -> AsyncIterator[str]:
    """The SSE body for one client: `hello` first, then every event of its topics, a comment as heartbeat."""
    sub = hub.subscribe(topics)
    try:
        yield "retry: 2000\n\n"
        yield sse("hello", hello or {})
        while True:
            try:
                topic, data = await asyncio.wait_for(sub.queue.get(), timeout=heartbeat_s)
            except TimeoutError:
                if await is_disconnected():
                    return
                yield ": heartbeat\n\n"
                continue
            if sub.dropped:
                yield sse("dropped", {"count": sub.dropped})
                sub.dropped = 0
            yield sse(topic, data)
    finally:
        hub.unsubscribe(sub)
