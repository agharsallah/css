"""Async speech: a job per request, and an audio cache keyed by content.

Why: the voicebot shows the text answer at once and plays the audio when it is ready, instead of waiting for
synthesis before answering. Frequent answers (the same text, voice settings and format) are synthesized once and
then served from the cache. In-process and bounded by bytes; with several workers, put both in Redis/S3 with
the same keys (see loadtest/README.md at the repo root).
"""

from __future__ import annotations

import hashlib
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Literal

from tts_api.core.models import SpeechRequest

Status = Literal["queued", "running", "done", "error"]


def cache_key(req: SpeechRequest) -> str:
    """Everything that changes the audio: the text and every voice/format setting."""
    return hashlib.sha256(req.model_dump_json().encode("utf-8")).hexdigest()


@dataclass
class Job:
    id: str
    key: str
    status: Status = "queued"
    media_type: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    cached: bool = False
    created: float = field(default_factory=time.time)
    finished: float | None = None


@dataclass
class Audio:
    data: bytes
    media_type: str
    headers: dict[str, str]


class AudioCache:
    def __init__(self, max_bytes: int = 64 * 1024 * 1024):
        self.max_bytes, self.size = max_bytes, 0
        self._data: OrderedDict[str, Audio] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    def get(self, key: str) -> Audio | None:
        with self._lock:
            a = self._data.get(key)
            if a is None:
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return a

    def put(self, key: str, audio: Audio) -> None:
        if len(audio.data) > self.max_bytes:
            return
        with self._lock:
            old = self._data.pop(key, None)
            self.size -= len(old.data) if old else 0
            self._data[key] = audio
            self.size += len(audio.data)
            while self.size > self.max_bytes:
                _, dropped = self._data.popitem(last=False)
                self.size -= len(dropped.data)

    def stats(self) -> dict[str, int]:
        return {"entries": len(self._data), "bytes": self.size, "hits": self.hits, "misses": self.misses}


class JobStore:
    """Jobs live for `ttl` seconds after they finish; the audio itself lives in the AudioCache."""

    def __init__(self, ttl: float = 600, max_jobs: int = 10000):
        self.ttl, self.max_jobs = ttl, max_jobs
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()

    def new(self, key: str) -> Job:
        job = Job(id=uuid.uuid4().hex, key=key)
        with self._lock:
            self._prune()
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            self._prune()
            return self._jobs.get(job_id)

    def _prune(self) -> None:
        now = time.time()
        for jid in [j.id for j in self._jobs.values() if j.finished and now - j.finished > self.ttl]:
            del self._jobs[jid]
        while len(self._jobs) > self.max_jobs:
            self._jobs.popitem(last=False)
