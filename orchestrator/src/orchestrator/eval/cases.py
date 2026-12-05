"""Eval cases: load Evals/eval.jsonl, cut it into dev/holdout, pick a sample.

The cut: a case is `dev` when sha256(case id) mod 100 < 70, else `holdout`. It depends on the id only, so it never
moves: not between runs, not when cases are added (a new case never pulls an old one across). Every type gets
about 70/30; the report shows the real counts per type. The same cut applies to anything keyed by case id
(the audio clips of step 4).
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

Split = Literal["dev", "holdout"]
SPLITS: tuple[Split, ...] = ("dev", "holdout")
DEV_PERCENT = 70


def split_of(case_id: str) -> Split:
    bucket = int(hashlib.sha256(case_id.encode("utf-8")).hexdigest(), 16) % 100
    return "dev" if bucket < DEV_PERCENT else "holdout"


def load_cases(path: Path) -> list[dict[str, Any]]:
    """The cases of a JSONL file, each with its `split` (dev | holdout) added. The few-shot file is refused:
    its cases are in the prompts."""
    if path.name.startswith("fewshot"):
        raise ValueError(f"{path.name} feeds the prompts; evaluate on eval.jsonl")
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [{**case, "split": split_of(case["id"])} for case in cases]


def select(cases: list[dict[str, Any]], split: str = "all", sample_per_type: int | None = None,
           limit: int | None = None, ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Deterministic selection.

    split: dev | holdout | all. sample_per_type K: K cases of each type *in each split*, so a small run still has
    dev and holdout scores for every type. Within a type, single-turn and multi-turn cases alternate (file order
    otherwise), so even K=2 feeds the Thread layer. limit N: at most N cases, taken round-robin over
    (split, type) so every type stays covered.
    """
    if ids:
        wanted = set(ids)
        cases = [c for c in cases if c["id"] in wanted]
    if split != "all":
        cases = [c for c in cases if c["split"] == split]
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for case in cases:
        groups[(case["split"], case["type"])].append(case)
    groups = {k: _alternate(v) for k, v in groups.items()}
    if sample_per_type:
        groups = {k: v[:sample_per_type] for k, v in groups.items()}
    picked: list[dict[str, Any]] = []
    queues = [list(groups[k]) for k in sorted(groups)]
    while any(queues) and (not limit or len(picked) < limit):
        for queue in queues:
            if queue and (not limit or len(picked) < limit):
                picked.append(queue.pop(0))
    return picked


def _alternate(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """single, multi, single, multi, ... then the rest, each in file order."""
    single = [c for c in cases if not c.get("multi_turn")]
    multi = [c for c in cases if c.get("multi_turn")]
    out: list[dict[str, Any]] = []
    for i in range(max(len(single), len(multi))):
        out += [c[i] for c in (single, multi) if i < len(c)]
    return out


def counts(cases: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """{type: {dev: n, holdout: n}}"""
    out: dict[str, dict[str, int]] = defaultdict(lambda: {s: 0 for s in SPLITS})
    for case in cases:
        out[case["type"]][case["split"]] += 1
    return dict(sorted(out.items()))
