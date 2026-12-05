"""Small helpers shared by the sources: time ranges, buckets, percentiles, JSON-safe values."""

from __future__ import annotations

import math
import re
import time
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

_REL = re.compile(r"^(\d+(?:\.\d+)?)\s*(s|m|h|d|w)$")
_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}

# bucket widths a chart may use, in seconds: about 30 to 120 points over any range
_BUCKETS = (10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 604800)


def now_ms() -> int:
    return int(time.time() * 1000)


def iso_to_ms(value: str | None) -> int | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def ms_to_iso(ms: int | None) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def parse_time(value: str | None, *, now: int | None = None) -> int | None:
    """'15m', '24h', '7d' (that long ago), an ISO time, epoch milliseconds, or None/'all' (no bound)."""
    if value is None or value in ("", "all"):
        return None
    value = value.strip()
    if m := _REL.match(value):
        return (now if now is not None else now_ms()) - int(float(m.group(1)) * _UNIT[m.group(2)] * 1000)
    if value.isdigit():
        return int(value)
    return iso_to_ms(value)


def bucket_seconds(span_ms: int, target: int = 60) -> int:
    """A round bucket width giving about `target` buckets over `span_ms`."""
    want = max(1, span_ms / 1000 / target)
    return next((b for b in _BUCKETS if b >= want), _BUCKETS[-1])


def percentile(sorted_values: Sequence[float], q: float) -> float | None:
    """Nearest-rank percentile of an already sorted list (q in 0..100)."""
    if not sorted_values:
        return None
    k = max(0, min(len(sorted_values) - 1, math.ceil(q / 100 * len(sorted_values)) - 1))
    return sorted_values[k]


def pcts(values: Iterable[float]) -> dict[str, float | int | None]:
    v = sorted(values)
    return {"p50": percentile(v, 50), "p95": percentile(v, 95), "p99": percentile(v, 99), "n": len(v),
            "max": v[-1] if v else None}


def rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def as_str(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    return None
