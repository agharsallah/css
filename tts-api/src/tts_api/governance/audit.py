"""Audit log: one JSON line per synthesis. Records WHO/WHAT/HOW, never the spoken text unless explicitly enabled."""

import hashlib
import json
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path


def key_fingerprint(api_key: str | None) -> str | None:
    """Stable, non-reversible id for an API key (first 12 hex chars of SHA-256)."""
    return hashlib.sha256(api_key.encode()).hexdigest()[:12] if api_key else None


class AuditLog:
    def __init__(self, path: Path | None, log_text: bool):
        self._path = path
        self._log_text = log_text
        self._lock = threading.Lock()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, *, text: str | None = None, **fields) -> None:
        entry = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), **fields}
        if self._log_text and text is not None:
            entry["text"] = text
        line = json.dumps(entry, ensure_ascii=False)
        if self._path:
            with self._lock, self._path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        else:
            print(line, file=sys.stdout, flush=True)
