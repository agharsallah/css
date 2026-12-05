"""The trace files on disk: one `<UTC date>.jsonl` per day in `traces_dir`. Listing and pruning them.

    orchestrator traces prune --days 30            delete the files of days more than 30 days before today (UTC)
    orchestrator traces prune --days 30 --dry-run  only print what would go

Only files named like a day (`2026-12-05.jsonl`) are ever touched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

DAY_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")


@dataclass(frozen=True)
class DayFile:
    day: date
    path: Path


def day_files(directory: Path) -> list[DayFile]:
    """The trace files in `directory`, newest day first. Other files are ignored."""
    if not directory.is_dir():
        return []
    out: list[DayFile] = []
    for path in directory.iterdir():
        match = DAY_FILE.match(path.name)
        if not match or not path.is_file():
            continue
        try:
            out.append(DayFile(date.fromisoformat(match.group(1)), path))
        except ValueError:  # 2026-13-45.jsonl: named like a day, but not one
            continue
    return sorted(out, key=lambda f: f.day, reverse=True)


@dataclass(frozen=True)
class PruneResult:
    removed: list[DayFile]
    kept: list[DayFile]
    bytes_removed: int
    cutoff: date  # files of days before this one are removed


def prune(directory: Path, days: int, *, today: date | None = None, dry_run: bool = False) -> PruneResult:
    """Delete the files of days before `today - days` (today: UTC). `days=0` keeps only today's file."""
    if days < 0:
        raise ValueError("days must be 0 or more")
    today = today or datetime.now(UTC).date()
    cutoff = today - timedelta(days=days)
    removed, kept, size = [], [], 0
    for f in day_files(directory):
        if f.day >= cutoff:
            kept.append(f)
            continue
        size += f.path.stat().st_size
        if not dry_run:
            f.path.unlink()
        removed.append(f)
    return PruneResult(removed=removed, kept=kept, bytes_removed=size, cutoff=cutoff)
