"""knowledge-api retrieval eval results: `<DEVDASH_KNOWLEDGE_EVAL_DIR>/<timestamp>.json` (`knowledge-api eval`).
Per split and variant: hit@1/3/5, MRR@5, domain precision, latency. The per-case rows stay in the file (only the
first hit rank and timing of each case are shown on the detail page).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .base import Context, Source
from .eval_common import MtimeCache, read_json
from .eval_runs import stamp_ms

FILE = re.compile(r"^(\d{8}T\d{6}Z)\.json$")
METRICS = (("hit@1", "rate"), ("hit@3", "rate"), ("hit@5", "rate"), ("mrr@5", "rate"), ("domain_precision", "rate"),
           ("p50_ms", "ms"), ("p95_ms", "ms"))


class KnowledgeEvalSource(Source):
    name = "knowledge_eval"
    kind = "knowledge"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.poll_s = ctx.settings.eval_poll_s
        self.directory: Path = ctx.settings.path(ctx.settings.knowledge_eval_dir)
        self.cache = MtimeCache()

    def files(self) -> list[Path]:
        if not self.directory.is_dir():
            return []
        return sorted((p for p in self.directory.iterdir() if FILE.match(p.name)), reverse=True)

    def info(self) -> dict[str, Any]:
        return {"dir": str(self.directory), "runs": len(self.files())}

    def _load(self, path: Path) -> dict[str, Any]:
        return self.cache.get(path.name, [path], lambda: read_json(path) or {})

    def _summary(self, path: Path) -> dict[str, Any]:
        data = self._load(path)
        stamp = FILE.match(path.name).group(1)  # type: ignore[union-attr]
        summ = (data.get("summary") or {}).get("eval") or {}
        variant = next(iter(summ), None)
        m = summ.get(variant) or {}
        return {"id": f"{self.kind}:{stamp}", "kind": "knowledge", "provider": self.kind,
                "name": data.get("tag") or stamp, "started_ms": stamp_ms(stamp), "variant": variant,
                "cases": {"eval": m.get("n")}, "gates": {},
                "headline": {k: {"value": m.get(k), "n": m.get("n")} for k in ("hit@5", "mrr@5", "p95_ms")}}

    def list_runs(self) -> list[dict[str, Any]]:
        return [self._summary(p) for p in self.files()]

    def _path(self, raw_id: str) -> Path | None:
        p = self.directory / f"{raw_id}.json"
        return p if FILE.match(p.name) and p.is_file() else None

    def get_run(self, raw_id: str) -> dict[str, Any] | None:
        path = self._path(raw_id)
        if path is None:
            return None
        data = self._load(path)
        cases = []
        for variant in data.get("results") or []:
            for c in variant.get("cases") or []:
                cases.append({"variant": variant.get("variant"), **{k: c.get(k) for k in (
                    "id", "type", "split", "lang", "covered", "first_hit", "took_ms", "domain_precision")}})
        return {**self._summary(path), "summary": data.get("summary") or {},
                "coverage": {k: v for k, v in (data.get("coverage") or {}).items() if not isinstance(v, dict)},
                "case_rows": cases[:2000]}

    def metrics(self, raw_id: str) -> dict[str, dict[str, Any]]:
        path = self._path(raw_id)
        if path is None:
            return {}
        out = {}
        for split, variants in (self._load(path).get("summary") or {}).items():
            for variant, m in variants.items():
                for k, unit in METRICS:
                    if isinstance(m.get(k), (int, float)):
                        out[f"knowledge/{split}/{variant}/{k}"] = {
                            "value": m[k], "n": m.get("n"), "lower_better": unit == "ms", "label": k,
                            "group": f"knowledge-api, {split}, {variant}", "unit": unit}
        return out

    def trend_series(self) -> list[dict[str, Any]]:
        out = []
        files = sorted(self.files())
        for k, unit in METRICS:
            if k not in ("hit@5", "mrr@5", "p95_ms"):
                continue
            points: dict[str, list[dict[str, Any]]] = {}
            for p in files:
                data = self._load(p)
                stamp = FILE.match(p.name).group(1)  # type: ignore[union-attr]
                for split, variants in (data.get("summary") or {}).items():
                    for _variant, m in variants.items():
                        if isinstance(m.get(k), (int, float)):
                            points.setdefault(split, []).append({"run": f"{self.kind}:{stamp}",
                                                                 "name": data.get("tag"), "t": stamp_ms(stamp),
                                                                 "value": m[k], "n": m.get("n")})
            out.append({"key": f"knowledge/{k}", "label": f"knowledge-api: {k}", "provider": self.kind,
                        "lower_better": unit == "ms", "unit": unit, "points": points})
        return out
