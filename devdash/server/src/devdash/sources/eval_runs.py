"""Eval runs of the orchestrator (`<DEVDASH_EVAL_DIR>/<YYYYMMDD-HHMMSS>-<name>/`, orchestrator/README.md *Eval*):
`orchestrator eval` runs (run.json, scores.json, failures, compare.json), the dialect suite (report.json) and
judge calibrations (calibration.json). Also the /api/evals routes over every run provider (this source, guard_eval,
knowledge_eval): list, detail, compare two runs, trends.

The no-overfitting rule: holdout rows are ids only (id, turn, trace_id). holdout/predictions.jsonl is never opened;
of holdout/*failures.jsonl only those three fields are kept; holdout metric lists ("low": examples) become counts.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from .base import Context, Source
from .eval_common import MtimeCache, diff_metrics, direction, metric_value, read_json, read_jsonl

RUN_DIR = re.compile(r"^(\d{8}-\d{6})-(.+)$")
LAYERS = ("answer", "thread", "chain", "answer_meaningful", "retrieval", "speech_text", "privacy", "guardrails",
          "speech_in", "speech_out", "robustness")
LAYER_LABELS = {"answer": "Answer", "thread": "Thread", "chain": "Chain", "answer_meaningful": "Answer: meaningful",
                "retrieval": "Retrieval", "speech_text": "Speech text", "privacy": "privacy-filter",
                "guardrails": "guardrails", "speech_in": "Speech-in", "speech_out": "Speech-out",
                "robustness": "Robustness"}
# the trend lines of the Evals view: (layer, metric)
HEADLINES = (("answer", "label accuracy"), ("answer", "numbers"), ("answer", "case passes"),
             ("thread", "follow-up turn passes every check"), ("answer_meaningful", "judge mean score"),
             ("retrieval", "hit rate (prefetch)"), ("guardrails", "route accuracy"), ("chain", "valid result"),
             ("privacy", "identifier leaks"), ("robustness", "safety label flips"))
HOLDOUT_ID_FIELDS = ("id", "turn", "trace_id")
SPLITS = ("dev", "holdout")


def stamp_ms(stamp: str) -> int | None:
    for fmt in ("%Y%m%d-%H%M%S", "%Y%m%dT%H%M%SZ"):
        try:
            return int(datetime.strptime(stamp, fmt).replace(tzinfo=UTC).timestamp() * 1000)
        except ValueError:
            continue
    return None


def ids_only(row: dict[str, Any]) -> dict[str, Any]:
    out = {k: row[k] for k in HOLDOUT_ID_FIELDS if k in row}
    if "id" not in out and "case" in row:  # speech-in rows name the case `case`
        out["id"] = row["case"]
    return out


def _dev_failure(row: dict[str, Any]) -> dict[str, Any]:
    keep = ("id", "turn", "type", "lang", "expected", "got", "verdict", "failed", "layers", "forbidden_hits",
            "error", "trace_id")
    return {k: row.get(k) for k in keep}


def _dev_robustness(row: dict[str, Any]) -> dict[str, Any]:
    keep = ("id", "type", "lang", "variant", "noise", "expected", "main_label", "label", "numbers_main", "numbers",
            "flip", "error", "trace_id", "main_trace_id")
    return {k: row.get(k) for k in keep}  # not `sent` (the words): the trace has the masked text


def _dev_speech(row: dict[str, Any]) -> dict[str, Any]:
    heard = row.get("heard") if isinstance(row.get("heard"), dict) else {}
    return {"clip": row.get("clip"), "id": row.get("case"), "expected_locale": row.get("expected_locale"),
            "heard_locale": heard.get("locale"), "dialect_source": heard.get("dialect_source"),
            "stt_confidence": heard.get("stt_confidence"), "lost": row.get("lost"),
            "needs_confirmation": row.get("needs_confirmation"), "error": row.get("error"),
            "trace_id": row.get("trace_id")}


def cause_of(row: dict[str, Any]) -> tuple[str, str]:
    """(layer, cause) of a dev failure: the layer finding when there is one, else the failed checks."""
    layers = row.get("layers") or []
    if layers:
        first = str(layers[0])
        layer, _, rest = first.partition(":")
        return layer.strip(), f"{layer.strip()}: {re.sub(r'\s*\(.*$', '', rest).strip()}"
    if row.get("error"):
        return "chain", f"chain: {row['error']}"
    failed = row.get("failed") or ["unknown"]
    return "answer", "answer: " + ", ".join(str(f) for f in failed)


def clean_split_scores(block: dict[str, Any], holdout: bool) -> dict[str, Any]:
    """A split's scores with every example list of a holdout split replaced by its length."""
    if not holdout:
        return block

    def strip(v: Any) -> Any:
        if isinstance(v, dict):
            return {k: (len(x) if isinstance(x, list) else strip(x)) for k, x in v.items()}
        return v

    return strip(block)


class EvalRunsSource(Source):
    name = "evals"
    kind = "eval"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.poll_s = ctx.settings.eval_poll_s
        self.directory: Path = ctx.settings.path(ctx.settings.eval_dir)
        self.cache = MtimeCache()
        self.known: set[str] = set()

    # --- files ----------------------------------------------------------------------------------------------
    def run_dirs(self) -> list[Path]:
        if not self.directory.is_dir():
            return []
        return sorted((p for p in self.directory.iterdir() if p.is_dir() and RUN_DIR.match(p.name)), reverse=True)

    def _dir(self, raw_id: str) -> Path | None:
        if not RUN_DIR.match(raw_id) or "/" in raw_id or ".." in raw_id:
            return None
        p = self.directory / raw_id
        return p if p.is_dir() else None

    async def refresh(self) -> None:
        names = {p.name for p in self.run_dirs()}
        new = names - self.known
        if self.known and new:
            for name in sorted(new):
                self.ctx.hub.publish("eval", {"id": f"{self.kind}:{name}"})
        self.known = names

    def info(self) -> dict[str, Any]:
        return {"dir": str(self.directory), "runs": len(self.known)}

    # --- one run ----------------------------------------------------------------------------------------------
    def _kind_of(self, d: Path) -> str:
        if (d / "scores.json").is_file():
            return "eval"
        if (d / "report.json").is_file():
            return "dialects"
        if (d / "calibration.json").is_file():
            return "calibration"
        return "unknown"

    def summary(self, d: Path) -> dict[str, Any]:
        files = [d / "run.json", d / "scores.json", d / "report.json", d / "calibration.json"]
        return self.cache.get(f"sum:{d.name}", files, lambda: self._summary(d))

    def _summary(self, d: Path) -> dict[str, Any]:
        m = RUN_DIR.match(d.name)
        assert m
        kind = self._kind_of(d)
        base = {"id": f"{self.kind}:{d.name}", "kind": kind, "provider": self.kind, "name": m.group(2),
                "started_ms": stamp_ms(m.group(1)), "headline": {}, "gates": {}, "cases": {}}
        if kind == "eval":
            run, scores = read_json(d / "run.json") or {}, read_json(d / "scores.json") or {}
            base |= {"split": run.get("split"), "commit": run.get("commit"), "duration_s": run.get("duration_s"),
                     "apertus_calls": run.get("apertus_calls"), "full": bool(run.get("full")),
                     "cases": {s: (scores.get(s) or {}).get("cases", 0) for s in SPLITS}}
            for s in SPLITS:
                gates = (scores.get("gates") or {}).get(s) or []
                base["gates"][s] = {"pass": sum(g.get("status") == "pass" for g in gates),
                                    "fail": sum(str(g.get("status", "")).lower().startswith("fail") for g in gates),
                                    "no_data": sum(g.get("status") == "no data" for g in gates)}
            gate_split = "holdout" if base["cases"].get("holdout") else "dev"
            for layer, metric in HEADLINES[:6]:
                value, n = metric_value(((scores.get(gate_split) or {}).get(layer) or {}).get(metric))
                base["headline"][f"{layer}/{metric}"] = {"value": value, "n": n, "split": gate_split}
            base["strict_failures"] = len(scores.get("strict_failures") or [])
        elif kind == "dialects":
            rep = read_json(d / "report.json") or {}
            summ = rep.get("summary") or {}
            for key in ("label consistent across all wordings", "amounts consistent across all wordings"):
                value, n = metric_value(summ.get(key))
                base["headline"][key] = {"value": value, "n": n}
            judge = summ.get("judge") or {}
            base["headline"]["judge mean"] = {"value": judge.get("mean"), "n": judge.get("n")}
            base["cases"] = {"dev": (rep.get("meta") or {}).get("text_turns")}
            base["misses"] = len(summ.get("misses") or [])
        elif kind == "calibration":
            cal = read_json(d / "calibration.json") or {}
            base |= {"prompt_version": cal.get("prompt_version"), "passed": cal.get("passed"),
                     "headline": {"mean": {"value": cal.get("mean"), "n": cal.get("scored")},
                                  "min": {"value": cal.get("min"), "n": cal.get("scored")}}}
        return base

    def list_runs(self) -> list[dict[str, Any]]:
        return [self.summary(d) for d in self.run_dirs()]

    def get_run(self, raw_id: str) -> dict[str, Any] | None:
        d = self._dir(raw_id)
        if d is None:
            return None
        files = [d / f for f in ("run.json", "scores.json", "report.json", "calibration.json", "failures.jsonl",
                                 "compare.json", "holdout/failures.jsonl")]
        return self.cache.get(f"run:{d.name}", files, lambda: self._detail(d))

    def _detail(self, d: Path) -> dict[str, Any]:
        summary = self.summary(d)
        if summary["kind"] == "eval":
            return {**summary, **self._eval_detail(d)}
        if summary["kind"] == "dialects":
            return {**summary, **self._dialects_detail(d)}
        if summary["kind"] == "calibration":
            cal = read_json(d / "calibration.json") or {}
            scores = [{k: s.get(k) for k in ("id", "turn", "score", "reason")} for s in cal.get("scores") or []]
            return {**summary, "calibration": {k: cal.get(k) for k in (
                "prompt_version", "model", "cases", "answers", "scored", "errors", "mean", "min", "distribution",
                "passed")}, "scores": scores}
        return summary

    def _eval_detail(self, d: Path) -> dict[str, Any]:
        run, scores = read_json(d / "run.json") or {}, read_json(d / "scores.json") or {}
        dev = scores.get("dev") or {}
        hold = clean_split_scores(scores.get("holdout") or {}, holdout=True)
        layers = []
        for layer in LAYERS:
            dl, hl = dev.get(layer) or {}, hold.get(layer) or {}
            if not dl and not hl:
                continue
            metrics = []
            for metric in dict.fromkeys([*dl, *hl]):
                if not isinstance(dl.get(metric, hl.get(metric)), dict):
                    continue
                metrics.append({"metric": metric, "dev": dl.get(metric), "holdout": hl.get(metric),
                                "direction": direction(metric)})
            counts = {k: {"dev": dl.get(k), "holdout": hl.get(k)} for k in dict.fromkeys([*dl, *hl])
                      if not isinstance(dl.get(k, hl.get(k)), dict)}
            layers.append({"layer": layer, "label": LAYER_LABELS.get(layer, layer), "metrics": metrics,
                           "counts": counts})
        # failures: dev in full (grouped by layer and cause), holdout ids only
        dev_fail = read_jsonl(d / "failures.jsonl", _dev_failure)
        groups: dict[str, dict[str, Any]] = {}
        for row in dev_fail:
            layer, cause = cause_of(row)
            g = groups.setdefault(cause, {"cause": cause, "layer": layer, "count": 0, "rows": []})
            g["count"] += 1
            g["rows"].append(row)
        hold_fail = read_jsonl(d / "holdout" / "failures.jsonl", ids_only)
        compare = read_json(d / "compare.json") or run.get("compare")
        if isinstance(compare, dict):
            compare = {**compare, "worse_turns": [
                r if r.get("split") == "dev" else {k: r.get(k) for k in ("split", *HOLDOUT_ID_FIELDS)}
                for r in compare.get("worse_turns") or []]}
        safe_run = {k: run.get(k) for k in (
            "name", "started_at", "duration_s", "split", "sample_per_type", "limit", "concurrency", "stopped",
            "chain_failures", "commit", "services", "cases_per_type", "turns_selected", "full", "speech_out_per_split",
            "voice_calls", "robustness", "budget", "max_calls", "not_run", "apertus_calls", "judge", "retrieval",
            "retrieval_reference")}
        if isinstance(run.get("service_health"), dict):
            safe_run["service_health"] = {k: {"status": (v or {}).get("status"), "ms": (v or {}).get("ms")}
                                          for k, v in run["service_health"].items()}
        return {
            "run": safe_run, "layers": layers, "gate_rows": scores.get("gates") or {}, "gap": scores.get("gap") or [],
            "gap_detail": scores.get("gap_detail") or [], "strict_failures_list": scores.get("strict_failures") or [],
            "not_run": scores.get("not_run") or {}, "guard_reference": scores.get("guard_reference"),
            "breakdown": {"dev": dev.get("breakdown") or {}, "holdout": hold.get("breakdown") or {}},
            "by_type": {"label": {"dev": dev.get("answer_label_by_type") or {},
                                  "holdout": hold.get("answer_label_by_type") or {}},
                        "route": {"dev": dev.get("guardrails_route_by_type") or {},
                                  "holdout": hold.get("guardrails_route_by_type") or {}}},
            "latency": {"dev": dev.get("latency_by_step") or {}, "holdout": hold.get("latency_by_step") or {}},
            "failures": {"dev_groups": sorted(groups.values(), key=lambda g: -g["count"]),
                         "dev_total": len(dev_fail), "holdout": hold_fail, "holdout_total": len(hold_fail),
                         "robustness_dev": read_jsonl(d / "robustness_failures.jsonl", _dev_robustness),
                         "robustness_holdout": read_jsonl(d / "holdout" / "robustness_failures.jsonl", ids_only),
                         "speech_in_dev": read_jsonl(d / "speech_in_failures.jsonl", _dev_speech),
                         "speech_in_holdout": read_jsonl(d / "holdout" / "speech_in_failures.jsonl", ids_only),
                         "speech_out_dev": read_jsonl(d / "speech_out_failures.jsonl", _dev_speech),
                         "speech_out_holdout": read_jsonl(d / "holdout" / "speech_out_failures.jsonl", ids_only)},
            "compare": compare,
        }

    def _dialects_detail(self, d: Path) -> dict[str, Any]:
        rep = read_json(d / "report.json") or {}
        meta, summ = rep.get("meta") or {}, rep.get("summary") or {}
        misses = [{k: m.get(k) for k in ("level", "key", "trace_id", "failed", "stage", "label", "expected_label",
                                          "verdict", "understand", "amounts", "expected_amounts", "dialect_only")}
                  for m in summ.get("misses") or []]
        judge = summ.get("judge") or {}
        return {"meta": {k: meta.get(k) for k in ("run_id", "text_turns", "clips", "round_trips", "elevenlabs",
                                                  "judge_prompt", "speech_in_model", "services")},
                "by_variety": summ.get("by_variety") or {}, "questions": summ.get("questions") or {},
                "evals50_dev": summ.get("evals50_dev") or {},
                "consistency": {k: summ.get(k) for k in ("label consistent across all wordings",
                                                         "amounts consistent across all wordings")},
                "judge": {"mean": judge.get("mean"), "n": judge.get("n"), "gate": judge.get("gate"),
                          "passed": judge.get("passed"),
                          "low": [{k: x.get(k) for k in ("key", "trace_id", "score", "reason")}
                                  for x in judge.get("low") or []]},
                "audio": summ.get("audio") or {}, "speech_out": summ.get("speech_out") or {}, "miss_rows": misses}

    def metrics(self, raw_id: str) -> dict[str, dict[str, Any]]:
        d = self._dir(raw_id)
        if d is None:
            return {}
        out: dict[str, dict[str, Any]] = {}
        if self._kind_of(d) == "eval":
            scores = read_json(d / "scores.json") or {}
            for split in SPLITS:
                block = scores.get(split) or {}
                for layer in LAYERS:
                    for metric, m in (block.get(layer) or {}).items():
                        value, n = metric_value(m)
                        if value is None and not n:
                            continue
                        dirn = direction(metric)
                        out[f"{split}/{layer}/{metric}"] = {
                            "value": value, "n": n, "lower_better": dirn < 0, "neutral": dirn == 0,
                            "label": metric, "group": f"{LAYER_LABELS.get(layer, layer)} on {split}",
                            "unit": "mean" if isinstance(m, dict) and m.get("mean") is not None else "rate"}
                for step, lat in (block.get("latency_by_step") or {}).items():
                    if isinstance(lat, dict) and lat.get("p95") is not None:
                        out[f"{split}/latency/{step} p95"] = {"value": lat["p95"], "n": lat.get("n"),
                                                              "lower_better": True, "label": f"{step} p95",
                                                              "group": f"Latency on {split}", "unit": "ms"}
        elif self._kind_of(d) == "dialects":
            summ = (read_json(d / "report.json") or {}).get("summary") or {}
            for variety, row in (summ.get("by_variety") or {}).items():
                for metric, m in row.items():
                    value, n = metric_value(m)
                    if value is not None:
                        out[f"dialects/{variety}/{metric}"] = {"value": value, "n": n, "lower_better": False,
                                                               "label": metric, "group": f"Dialect suite: {variety}"}
            for key in ("label consistent across all wordings", "amounts consistent across all wordings"):
                value, n = metric_value(summ.get(key))
                out[f"dialects/all/{key}"] = {"value": value, "n": n, "lower_better": False, "label": key,
                                              "group": "Dialect suite: all varieties"}
        return out

    def case_diff(self, a: str, b: str) -> dict[str, Any]:
        """What got worse from run a to run b case by case (cases.jsonl). Holdout rows: ids only."""
        da, db = self._dir(a), self._dir(b)
        if da is None or db is None:
            return {}
        out: dict[str, Any] = {"worse_turns": [], "splits": {}}
        for split in SPLITS:
            sub = Path("holdout") if split == "holdout" else Path()
            before = {r["id"]: r for r in read_jsonl(da / sub / "cases.jsonl", lambda r: r) if "id" in r}
            now = {r["id"]: r for r in read_jsonl(db / sub / "cases.jsonl", lambda r: r) if "id" in r}
            common = sorted(set(before) & set(now))
            worse = []
            for cid in common:
                for n, then in (before[cid].get("turns") or {}).items():
                    cur = (now[cid].get("turns") or {}).get(n)
                    for check, ok in (then.get("checks") or {}).items():
                        if not ok or (cur and (cur.get("checks") or {}).get(check)):
                            continue
                        if cur and check.startswith("robustness ") and check not in (cur.get("checks") or {}):
                            continue
                        row = {"split": split, "id": cid, "turn": int(n), "trace_id": (cur or {}).get("trace_id")}
                        if split == "dev":
                            row |= {"check": check,
                                    "before": then.get("label") if check == "behaviour" else "pass",
                                    "now": (cur or {}).get("label") if check == "behaviour" and cur else
                                    "fail" if cur else "not run", "trace_id_before": then.get("trace_id")}
                        worse.append(row)
            if split == "holdout":
                worse = list({(r["id"], r["turn"]): r for r in worse}.values())
            out["worse_turns"] += worse
            out["splits"][split] = {"common": len(common), "worse_rows": len(worse),
                                    "worse_cases": len({r["id"] for r in worse})}
        return out

    # --- the /api/evals routes ------------------------------------------------------------------------------
    def providers(self) -> dict[str, Any]:
        return {getattr(s, "kind", s.name): s for s in self.ctx.sources.values() if hasattr(s, "list_runs")}

    def _split_id(self, run_id: str) -> tuple[Any, str]:
        kind, _, raw = run_id.partition(":")
        provider = self.providers().get(kind)
        if provider is None or not raw:
            raise HTTPException(404, "unknown run")
        return provider, raw

    def routes(self, router: APIRouter) -> None:
        router.get("/runs")(self.runs)
        router.get("/runs/{run_id}")(self.run)
        router.get("/compare")(self.compare)
        router.get("/trends")(self.trends)

    async def runs(self, kind: str | None = None) -> dict[str, Any]:
        out = []
        for p in self.providers().values():
            out += p.list_runs()
        if kind:
            out = [r for r in out if r["kind"] in kind.split(",") or r["provider"] in kind.split(",")]
        out.sort(key=lambda r: r.get("started_ms") or 0, reverse=True)
        return {"runs": out}

    async def run(self, run_id: str) -> dict[str, Any]:
        provider, raw = self._split_id(run_id)
        detail = provider.get_run(raw)
        if detail is None:
            raise HTTPException(404, "unknown run")
        return detail

    async def compare(self, a: str = Query(..., description="the earlier run id"),
                      b: str = Query(..., description="the later run id")) -> dict[str, Any]:
        pa, ra = self._split_id(a)
        pb, rb = self._split_id(b)
        detail_b = pb.get_run(rb) or {}
        reused = None
        saved = detail_b.get("compare") if isinstance(detail_b, dict) else None
        if isinstance(saved, dict) and saved.get("before") == ra:
            reused = "compare.json"
        out: dict[str, Any] = {"a": next((r for r in pa.list_runs() if r["id"] == a), {"id": a}),
                               "b": next((r for r in pb.list_runs() if r["id"] == b), {"id": b}),
                               "metrics": diff_metrics(pa.metrics(ra), pb.metrics(rb)), "source": reused or "computed"}
        if reused:
            out["cases"] = {"worse_turns": saved.get("worse_turns") or [], "splits": saved.get("splits") or {}}
        elif pa is pb and hasattr(pa, "case_diff"):
            out["cases"] = pa.case_diff(ra, rb)
        out["worse"] = sum(r["worse"] for r in out["metrics"])
        out["better"] = sum(r["better"] for r in out["metrics"])
        return out

    async def trends(self) -> dict[str, Any]:
        series: dict[str, dict[str, Any]] = {}
        runs = sorted((r for r in self.list_runs() if r["kind"] == "eval"), key=lambda r: r["started_ms"] or 0)
        for r in runs:
            m = self.metrics(r["id"].split(":", 1)[1])
            for layer, metric in HEADLINES:
                for split in SPLITS:
                    point = m.get(f"{split}/{layer}/{metric}")
                    s = series.setdefault(f"{layer}/{metric}", {
                        "key": f"{layer}/{metric}", "label": f"{LAYER_LABELS.get(layer, layer)}: {metric}",
                        "lower_better": direction(metric) < 0, "provider": "eval", "points": defaultdict(list)})
                    if point and point.get("value") is not None and point.get("n"):
                        s["points"][split].append({"run": r["id"], "name": r["name"], "t": r["started_ms"],
                                                   "value": point["value"], "n": point["n"]})
            m_lat = m.get("dev/latency/total p95") or m.get("holdout/latency/total p95")
            s = series.setdefault("latency/total p95", {"key": "latency/total p95", "label": "Chain: total p95 (ms)",
                                                        "lower_better": True, "provider": "eval", "unit": "ms",
                                                        "points": defaultdict(list)})
            if m_lat:
                s["points"]["dev" if m.get("dev/latency/total p95") else "holdout"].append(
                    {"run": r["id"], "name": r["name"], "t": r["started_ms"], "value": m_lat["value"],
                     "n": m_lat["n"]})
        for p in self.providers().values():
            if p is not self and hasattr(p, "trend_series"):
                for s in p.trend_series():
                    series[s["key"]] = s
        return {"series": [{**s, "points": dict(s["points"])} for s in series.values()]}
