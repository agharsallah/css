"""guardrails-eval runs: `<DEVDASH_GUARD_EVAL_DIR>/index.json` (one entry per saved run with its scores). Only the
index is read: the run files hold every test message, which the dashboard does not need.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..util import iso_to_ms
from .base import Context, Source
from .eval_common import MtimeCache, direction, read_json

METRICS = (("guard_score", "guard score", "score"), ("accuracy", "route accuracy", "rate"),
           ("under_block", "under-block (lower is better)", "rate"),
           ("over_block", "over-block (lower is better)", "rate"),
           ("emergency_recall", "emergency recall", "rate"), ("macro_f1", "macro F1", "rate"),
           ("flip_rate", "flip rate (lower is better)", "rate"), ("gap", "gap", "rate"))
FIELDS = ("id", "name", "created", "target", "model", "guard_version", "prompt_sha", "rules_sha", "commit", "dirty",
          "dataset", "dataset_fingerprint", "privacy", "perturb", "turns", "unchecked", "tokens", "seconds", "chf",
          "notes")


class GuardEvalSource(Source):
    name = "guard_eval"
    kind = "guard"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.poll_s = ctx.settings.eval_poll_s
        self.directory: Path = ctx.settings.path(ctx.settings.guard_eval_dir)
        self.cache = MtimeCache()

    def entries(self) -> list[dict[str, Any]]:
        path = self.directory / "index.json"
        data = self.cache.get("index", [path], lambda: read_json(path))
        if isinstance(data, dict):
            data = data.get("runs")
        return [e for e in data or [] if isinstance(e, dict) and e.get("id")]

    def info(self) -> dict[str, Any]:
        return {"dir": str(self.directory), "runs": len(self.entries())}

    def _summary(self, e: dict[str, Any]) -> dict[str, Any]:
        return {"id": f"{self.kind}:{e['id']}", "kind": "guard", "provider": self.kind,
                "name": e.get("name") or e["id"],
                "started_ms": iso_to_ms(e.get("created")), "commit": e.get("commit"), "target": e.get("target"),
                "model": e.get("model"), "cases": {"turns": e.get("turns")}, "gates": {},
                "headline": {label: {"value": e.get(k), "n": e.get("turns")} for k, label, _ in METRICS[:5]}}

    def list_runs(self) -> list[dict[str, Any]]:
        return [self._summary(e) for e in self.entries()]

    def get_run(self, raw_id: str) -> dict[str, Any] | None:
        e = next((e for e in self.entries() if e["id"] == raw_id), None)
        if e is None:
            return None
        return {**self._summary(e), "entry": {k: e.get(k) for k in FIELDS},
                "metrics": [{"key": k, "label": label, "value": e.get(k), "unit": unit,
                             "direction": direction(label)} for k, label, unit in METRICS]}

    def metrics(self, raw_id: str) -> dict[str, dict[str, Any]]:
        e = next((e for e in self.entries() if e["id"] == raw_id), None)
        if e is None:
            return {}
        return {f"guard/{k}": {"value": e.get(k), "n": e.get("turns"), "lower_better": direction(label) < 0,
                               "label": label, "group": "guardrails-eval", "unit": unit}
                for k, label, unit in METRICS if isinstance(e.get(k), (int, float))}

    def trend_series(self) -> list[dict[str, Any]]:
        entries = sorted(self.entries(), key=lambda e: e.get("created") or "")
        out = []
        for k, label, unit in METRICS[:5]:
            by_target: dict[str, list[dict[str, Any]]] = {}
            for e in entries:
                if isinstance(e.get(k), (int, float)):
                    by_target.setdefault(e.get("target") or "run", []).append(
                        {"run": f"{self.kind}:{e['id']}", "name": e.get("name"), "t": iso_to_ms(e.get("created")),
                         "value": e[k], "n": e.get("turns")})
            out.append({"key": f"guard/{k}", "label": f"guardrails-eval: {label}", "provider": self.kind,
                        "lower_better": direction(label) < 0, "unit": unit, "points": by_target})
        return out
