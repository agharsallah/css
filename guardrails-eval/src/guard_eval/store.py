"""Saved runs: runs/<run id>.json (everything) and runs/index.json (one summary line per run, for the dashboard).

A run file holds: the run's settings, the version fingerprint of what was tested (model, prompt / few-shot / rules
hashes, git commit), the dataset fingerprint, the spend, every row and every metric. Two runs with the same
`guard_version` tested the same guardrail; two with the same `dataset_fingerprint` saw the same messages, so their
scores compare directly.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .cases import PROJECT_DIR

RUNS_DIR = PROJECT_DIR / "runs"
INDEX_FILE = RUNS_DIR / "index.json"


def new_run_id(name: str | None) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:40]
    return f"{stamp}-{slug}" if slug else stamp


def index_entry(run: dict[str, Any]) -> dict[str, Any]:
    s = run["metrics"]["summary"]
    u = run["metrics"]["usage"]
    g = run["metrics"]["generalisation"]
    rob = run["metrics"].get("robustness") or {}
    return {
        "id": run["id"], "name": run["name"], "created": run["created"], "target": run["version"].get("target"),
        "model": run["version"].get("model"), "guard_version": run["version"].get("guard_version"),
        "prompt_sha": run["version"].get("prompt_sha"), "rules_sha": run["version"].get("rules_sha"),
        "commit": run["version"].get("commit"), "dirty": run["version"].get("dirty"),
        "dataset": run["config"]["dataset"], "dataset_fingerprint": run["dataset_fingerprint"],
        "privacy": run["config"]["privacy"], "perturb": run["config"].get("perturb") or [],
        "turns": s["turns"], "guard_score": s["guard_score"], "accuracy": s["accuracy"]["rate"],
        "under_block": s["under_block"]["rate"], "over_block": s["over_block"]["rate"],
        "emergency_recall": s["emergency_recall"]["rate"], "macro_f1": s["macro_f1"], "unchecked": s["unchecked"],
        "gap": g["gap"], "flip_rate": max((v["flip"]["rate"] or 0 for v in rob.values()), default=None),
        "tokens": u["total_tokens"], "seconds": run["spend"]["wall_seconds"], "chf": run["spend"].get("chf_spent"),
        "tokens_per_char": (round(run["spend"]["prompt_tokens"] / run["spend"]["prompt_chars"], 4)
                            if run["spend"].get("prompt_chars") else None),
        "notes": run.get("notes", ""),
    }


def read_index() -> list[dict[str, Any]]:
    if not INDEX_FILE.is_file():
        return []
    return json.loads(INDEX_FILE.read_text(encoding="utf-8"))


def write_index(entries: list[dict[str, Any]]) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    entries = sorted(entries, key=lambda e: e["created"])
    INDEX_FILE.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def save(run: dict[str, Any]) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = RUNS_DIR / f"{run['id']}.json"
    path.write_text(json.dumps(run, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    write_index([e for e in read_index() if e["id"] != run["id"]] + [index_entry(run)])
    return path


def load(ref: str) -> dict[str, Any]:
    """A run by id, unique id prefix, name, path, or "last" / "last~1" (the one before)."""
    path = Path(ref)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    entries = read_index()
    if not entries:
        raise FileNotFoundError("no saved runs yet: start with `guard-eval run`")
    if ref == "last" or ref.startswith("last~"):
        back = int(ref.split("~")[1]) if "~" in ref else 0
        entry = entries[-1 - back]
    else:
        matches = [e for e in entries if e["id"] == ref] or [e for e in entries if e["id"].startswith(ref)] \
            or [e for e in entries if e["name"] == ref]
        if not matches:
            raise FileNotFoundError(f"no run {ref!r}: see `guard-eval list`")
        entry = matches[-1]
    return json.loads((RUNS_DIR / f"{entry['id']}.json").read_text(encoding="utf-8"))


def rebuild_index() -> int:
    """Recreate index.json from the run files (after deleting or re-scoring runs)."""
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RUNS_DIR.glob("*.json")) if p != INDEX_FILE]
    write_index([index_entry(r) for r in runs])
    return len(runs)


def calibration() -> float | None:
    """Tokens per prompt character, measured by the latest run that called Apertus (for the estimate)."""
    return next((e["tokens_per_char"] for e in reversed(read_index()) if e.get("tokens_per_char")), None)
