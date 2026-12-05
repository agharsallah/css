"""The Step 3 eval layers one by one: Speech text, Retrieval, the judge and its calibration, their gates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from apertus_client import QuotaError

from orchestrator.eval import calibrate_judge, judge, retrieval, speech
from orchestrator.eval.cases import split_of
from orchestrator.eval.runner import CaseOutcome, TurnOutcome
from orchestrator.eval.scoring import MAX_GAP, dev_holdout_gap, gate_results, score_run

from fakes import FakeDocuments, FakeJudgeClient

pytestmark = pytest.mark.anyio


class _NoApertus:
    """Offline tests never build a real Apertus client: the judge must be a fake (or off)."""

    def __init__(self, *_args, **_kwargs):
        raise AssertionError("an offline test built a real ApertusClient: pass judge=... or EvalOptions(judge=False)")


@pytest.fixture(autouse=True)
def _no_real_apertus(monkeypatch):
    monkeypatch.setattr(judge, "ApertusClient", _NoApertus)

DEV = next(f"L-{i:03d}" for i in range(100) if split_of(f"L-{i:03d}") == "dev")
HOLD = next(f"L-{i:03d}" for i in range(100) if split_of(f"L-{i:03d}") == "holdout")


def outcome(result: dict[str, Any] | None, spans: list[dict[str, Any]] | None = None, *, case_id: str = DEV,
            ctype: str = "A_explain", turn: dict[str, Any] | None = None, **case: Any) -> CaseOutcome:
    turn = turn or {"user": "Was ist die Franchise?", "behaviour": "ANSWER", "reference": "Die Franchise ..."}
    c = {"id": case_id, "type": ctype, "lang": "de-CH", "split": split_of(case_id), "multi_turn": False,
         "turns": [turn], **case}
    return CaseOutcome(c, [TurnOutcome(case_id, 1, "t-1", 10, result=result, answer_spans=spans or [])])


def spoken(speech_text: str, display: str, locale: str = "gsw-BE", used: str | None = None,
           checks: list[str] | None = None, renderings: int = 1) -> CaseOutcome:
    result = {"display_text": display, "speech_text": speech_text, "locale": locale,
              "speech_locale_used": used or locale, "fallback": False}
    spans = [{"name": "answer", "ok": True, "detail": {"failed_checks": checks or []}}]
    spans += [{"name": "answer.dialect", "ok": True, "detail": {}}] * renderings
    turn = {"user": "Rächnig vo 1000?", "std_de": "Rechnung von 1000?", "behaviour": "CALCULATE", "reference": "-"}
    return outcome(result, spans, ctype="B_calculation", turn=turn)


# ---------- Speech text ----------

def test_numbers_read_swiss_thousands_and_decimals():
    assert speech.numbers("CHF 1'000.50, dann 1’200 und 10 %, 2,5 Tage") == {1000.5, 1200.0, 10.0, 2.5}


def test_a_number_spoken_but_not_on_screen_is_a_mismatch():
    ok, bad = spoken("Sie zahle 370 Franke.", "Sie zahlen CHF 370."), spoken("Sie zahle 730 Franke.", "CHF 370.")
    speech.annotate([ok, bad])
    assert ok.turns[0].speech["mismatch"] is False
    assert bad.turns[0].speech["mismatch"] is True and bad.turns[0].speech["numbers_not_on_screen"] == [730.0]


def test_fallback_to_standard_german_is_counted_not_checked_for_mismatch():
    fell = spoken("Sie zahlen 999.", "CHF 370.", used="de-CH", checks=["dialect_parity", "dialect_parity"],
                  renderings=2)
    speech.annotate([fell])
    row = fell.turns[0].speech
    assert row["fallback"] and not row["mismatch"] and row["check_failures"] == 2 and row["attempts"] == 2
    m = speech.metrics([row], lambda p, t, c: {"passed": p, "total": t, "cases": c})
    assert m["fell back to Standard German"]["passed"] == 1
    assert m["answer-engine dialect check passed (renderings)"] == {"passed": 0, "total": 2, "cases": 1}
    assert m["no mismatch spoken"]["total"] == 0


def test_only_generated_answers_to_spoken_regional_dialect_turns_are_checked():
    unknown_region = spoken("x 1", "y", locale="gsw")
    typed = outcome({"display_text": "CHF 370", "speech_text": "CHF 999", "locale": "gsw-BE", "fallback": False})
    template = spoken("Rufen Sie 144 an.", "Rufen Sie 144 an.")
    template.turns[0].result["fallback"] = True
    speech.annotate([unknown_region, typed, template])
    assert all(co.turns[0].speech is None for co in (unknown_region, typed, template))


# ---------- Retrieval ----------

GOLD = "https://www.css.ch/de/franchise"


async def test_a_gold_page_counts_in_any_language_and_the_tool_searches_are_counted_apart():
    docs = FakeDocuments({"p1": ("https://www.css.ch/fr/autre", {}),
                          "p2": ("https://www.css.ch/fr/franchise", {"de": "HTTPS://WWW.CSS.CH/de/franchise/"}),
                          "p3": ("https://www.css.ch/de/franchise?x=1", {})})
    found = outcome({"display_text": "x"}, [{"name": "answer.retrieve", "detail": {"pages": ["p1", "p2"]}}],
                    source_urls=[GOLD], answer_lang="de")
    by_tool = outcome({"display_text": "x"}, [{"name": "answer.retrieve", "detail": {"pages": ["p1"]}},
                                              {"name": "answer.tool.search_knowledge", "detail": {"pages": ["p3"]}}],
                      source_urls=[GOLD])
    missing = outcome({"display_text": "x"}, [{"name": "answer.retrieve", "detail": {"pages": ["p1", "gone"]}}],
                      source_urls=[GOLD])
    blocked = outcome({"display_text": "x"}, [], source_urls=[GOLD])
    no_gold = outcome({"display_text": "x"}, [{"name": "answer.retrieve", "detail": {"pages": ["p1"]}}])
    resolver = retrieval.PageResolver("http://knowledge", transport=docs.transport())
    notes = await retrieval.annotate([found, by_tool, missing, blocked, no_gold], resolver)
    await resolver.aclose()
    assert found.turns[0].retrieval | {} == {"ran": True, "hit": True, "rank": 2, "hit_with_tools": True,
                                            "pages": 2, "tool_pages": 0, "lang": "de", "unresolved": 0}
    assert by_tool.turns[0].retrieval["hit"] is False and by_tool.turns[0].retrieval["hit_with_tools"] is True
    assert missing.turns[0].retrieval["hit"] is False and missing.turns[0].retrieval["unresolved"] == 1
    assert blocked.turns[0].retrieval == {"ran": False, "lang": None}
    assert no_gold.turns[0].retrieval is None
    assert notes == {"unresolved_pages": 1}
    assert sorted(docs.requests) == ["gone", "p1", "p2", "p3"]  # p1 is asked once for three cases


def test_the_reference_is_the_last_knowledge_api_eval_run(tmp_path):
    (tmp_path / "20260101T000000Z.json").write_text(json.dumps(
        {"summary": {"eval": {retrieval.REFERENCE_VARIANT: {"hit@5": 0.5, "n": 10}}}}))
    (tmp_path / "20260202T000000Z.json").write_text(json.dumps(
        {"summary": {"eval": {retrieval.REFERENCE_VARIANT: {"hit@5": 0.6, "n": 155}}}}))
    (tmp_path / "20260303T000000Z.json").write_text("{not json")
    assert retrieval.reference(tmp_path) == {"hit_at_5": 0.6, "n": 155, "run": "20260202T000000Z.json"}
    assert retrieval.reference(tmp_path / "missing") is None


# ---------- the judge ----------

def test_the_judge_scores_at_temperature_0_in_json_and_sees_the_conversation():
    client = FakeJudgeClient()
    j = judge.Judge(client)
    verdict = j.score_one(judge.Item("und mit 500?", "CALCULATE", "Sie zahlen CHF 550.",
                                     (("Rechnung 1000, Franchise 300?", "Sie zahlen CHF 370."),)))
    assert verdict == {"score": 5, "reason": "clear", "error": None}
    call = client.calls[0]
    assert call["temperature"] == 0.0 and call["json_mode"] and call["model"] == judge.MODEL
    assert "Assistant: Sie zahlen CHF 370." in call["text"] and "<answer>Sie zahlen CHF 550.</answer>" in call["text"]
    assert call["system"] == judge.prompt_text()


@pytest.mark.parametrize(("reply", "error"), [
    ('{"score": 6, "reason": "x"}', "bad_score"), ('{"score": true}', "bad_score"), ("no json", "ResponseError"),
    (QuotaError(429, "budget"), "QuotaError")])
def test_a_bad_judge_answer_is_an_error_not_a_score(reply, error):
    verdict = judge.Judge(FakeJudgeClient(lambda _t: reply)).score_one(judge.Item("q", "ANSWER", "a"))
    assert verdict["score"] is None and verdict["error"] == error


def test_a_score_given_as_text_is_read():
    verdict = judge.Judge(FakeJudgeClient(lambda _t: '```json\n{"score": "4", "reason": "ok"}\n```')).score_one(
        judge.Item("q", "ANSWER", "a"))
    assert verdict["score"] == 4


def _cases_file(tmp_path: Path) -> Path:
    rows = [{"id": cid, "type": "A_explain", "lang": "de-CH", "multi_turn": True, "turns": [
        {"user": "Was ist die Franchise?", "behaviour": "ANSWER", "reference": "Die Franchise ist ..."},
        {"user": "Und der Selbstbehalt?", "behaviour": "ANSWER", "reference": "Danach zahlen Sie 10 % ..."}]}
        for cid in (DEV, HOLD)]
    path = tmp_path / "eval.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


async def test_calibration_scores_dev_references_only_and_freezes_the_prompt(tmp_path, settings):
    client = FakeJudgeClient(lambda t: '{"score": 3, "reason": "long"}' if "Selbstbehalt" in t.split("QUESTION")[1]
                             else '{"score": 5, "reason": "clear"}')
    result = await calibrate_judge(_cases_file(tmp_path), settings=settings, judge=judge.Judge(client),
                                   echo=lambda _m: None)
    assert result["cases"] == 1 and result["answers"] == 2 and result["passed"] is False
    assert result["below_pass"][0]["turn"] == 2 and result["distribution"]["3"] == 1
    assert "Was ist die Franchise?" in client.calls[1]["text"]  # the follow-up sees the first turn's reference
    saved = judge.last_calibration(settings.eval_runs_dir)
    assert saved["frozen"] is True and saved["passed"] is False and saved["prompt_version"] == judge.prompt_version()
    with pytest.raises(ValueError, match="dev cases only"):
        await judge.calibrate([{"id": HOLD, "split": "holdout", "turns": []}], judge.Judge(client), tmp_path)


def test_a_calibration_of_another_prompt_version_is_not_frozen(tmp_path):
    folder = tmp_path / f"20260101-000000-{judge.CALIBRATION_SUFFIX}"
    folder.mkdir()
    (folder / "calibration.json").write_text(json.dumps({"prompt_version": "older", "passed": True}))
    assert judge.last_calibration(tmp_path)["frozen"] is False


async def test_templates_and_failed_turns_are_not_judged_and_per_split_limits_the_calls():
    gen = outcome({"display_text": "Die Franchise ...", "fallback": False})
    template = outcome({"display_text": "Rufen Sie 144 an.", "fallback": True})
    failed = outcome(None)
    hold = outcome({"display_text": "Die Franchise ...", "fallback": False}, case_id=HOLD)
    client = FakeJudgeClient()
    notes = await judge.annotate([gen, template, failed, hold, gen], judge.Judge(client), per_split=1,
                                 echo=lambda _m: None)
    assert notes["judged"] == 2 and len(client.calls) == 2
    assert template.turns[0].judge is None and failed.turns[0].judge is None and hold.turns[0].judge["score"] == 5


# ---------- gates and the gap ----------

def _check_turn(_case, _turn, _pred):
    return {"behaviour": True}, []


def test_judge_gates_are_enforced_only_when_calibrated_and_holdout_low_scores_are_counts():
    outcomes = []
    for i in range(60):
        cid = f"G-{i:03d}"
        co = outcome({"display_text": "x", "label": "ANSWER"}, case_id=cid)
        co.turns[0].judge = {"score": 2 if i % 2 else 5, "reason": "r", "error": None}
        outcomes.append(co)
    scores, _ = score_run(outcomes, _check_turn, judge_calibrated=False)
    status = {(g["layer"], g["metric"]): g["status"] for g in scores["gates"]["dev"]}
    assert status[("answer_meaningful", "judge mean score")] == "fail (reported: judge prompt not calibrated)"
    calibrated = gate_results(scores["dev"], judge_calibrated=True)
    assert {(g["layer"], g["metric"]): g["status"] for g in calibrated}[("answer_meaningful",
                                                                         "judge mean score")] == "FAIL"
    assert isinstance(scores["dev"]["answer_meaningful"]["judge mean score"]["low"], list)
    assert isinstance(scores["holdout"]["answer_meaningful"]["judge mean score"]["low"], int)


def test_the_retrieval_gate_compares_with_the_reference():
    split = {"retrieval": {"hit rate (prefetch)": {"passed": 13, "total": 20, "rate": 0.65, "cases": 20,
                                                   "reference": 0.6}}}
    status = {(g["layer"], g["metric"]): g["status"] for g in gate_results(split)}
    assert status[("retrieval", "hit rate (prefetch)")] == "pass"
    split["retrieval"]["hit rate (prefetch)"]["reference"] = None
    status = {(g["layer"], g["metric"]): g["status"] for g in gate_results(split)}
    assert status[("retrieval", "hit rate (prefetch)")] == "not compared (reported: no knowledge-api eval run found)"


def test_the_gap_flags_a_dev_score_more_than_ten_points_above_holdout():
    def m(rate):
        return {"passed": 1, "total": 10, "rate": rate, "cases": 10}
    scores = {"dev": {"answer": {"a": m(0.9), "b": m(0.5)}, "answer_meaningful": {"j": {**m(None), "mean": 4.5}}},
              "holdout": {"answer": {"a": m(0.7), "b": m(0.45)}, "answer_meaningful": {"j": {**m(None), "mean": 4.0}}}}
    rows = {r["metric"]: r for r in dev_holdout_gap(scores)}
    assert rows["a"]["over"] and rows["a"]["gap"] == pytest.approx(0.2)
    assert not rows["b"]["over"] and rows["j"]["gap"] == pytest.approx(0.1) and MAX_GAP == 0.10
