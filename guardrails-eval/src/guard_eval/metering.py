"""Token metering and the answer cache, in one ApertusClient subclass.

Every Apertus request of a run goes through MeteredClient.complete():

* the tokens (prompt / completion), the latency and the gateway's budget headers are added to a shared Meter,
  and to the tracker of the turn being checked (so each row knows what it cost);
* if the same request (model + messages + options) was answered before, the cached answer is returned at once and
  costs nothing: re-running an unchanged guardrail version, or a version that only changed some prompts, is fast.

The cache is safe because the guardrails ask at temperature 0. Turn it off with --no-cache.
"""

import contextlib
import dataclasses
import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from apertus_client import ApertusClient
from apertus_client.messages import ChatResponse, Usage
from apertus_client.parsing import extract_json

from .cases import PROJECT_DIR

CACHE_FILE = PROJECT_DIR / ".cache" / "llm.sqlite"


# ---------- the cache ----------


class AnswerCache:
    """request hash -> answer, in SQLite. Thread-safe."""

    def __init__(self, path: Path = CACHE_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, model TEXT, content TEXT,"
                         " prompt_tokens INT, completion_tokens INT, created REAL)")
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[str, int, int] | None:
        with self._lock:
            row = self._db.execute("SELECT content, prompt_tokens, completion_tokens FROM answers WHERE key = ?",
                                   (key,)).fetchone()
        return row

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None

    def put(self, key: str, model: str, content: str, usage: Usage) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?, ?, ?, ?)",
                             (key, model, content, usage.prompt_tokens, usage.completion_tokens, time.time()))
            self._db.commit()


# ---------- what was spent ----------


@dataclasses.dataclass
class Spend:
    requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    prompt_chars: int = 0  # to calibrate the token estimate (tokens per character)
    cache_hits: int = 0
    saved_tokens: int = 0  # tokens a cache hit did not spend
    llm_seconds: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def add(self, other: "Spend") -> None:
        for f in dataclasses.fields(self):
            setattr(self, f.name, getattr(self, f.name) + getattr(other, f.name))


class Meter:
    """The whole run's spend, plus the latest gateway headers (budget, rate limit). Thread-safe."""

    def __init__(self) -> None:
        self.total = Spend()
        self.budget_start_chf: float | None = None
        self.budget_now_chf: float | None = None
        self.requests_remaining: float | None = None
        self._lock = threading.Lock()
        self._local = threading.local()

    @contextlib.contextmanager
    def track(self):
        """Within the block, this thread's requests are also added to the yielded Spend (one turn's cost)."""
        spend = Spend()
        self._local.spend = spend
        try:
            yield spend
        finally:
            self._local.spend = None

    def record(self, spend: Spend, meta: Any = None) -> None:
        with self._lock:
            self.total.add(spend)
            if meta is not None and getattr(meta, "budget_remaining_chf", None) is not None:
                if self.budget_start_chf is None:
                    self.budget_start_chf = meta.budget_remaining_chf
                self.budget_now_chf = meta.budget_remaining_chf
            if meta is not None and getattr(meta, "requests_remaining", None) is not None:
                self.requests_remaining = meta.requests_remaining
        current = getattr(self._local, "spend", None)
        if current is not None:
            current.add(spend)

    @property
    def chf_spent(self) -> float | None:
        if self.budget_start_chf is None or self.budget_now_chf is None:
            return None
        return round(self.budget_start_chf - self.budget_now_chf, 4)


# ---------- the client ----------


def request_key(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class MeteredClient(ApertusClient):
    """An ApertusClient that meters every request and answers repeated ones from the cache."""

    def __init__(self, *args: Any, meter: Meter, cache: AnswerCache | None = None, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.meter = meter
        self.cache = cache

    def key_for(self, messages: list, **options: Any) -> str:
        """The cache key complete(messages, **options) would use (the estimator uses it to count cache hits)."""
        payload = self._payload(messages, options.get("system"), options.get("model"), options.get("temperature"),
                                options.get("max_tokens"), None, None, options.get("json_mode", False), {})
        return request_key(payload)

    def complete(self, messages: list, **options: Any) -> ChatResponse:  # type: ignore[override]
        key = self.key_for(messages, **options)
        chars = sum(len(str(m.get("content") or "")) for m in messages)
        if self.cache is not None:
            hit = self.cache.get(key)
            if hit is not None:
                content, prompt_tokens, completion_tokens = hit
                self.meter.record(Spend(cache_hits=1, saved_tokens=prompt_tokens + completion_tokens))
                return ChatResponse(content=content, model=options.get("model") or self.model)
        started = time.perf_counter()
        response = super().complete(messages, **options)
        usage = response.usage
        self.meter.record(Spend(requests=1, prompt_tokens=usage.prompt_tokens,
                                completion_tokens=usage.completion_tokens, prompt_chars=chars,
                                llm_seconds=time.perf_counter() - started), response.meta)
        if self.cache is not None and _cacheable(response.content, options.get("json_mode", False)):
            self.cache.put(key, response.model or self.model, response.content, usage)
        return response


def _cacheable(content: str, json_mode: bool) -> bool:
    """Never cache an answer the caller will reject: its retry must reach the model again."""
    if not content:
        return False
    if not json_mode:
        return True
    try:
        extract_json(content)
        return True
    except Exception:
        return False
