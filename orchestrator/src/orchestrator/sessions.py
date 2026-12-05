"""The only conversation state the orchestrator keeps: the last masked user messages per session, for the
guardrails' `history`. answer-engine owns the real memory (turns, slots, summary).

Bounded on every axis: messages per session, number of sessions (least recently used dropped first) and idle time.
Used from the event loop only (no locks needed); lives in the app state, never a module global.
"""

from __future__ import annotations

import time
from collections import OrderedDict, deque
from collections.abc import Callable


class SessionHistory:
    def __init__(self, max_messages: int = 6, max_sessions: int = 10_000, ttl_seconds: float = 1800,
                 clock: Callable[[], float] = time.monotonic):
        self.max_messages, self.max_sessions, self.ttl = max_messages, max_sessions, ttl_seconds
        self._clock = clock
        self._sessions: OrderedDict[str, tuple[float, deque[str]]] = OrderedDict()

    def get(self, session_id: str) -> list[str]:
        """The masked messages of this session, oldest first ([] if unknown or expired)."""
        entry = self._sessions.get(session_id)
        if entry is None:
            return []
        seen, messages = entry
        if self._clock() - seen > self.ttl:
            del self._sessions[session_id]
            return []
        return list(messages)

    def push(self, session_id: str, masked_text: str) -> None:
        """Add a message. Call only with privacy-filter's output, never with raw text."""
        if self.max_messages == 0:
            return
        entry = self._sessions.pop(session_id, None)
        messages = entry[1] if entry and self._clock() - entry[0] <= self.ttl else deque(maxlen=self.max_messages)
        messages.append(masked_text)
        self._sessions[session_id] = (self._clock(), messages)
        while len(self._sessions) > self.max_sessions:
            self._sessions.popitem(last=False)

    def forget(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None

    def __len__(self) -> int:
        return len(self._sessions)
