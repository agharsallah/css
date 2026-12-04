"""What every use case receives: its ports, the settings, and a place to count what happened."""

from __future__ import annotations

import contextlib
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

import structlog

from bag_corpus.config import Settings
from bag_corpus.domain.ports import BlobStore


@dataclass
class StepResult:
    status: str                                   # succeeded | partial | skipped | failed | aborted
    stats: Counter = field(default_factory=Counter)
    errors: list[dict] = field(default_factory=list)
    note: str = ""

    def as_stats(self) -> dict:
        out: dict = dict(self.stats)
        if self.errors:
            out["errors_sample"] = self.errors[:20]
        if self.note:
            out["note"] = self.note
        return out

    def error(self, where: str, exc: BaseException) -> None:
        self.stats["errors"] += 1
        self.errors.append({"at": where, "error": f"{type(exc).__name__}: {exc}"[:500]})
        structlog.get_logger().warning("step.item_failed", at=where, error=str(exc)[:300])

    def final_status(self, *, attempted: int) -> str:
        """succeeded: no error; partial: some items failed; failed: every attempted item failed."""
        errors = self.stats.get("errors", 0)
        if errors == 0:
            return "succeeded"
        return "failed" if errors >= attempted else "partial"


@dataclass
class Context:
    settings: Settings
    blobs: BlobStore
    run_id: int
    trigger: str = "manual"
    on_progress: Callable[[dict], None] | None = None   # live progress of the running step (the dashboard)
    _last_progress: float = field(default=0.0, repr=False)

    def progress(self, done: int, total: int | None = None, *, phase: str = "", force: bool = False,
                 **counts: object) -> None:
        """Every few seconds at most: where the step is, for the dashboard. Never fails the step."""
        now = time.monotonic()
        if not self.on_progress or (not force and now - self._last_progress < 5 and done != total):
            return
        self._last_progress = now
        with contextlib.suppress(Exception):          # progress is informative only
            self.on_progress({"progress": {"done": done, "total": total, "phase": phase},
                              **{k: v for k, v in counts.items() if isinstance(v, int | float | str)}})

    @property
    def log(self):  # noqa: ANN201
        return structlog.get_logger().bind(run_id=self.run_id)
