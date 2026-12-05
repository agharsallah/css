"""Session memory: what the Brain remembers between turns of one conversation.

Only masked text is stored (privacy-filter ran before us), never tool dumps or retrieved passages:

- `turns`    the last N turns verbatim: the user's masked text and our display_text (not the speech or sources)
- `slots`    structured facts the user gave (franchise, bill, already paid, age group, canton, model...), merged
             every turn, so "und wenn die Franchise 500 wäre?" keeps the bill
- `cited`    ids/titles/urls of sources already cited (follow-ups, "where does that come from?", exclude_ids)
- `summary`  a compact running summary of the turns that fell out of the window (8B, budget-driven)

Stores implement the MemoryStore protocol: InMemoryStore (TTL + max sessions, per process) and SQLiteStore
(one file, survives restarts, shared by several workers on one machine).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, Field


class Turn(BaseModel):
    user: str
    answer: str  # display_text of our answer
    behaviour: str = ""
    at: float = Field(default_factory=time.time)
    template: str | None = None  # the label of a standard message (guard verdict, error): remembered, never a fact

    @property
    def facts(self) -> str:
        """What later turns may treat as said by us: the answer, or nothing for a standard message."""
        return "" if self.template else self.answer

    def as_text(self) -> str:
        """The turn as the models see it in the memory block and the summary."""
        answer = f"(standard message {self.template}: no facts from it may be reused)" if self.template else self.answer
        return f"Customer: {self.user}\nAssistant: {answer}"


class CitedSource(BaseModel):
    id: str = ""
    content_id: str = ""
    title: str = ""
    url: str = ""


class SessionState(BaseModel):
    session_id: str
    turns: list[Turn] = Field(default_factory=list)
    slots: dict[str, Any] = Field(default_factory=dict)
    cited: list[CitedSource] = Field(default_factory=list)
    summary: str = ""
    summarized_turns: int = 0  # how many turns the summary covers
    pending_question: str | None = None  # the clarifying question we asked last turn
    last_calculation: dict[str, Any] | None = None  # the calculator's last result (a further bill adds to it)
    visuals: list[dict[str, Any]] = Field(default_factory=list)  # visuals offered: {turn, form, key} (visuals.py)
    updated_at: float = Field(default_factory=time.time)

    def merge_slots(self, new: dict[str, Any]) -> dict[str, Any]:
        """Update the slot memory with this turn's facts (None = not mentioned, keeps the old value)."""
        for key, value in new.items():
            if value is not None:
                self.slots[key] = value
        return self.slots

    def remember_sources(self, sources: list[CitedSource], limit: int) -> None:
        known = {s.id or s.url for s in self.cited}
        for s in sources:
            if (s.id or s.url) not in known:
                self.cited.append(s)
                known.add(s.id or s.url)
        del self.cited[:-limit]


class MemoryStore(Protocol):
    def load(self, session_id: str) -> SessionState: ...

    def save(self, state: SessionState) -> None: ...

    def delete(self, session_id: str) -> bool: ...


class InMemoryStore:
    """Sessions in a dict: expire `ttl_seconds` after their last turn; the oldest go beyond `max_sessions`."""

    def __init__(self, ttl_seconds: int = 1800, max_sessions: int = 10000, clock=time.time):
        self.ttl = ttl_seconds
        self.max_sessions = max_sessions
        self.clock = clock
        self._data: OrderedDict[str, str] = OrderedDict()
        self._lock = threading.Lock()

    def load(self, session_id: str) -> SessionState:
        with self._lock:
            self._expire()
            raw = self._data.get(session_id)
        return SessionState.model_validate_json(raw) if raw else SessionState(session_id=session_id)

    def save(self, state: SessionState) -> None:
        state.updated_at = self.clock()
        with self._lock:
            self._data[state.session_id] = state.model_dump_json()
            self._data.move_to_end(state.session_id)
            while len(self._data) > self.max_sessions:
                self._data.popitem(last=False)

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._data.pop(session_id, None) is not None

    def __len__(self) -> int:
        with self._lock:
            self._expire()
            return len(self._data)

    def _expire(self) -> None:
        now = self.clock()
        for sid in list(self._data):
            if now - json.loads(self._data[sid]).get("updated_at", 0) > self.ttl:
                del self._data[sid]
            else:
                break  # ordered by last save: the rest are newer


class SQLiteStore:
    """Sessions in one SQLite file: a restart of the service keeps open conversations, and several workers on one
    machine share them (WAL mode: readers never wait for the writer).

    One connection per store, used by one thread at a time (a lock). The engine is synchronous and the HTTP API
    runs it in FastAPI's worker threads, so these short calls never block the event loop. Expired sessions are
    removed at most once per `sweep_seconds`, not on every read."""

    def __init__(self, path: str | Path, ttl_seconds: int = 1800, clock=time.time, sweep_seconds: float = 60):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl_seconds
        self.clock = clock
        self.sweep_seconds = sweep_seconds
        self._last_sweep = float("-inf")
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, timeout=5, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL, "
                         "updated_at REAL NOT NULL)")
        self._db.execute("CREATE INDEX IF NOT EXISTS sessions_updated_at ON sessions (updated_at)")

    def _sweep(self, now: float) -> None:
        if now - self._last_sweep >= self.sweep_seconds:
            self._db.execute("DELETE FROM sessions WHERE updated_at < ?", (now - self.ttl,))
            self._last_sweep = now

    def load(self, session_id: str) -> SessionState:
        now = self.clock()
        with self._lock:
            self._sweep(now)
            row = self._db.execute("SELECT state FROM sessions WHERE id = ? AND updated_at >= ?",
                                   (session_id, now - self.ttl)).fetchone()
        return SessionState.model_validate_json(row[0]) if row else SessionState(session_id=session_id)

    def save(self, state: SessionState) -> None:
        state.updated_at = self.clock()
        payload = state.model_dump_json()
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO sessions (id, state, updated_at) VALUES (?, ?, ?)",
                             (state.session_id, payload, state.updated_at))

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._db.execute("DELETE FROM sessions WHERE id = ?", (session_id,)).rowcount > 0

    def __len__(self) -> int:
        now = self.clock()
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM sessions WHERE updated_at >= ?",
                                    (now - self.ttl,)).fetchone()[0]

    def close(self) -> None:
        with self._lock:
            self._db.close()


def make_store(backend: str, *, ttl_seconds: int, max_sessions: int, sqlite_path: Path) -> MemoryStore:
    if backend == "sqlite":
        return SQLiteStore(sqlite_path, ttl_seconds=ttl_seconds)
    return InMemoryStore(ttl_seconds=ttl_seconds, max_sessions=max_sessions)
