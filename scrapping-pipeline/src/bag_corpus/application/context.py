"""What every use case receives: its ports, the settings, and a place to count what happened."""

from __future__ import annotations

from collections import Counter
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

    @property
    def log(self):  # noqa: ANN201
        return structlog.get_logger().bind(run_id=self.run_id)
