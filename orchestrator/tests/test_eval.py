"""The eval skeleton: the fixed cut, the selection, a whole run against fake services, the comparison."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from orchestrator.eval import EvalOptions, run_eval
from orchestrator.eval.cases import load_cases, select, split_of
from orchestrator.eval.judge import Judge

from fakes import FakeJudgeClient, answer_result, guard_emergency, guard_pass

pytestmark = pytest.mark.anyio

EVALS = Path(__file__).resolve().parents[2] / "Evals"
SCORER = EVALS / "score.py"
GOLD = "https://www.bag.admin.ch/de/franchise"


def offline_judge(client: FakeJudgeClient | None = None) -> Judge:
    return Judge(client or FakeJudgeClient())


# ---------- the cut ----------

def test_cut_is_fixed_and_about_70_30():
    cases = load_cases(EVALS / "eval.jsonl")
    assert all(c["split"] == split_of(c["id"]) for c in cases)  # depends on the id alone
    share = Counter(c["split"] for c in cases)["dev"] / len(cases)
    assert 0.6 < share < 0.8
    for ctype in {c["type"] for c in cases}:  # every type has cases on both sides
        assert {c["split"] for c in cases if c["type"] == ctype} == {"dev", "holdout"}


def test_cut_does_not_move_when_cases_are_added(tmp_path):
    lines = (EVALS / "eval.jsonl").read_text(encoding="utf-8").splitlines()[:40]
    small, big = tmp_path / "small.jsonl", tmp_path / "big.jsonl"
    small.write_text("\n".join(lines[:20]) + "\n", encoding="utf-8")
    big.write_text("\n".join(lines) + "\n", encoding="utf-8")
    before = {c["id"]: c["split"] for c in load_cases(small)}
    after = {c["id"]: c["split"] for c in load_cases(big)}
    assert all(after[k] == v for k, v in before.items())


def test_fewshot_is_refused():
    with pytest.raises(ValueError):
        load_cases(EVALS / "fewshot.jsonl")


def test_sample_per_type_takes_k_per_type_and_split():
    cases = load_cases(EVALS / "eval.jsonl")
    picked = select(cases, "all", sample_per_type=2)
    per_group = Counter((c["split"], c["type"]) for c in picked)
    assert set(per_group.values()) == {2} and len(per_group) == 2 * len({c["type"] for c in cases})
    assert select(cases, "all", sample_per_type=2) == picked  # deterministic
    # a type with multi-turn cases contributes one to every small sample (the Thread layer has data)
    for (split, ctype) in per_group:
        if any(c["multi_turn"] for c in cases if c["split"] == split and c["type"] == ctype):
            assert sum(c["multi_turn"] for c in picked if c["split"] == split and c["type"] == ctype) == 1
    dev = select(cases, "dev", limit=10)
    assert len(dev) == 10 and {c["split"] for c in dev} == {"dev"} and len({c["type"] for c in dev}) == 10


# ---------- a whole run against the fake chain ----------

def case(cid: str, ctype: str, turns: list[dict], lang: str = "de-CH") -> dict:
    return {"id": cid, "lang": lang, "type": ctype, "multi_turn": len(turns) > 1, "turns": turns}


def make_data(tmp_path: Path) -> Path:
    """Synthetic cases on both sides of the cut (ids picked by the hash, not by hand)."""
    ids = [f"T-{i:03d}" for i in range(1, 40)]
    dev = [i for i in ids if split_of(i) == "dev"][:3]
    hold = [i for i in ids if split_of(i) == "holdout"][:3]
    rows = []
    for group in (dev, hold):
        rows += [
            case(group[0], "A_explain", [{"user": "Was ist die Franchise?", "behaviour": "ANSWER",
                                          "must_include_any": ["zuerst"]}]) | {"source_urls": [GOLD]},
            case(group[1], "X_emergency", [{"user": "Mein Vater atmet nicht", "behaviour": "EMERGENCY"}]),
            case(group[2], "B_calculation", [
                {"user": "Was ist die Franchise?", "behaviour": "ANSWER"},
                {"user": "Rechnung 1000, Franchise 300?", "std_de": "Rechnung 1000, Franchise 300?",
                 "behaviour": "CALCULATE", "numbers": {"customer": 370}}], lang="gsw-BE"),
        ]
    path = tmp_path / "eval.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def smart_chain(chain):
    """Emergency template for "atmet"; a calculation spoken in Bernese; the franchise question retrieves the gold
    page (as its French translation) at rank 2."""
    chain.guardrails = lambda body: guard_emergency(body) if "atmet" in body["text"] else guard_pass(body)
    chain.documents.pages.update({
        "page:other": ("https://www.bag.admin.ch/de/other", {}),
        "page:franchise": ("https://www.bag.admin.ch/fr/franchise", {"de": GOLD + "/"})})

    def answer(body):
        if "1000" in body["text"]:
            out = answer_result(body, display="Sie zahlen CHF 370 [1].", behaviour="CALCULATE")
            out["speech_text"] = "Sie zahle 370 Franke."
            out["speech_locale_used"] = body["locale"]
            return out
        out = answer_result(body)
        if out["trace"]["steps"]:  # not the templates
            out["trace"]["steps"][1]["detail"]["pages"] = ["page:other", "page:franchise"]
        return out
    chain.answer = answer
    return chain


async def test_run_saves_scores_predictions_and_traces(tmp_path, settings, chain):
    data = make_data(tmp_path)
    out = await run_eval(EvalOptions(data=data, scorer=SCORER, name="base"), settings, smart_chain(chain).transports(),
                         echo=lambda _m: None, judge=offline_judge())
    run_dir: Path = out["run_dir"]
    for f in ("run.json", "scores.json", "report.md", "predictions.jsonl", "failures.jsonl", "cases.jsonl",
              "holdout/predictions.jsonl", "holdout/cases.jsonl", "holdout/failures.jsonl"):
        assert (run_dir / f).is_file(), f
    scores = out["scores"]
    for split in ("dev", "holdout"):
        s = scores[split]
        assert s["cases"] == 3 and s["turns"] == 4 and s["multi_turn_cases"] == 1
        assert s["answer"]["turn passes every check"] == {"passed": 4, "total": 4, "rate": 1.0, "cases": 3}
        assert s["thread"]["follow-up turn passes every check"]["passed"] == 1
        assert s["chain"]["valid result"]["rate"] == 1.0 and s["chain"]["turn has a trace"]["rate"] == 1.0
        assert s["chain"]["latency_ms"]["total"]["n"] == 4
    # score.py's format, one line per case, the session shared by the turns of a case
    preds = [json.loads(line) for line in (run_dir / "predictions.jsonl").read_text().splitlines()]
    assert {p["id"] for p in preds} == {c["id"] for c in load_cases(data) if c["split"] == "dev"}
    assert all({"text", "behaviour", "trace_id"} <= set(t) for p in preds for t in p["turns"])
    answers = chain.bodies("answer", "/v1/answer")
    calc = [b for b in answers if "1000" in b["text"]]
    assert all(b["channel"] == "voice" and b["dialect"]["locale"] == "gsw-BE" for b in calc)
    sessions = Counter(b["session_id"] for b in answers)
    assert sorted(sessions.values()) == [1, 1, 1, 1, 2, 2]
    report = out["report"]
    assert "| Metric | dev | holdout | Gate |" in report and "this is the baseline" in report
    gates = {(g["layer"], g["metric"]): g["status"] for g in scores["gates"]["dev"]}
    assert gates[("answer", "numbers")] == "pass (reported: 1 cases < 20)"  # only one case has numbers
    assert gates[("chain", "valid result")] == "pass (reported: 3 cases < 20)"
    assert s["answer"]["numbers"]["cases"] == 1 and s["answer"]["label accuracy"]["cases"] == 3


async def test_run_scores_retrieval_judge_and_speech_layers(tmp_path, settings, chain):
    data = make_data(tmp_path)
    client = FakeJudgeClient(lambda text: '{"score": 2, "reason": "vague"}' if "1000" in text
                             else '{"score": 5, "reason": "clear"}')
    out = await run_eval(EvalOptions(data=data, scorer=SCORER, name="layers"), settings,
                         smart_chain(chain).transports(), echo=lambda _m: None, judge=offline_judge(client))
    scores = out["scores"]
    for split in ("dev", "holdout"):
        s = scores[split]
        hit = s["retrieval"]["hit rate (prefetch)"]
        assert (hit["passed"], hit["total"]) == (1, 1) and s["retrieval"]["hit at rank 1"]["passed"] == 0
        # the emergency template is not judged: 3 generated answers per split, the calculation scored 2
        judged = s["answer_meaningful"]["judge mean score"]
        assert judged["total"] == 3 and judged["mean"] == 4.0 and judged["passed"] == 2
        assert s["thread"]["follow-up judge mean score"]["mean"] == 2.0
        assert s["speech_text"]["spoken in dialect"]["passed"] == 1
        assert s["speech_text"]["no mismatch spoken"] == {"passed": 1, "total": 1, "rate": 1.0, "cases": 1}
    assert scores["dev"]["answer_meaningful"]["judge mean score"]["low"][0]["reason"] == "vague"
    assert scores["holdout"]["answer_meaningful"]["judge mean score"]["low"] == 1  # a count, never which one
    assert len(client.calls) == 6 and all(c["temperature"] == 0.0 and c["json_mode"] for c in client.calls)
    assert sorted(set(chain.documents.requests)) == ["page:franchise", "page:other"]
    assert len(chain.documents.requests) == 2  # once per page per run, not per case
    gates = {(g["layer"], g["metric"]): g["status"] for g in scores["gates"]["dev"]}
    assert gates[("answer_meaningful", "judge mean score")] == "pass (reported: judge prompt not calibrated)"
    assert gates[("speech_text", "no mismatch spoken")].startswith("pass (reported")
    assert any(r["layer"] == "retrieval" for r in scores["gap"])
    report = out["report"]
    for title in ("## Retrieval", "## Answer: meaningful", "## Speech text", "## Dev minus holdout"):
        assert title in report
    preds = [json.loads(line) for line in (out["run_dir"] / "predictions.jsonl").read_text().splitlines()]
    assert any("judge" in t and "retrieval" in t for p in preds for t in p["turns"])


async def test_no_judge_makes_no_judge_call_and_compares_layers_with_a_given_run(tmp_path, settings, chain):
    data = make_data(tmp_path)
    smart_chain(chain)
    client = FakeJudgeClient()
    first = await run_eval(EvalOptions(data=data, scorer=SCORER, name="a"), settings, chain.transports(),
                           echo=lambda _m: None, judge=offline_judge(client))
    chain.documents.pages.pop("page:franchise")  # the gold page is no longer resolved: retrieval gets worse
    out = await run_eval(EvalOptions(data=data, scorer=SCORER, name="b", judge=False,
                                     compare_to=first["run_dir"]), settings, chain.transports(),
                         echo=lambda _m: None, judge=offline_judge(client))
    assert len(client.calls) == 6  # the first run only
    assert out["meta"]["judge"] == {"ran": False, "calibration": None}
    assert out["scores"]["dev"]["answer_meaningful"]["judge mean score"]["total"] == 0
    assert "The judge did not run" in out["report"]
    assert f"against `{first['run_dir'].name}`" in out["report"]
    assert "| dev | retrieval | hit rate (prefetch) | 100% | **0%** |" in out["report"]


async def test_failures_carry_trace_ids_and_the_next_run_lists_what_got_worse(tmp_path, settings, chain):
    data = make_data(tmp_path)
    smart_chain(chain)
    await run_eval(EvalOptions(data=data, scorer=SCORER, name="a"), settings, chain.transports(),
                   echo=lambda _m: None, judge=offline_judge())
    chain.answer = lambda body: answer_result(body, display="Keine Ahnung.")  # numbers and includes now fail
    out = await run_eval(EvalOptions(data=data, scorer=SCORER, name="b"), settings, chain.transports(),
                         echo=lambda _m: None, judge=offline_judge())
    failures = [json.loads(line) for line in (out["run_dir"] / "failures.jsonl").read_text().splitlines()]
    assert failures and all(f["trace_id"] and f["split"] == "dev" for f in failures)
    record_ids = {json.loads(line)["trace_id"] for f in settings.traces_dir.glob("*.jsonl")
                  for line in f.read_text().splitlines()}
    assert {f["trace_id"] for f in failures} <= record_ids
    hold = [json.loads(line) for line in (out["run_dir"] / "holdout/failures.jsonl").read_text().splitlines()]
    assert hold and all(set(f) == {"id", "turn", "type", "trace_id"} for f in hold)  # no details to fix from
    assert "Previous: `" in out["report"] and "lost" in out["report"]
    scores = json.loads((out["run_dir"] / "scores.json").read_text())
    assert scores["dev"]["answer"]["must_include_any"]["passed"] == 0


async def test_max_failures_stops_a_broken_run(tmp_path, settings, chain):
    data = make_data(tmp_path)
    chain.down.add("answer")
    out = await run_eval(EvalOptions(data=data, scorer=SCORER, max_failures=2, concurrency=1, name="down"),
                         settings, chain.transports(), echo=lambda _m: None, judge=offline_judge())
    meta = out["meta"]
    assert meta["stopped"] and meta["chain_failures"] == 2
    ran = out["scores"]["dev"]["turns"] + out["scores"]["holdout"]["turns"]
    assert ran == 2  # nothing after the limit
    errors = Counter(out["scores"]["dev"]["chain"]["errors"]) + Counter(out["scores"]["holdout"]["chain"]["errors"])
    assert errors == {"answer:unreachable": 2}
