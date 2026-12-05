"""Answer cache for frequent questions (scale: ~1 million insured, a few dozen questions cover most traffic).

Only a question whose answer depends on nothing but its words is cached: no conversation context (no earlier
turns, slots, summary or pending question), guardrails PASS without suspected injection, and the answer an
ANSWER or GUIDE that passed every check. Calculations, clarifying questions, handovers and templates are never
cached: they depend on the person's numbers or on the moment.

Key: the question normalised (case, accents kept, punctuation and spaces folded) + locale + channel. In-process,
LRU with a TTL; behind several workers, put it in Redis with the same key (see ../loadtest/README.md).
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata
from collections import OrderedDict

from .models import AnswerResult

CACHEABLE = ("ANSWER", "GUIDE")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_SPACE = re.compile(r"\s+")


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFC", text).lower()
    return _SPACE.sub(" ", _PUNCT.sub(" ", t)).strip()


class AnswerCache:
    def __init__(self, ttl_seconds: int = 3600, max_entries: int = 2000):
        self.ttl, self.max = ttl_seconds, max_entries
        self._data: OrderedDict[tuple[str, str, str], tuple[float, AnswerResult]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    @staticmethod
    def key(text: str, locale: str, channel: str) -> tuple[str, str, str]:
        return normalise(text), locale, channel

    def get(self, key: tuple[str, str, str]) -> AnswerResult | None:
        with self._lock:
            item = self._data.get(key)
            if item is None or item[0] < time.monotonic():
                if item is not None:
                    del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return item[1].model_copy(deep=True)

    def put(self, key: tuple[str, str, str], result: AnswerResult) -> None:
        if result.behaviour not in CACHEABLE or result.fallback:
            return
        if any(not c.ok and c.severity == "hard" for c in result.checks):
            return
        with self._lock:
            self._data[key] = (time.monotonic() + self.ttl, result.model_copy(deep=True))
            self._data.move_to_end(key)
            while len(self._data) > self.max:
                self._data.popitem(last=False)

    def stats(self) -> dict[str, int]:
        return {"entries": len(self._data), "hits": self.hits, "misses": self.misses}
