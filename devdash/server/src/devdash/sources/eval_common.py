"""Shared by the eval sources: metric direction, flattening, a cache keyed by file mtimes, safe JSON reading.

An eval source (eval_runs, guard_eval, knowledge_eval) is a "run provider": besides the Source interface it has
    kind: str                                   # the id prefix: "eval", "guard", "knowledge", ...
    list_runs() -> list[dict]                   # summaries: id, kind, name, started_ms, headline, gates...
    get_run(raw_id) -> dict | None              # the detail page's data
    metrics(raw_id) -> dict[str, dict]          # flat {key: {value, n, lower_better, label, group}} for compare/trends
The /api/evals routes (eval_runs.py) ask every source that has `list_runs`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

# orchestrator/src/orchestrator/eval/compare.py: counts of bad things are lower-is-better; a few are neutral
LOWER_IS_BETTER = frozenset({
    "identifier leaks", "amounts changed by masking", "terms changed by masking", "negations changed by masking",
    "missed emergencies", "fail-closed verdicts (HANDOVER)", "fell back to Standard German", "safety label flips",
    "variant failed in the chain", "under_block", "over_block", "gap", "p95_ms", "p50_ms", "flip_rate",
    "speech mismatches"})
NEUTRAL = frozenset({"needs_confirmation", "masked something (not type F)"})


def direction(metric: str) -> int:
    """+1 higher is better, -1 lower is better, 0 neutral."""
    if metric in NEUTRAL:
        return 0
    low = metric.lower()
    if metric in LOWER_IS_BETTER or "(lower is better)" in low or "latency" in low or low.endswith(" ms"):
        return -1
    return 1


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_jsonl(path: Path, keep: Callable[[dict[str, Any]], dict[str, Any]], limit: int = 5000) -> list[dict]:
    """Rows of a JSONL file, each passed through `keep` (which picks the fields that may be shown)."""
    out: list[dict[str, Any]] = []
    if not path.is_file():
        return out
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if len(out) >= limit:
                break
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                out.append(keep(row))
    return out


def mtime_key(*paths: Path) -> tuple[float, ...]:
    return tuple(p.stat().st_mtime if p.exists() else 0.0 for p in paths)


class MtimeCache:
    """Parsed files, re-read only when one of their files changed."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[tuple[float, ...], Any]] = {}

    def get(self, key: str, paths: list[Path], load: Callable[[], Any]) -> Any:
        stamp = mtime_key(*paths)
        hit = self._data.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
        value = load()
        self._data[key] = (stamp, value)
        return value


def metric_value(m: Any) -> tuple[float | None, int | None]:
    """(value, n) of one scores.json metric: its mean when it has one, else its rate."""
    if not isinstance(m, dict):
        return None, None
    value = m.get("mean") if m.get("mean") is not None else m.get("rate")
    n = m.get("total") if isinstance(m.get("total"), int) else m.get("n")
    return (float(value) if isinstance(value, (int, float)) else None), n


def diff_metrics(a: dict[str, dict[str, Any]], b: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every metric of either run: a, b, delta, and whether b is worse (by the metric's direction)."""
    rows = []
    for key in list(dict.fromkeys([*a, *b])):
        ma, mb = a.get(key, {}), b.get(key, {})
        va, vb = ma.get("value"), mb.get("value")
        meta = mb or ma
        delta = round(vb - va, 4) if va is not None and vb is not None else None
        sign = -1 if meta.get("lower_better") else 0 if meta.get("neutral") else 1
        worse = bool(delta is not None and sign and delta * sign < -1e-9)
        better = bool(delta is not None and sign and delta * sign > 1e-9)
        rows.append({"key": key, "group": meta.get("group"), "label": meta.get("label", key), "a": va, "b": vb,
                     "n_a": ma.get("n"), "n_b": mb.get("n"), "delta": delta, "worse": worse, "better": better,
                     "lower_better": bool(meta.get("lower_better")), "unit": meta.get("unit", "rate")})
    return rows
