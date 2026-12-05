"""Eval runs: list over every provider, run detail, compare (computed and reused), trends; holdout ids only."""

from __future__ import annotations

import json
from typing import Any

from devdash.demo import HOLDOUT_SENTINEL, case_ids


def run_id(repo: dict[str, Any], key: str) -> str:
    return f"eval:{repo[key].name}"


def test_runs_list_every_provider(client: Any) -> None:
    runs = client.get("/api/evals/runs").json()["runs"]
    kinds = {r["kind"] for r in runs}
    assert kinds == {"eval", "dialects", "calibration", "guard", "knowledge"}
    starts = [r["started_ms"] for r in runs]
    assert starts == sorted(starts, reverse=True)
    fix1 = next(r for r in runs if r["name"] == "fix1")
    assert fix1["cases"] == {"dev": 20, "holdout": 20}
    assert fix1["gates"]["holdout"] == {"pass": 1, "fail": 1, "no_data": 0}
    assert fix1["headline"]["answer/label accuracy"]["split"] == "holdout"
    only_guard = client.get("/api/evals/runs", params={"kind": "guard"}).json()["runs"]
    assert len(only_guard) == 3 and {r["kind"] for r in only_guard} == {"guard"}


def test_run_detail_layers_side_by_side(client: Any, repo: dict[str, Any]) -> None:
    d = client.get(f"/api/evals/runs/{run_id(repo, 'run_b')}").json()
    layers = {layer["layer"]: layer for layer in d["layers"]}
    label = next(m for m in layers["answer"]["metrics"] if m["metric"] == "label accuracy")
    assert label["dev"]["total"] == 24 and label["holdout"]["passed"] == 16
    under = next(m for m in layers["guardrails"]["metrics"] if m["metric"].startswith("under-block"))
    assert under["direction"] == -1
    judge = next(m for m in layers["answer_meaningful"]["metrics"] if m["metric"] == "judge mean score")
    assert isinstance(judge["dev"]["low"], list) and judge["holdout"]["low"] == 2  # holdout examples: a count
    assert d["gap"][0]["metric"] == "label accuracy"
    assert "data" not in d["run"]  # local paths of the eval set are not needed
    groups = {g["cause"]: g for g in d["failures"]["dev_groups"]}
    assert "guardrails: under-block" in groups and groups["answer: label accuracy"]["count"] == 1
    assert d["latency"]["dev"]["total"]["p95"] == 21000


def test_holdout_failures_are_ids_only(client: Any, repo: dict[str, Any]) -> None:
    d = client.get(f"/api/evals/runs/{run_id(repo, 'run_b')}").json()
    rows = d["failures"]["holdout"]
    assert rows and all(set(r) <= {"id", "turn", "trace_id"} for r in rows)
    assert HOLDOUT_SENTINEL not in json.dumps(d)


def test_compare_computed(client: Any, repo: dict[str, Any]) -> None:
    c = client.get("/api/evals/compare", params={"a": run_id(repo, "run_a"), "b": run_id(repo, "run_b")}).json()
    assert c["source"] == "computed"
    m = {r["key"]: r for r in c["metrics"]}
    dev_label = m["dev/answer/label accuracy"]
    assert dev_label["delta"] > 0 and dev_label["better"] and not dev_label["worse"]
    hold_label = m["holdout/answer/label accuracy"]
    assert hold_label["delta"] < 0 and hold_label["worse"]
    worse = c["cases"]["worse_turns"]
    dev_ids, hold_ids = case_ids("dev", n=4), case_ids("holdout", n=3)
    assert any(r["split"] == "dev" and r["id"] == dev_ids[1] and r["check"] == "behaviour" for r in worse)
    hold = [r for r in worse if r["split"] == "holdout"]
    assert hold and hold[0]["id"] == hold_ids[0]
    assert all(set(r) <= {"split", "id", "turn", "trace_id"} for r in hold)
    assert HOLDOUT_SENTINEL not in json.dumps(c)


def test_compare_reuses_compare_json(client: Any, repo: dict[str, Any]) -> None:
    saved = {"before": repo["run_a"].name, "now": repo["run_b"].name,
             "worse_turns": [{"split": "dev", "id": "X-001", "turn": 1, "check": "numbers", "before": "pass",
                              "now": "fail", "trace_id": "t"},
                             {"split": "holdout", "id": "Y-001", "turn": 1, "trace_id": "u",
                              "check": HOLDOUT_SENTINEL}],
             "splits": {"dev": {"common": 4}}}
    (repo["run_b"] / "compare.json").write_text(json.dumps(saved))
    c = client.get("/api/evals/compare", params={"a": run_id(repo, "run_a"), "b": run_id(repo, "run_b")}).json()
    assert c["source"] == "compare.json"
    assert c["cases"]["worse_turns"][0]["id"] == "X-001"
    assert HOLDOUT_SENTINEL not in json.dumps(c)


def test_compare_guard_runs_and_unknown(client: Any) -> None:
    runs = client.get("/api/evals/runs", params={"kind": "guard"}).json()["runs"]
    c = client.get("/api/evals/compare", params={"a": runs[-1]["id"], "b": runs[0]["id"]}).json()
    acc = next(r for r in c["metrics"] if r["key"] == "guard/accuracy")
    assert acc["better"] and acc["delta"] > 0
    under = next(r for r in c["metrics"] if r["key"] == "guard/under_block")
    assert under["lower_better"] and under["better"]
    assert client.get("/api/evals/compare", params={"a": "eval:nope", "b": "x:y"}).status_code == 404
    assert client.get("/api/evals/runs/eval:..%2F..%2Fetc").status_code == 404


def test_dialects_calibration_knowledge_detail(client: Any, repo: dict[str, Any]) -> None:
    dia = client.get(f"/api/evals/runs/eval:{repo['dialects'].name}").json()
    assert dia["kind"] == "dialects" and set(dia["by_variety"]) == {"basel", "bern"}
    assert dia["miss_rows"][0]["trace_id"] == "t0003" and "text" not in dia["miss_rows"][0]
    assert "dialect words" not in json.dumps(dia)  # wordings stay in the report file
    cal = client.get(f"/api/evals/runs/eval:{repo['calibration'].name}").json()
    assert cal["calibration"]["passed"] is True
    know = next(r for r in client.get("/api/evals/runs").json()["runs"] if r["kind"] == "knowledge")
    k = client.get(f"/api/evals/runs/{know['id']}").json()
    assert k["summary"]["eval"]["hybrid"]["hit@5"] == 0.6 and k["case_rows"][0]["first_hit"] == 1


def test_trends(client: Any) -> None:
    series = {s["key"]: s for s in client.get("/api/evals/trends").json()["series"]}
    label = series["answer/label accuracy"]
    assert [p["value"] for p in label["points"]["dev"]] == [round(18 / 24, 4), round(20 / 24, 4)]
    assert len(label["points"]["holdout"]) == 2 and label["points"]["holdout"][0]["n"] == 24
    assert series["privacy/identifier leaks"]["lower_better"]
    assert len(series["guard/accuracy"]["points"]["hybrid"]) == 2
    assert series["knowledge/hit@5"]["points"]["eval"][0]["value"] == 0.6
