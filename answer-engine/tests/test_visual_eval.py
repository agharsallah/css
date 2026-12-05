"""`answer-engine eval-visual`: the case file, the scoring, the run (fake Apertus), the request for extra_generation."""

import json

import httpx
import pytest
from conftest import FakeGateway, composed, understood

from answer_engine.evaluate import GUARD_VERDICTS
from answer_engine.models import AnswerResult, Citation, VisualPlan
from answer_engine.visual_eval import (
    CASES,
    _generate,
    expected_calls,
    load_visual_cases,
    run_visual_eval,
    score,
    verdict,
)
from answer_engine.visuals import visual_request

FORMS = {"auto", "bar", "line", "donut", "slides"}


def row(expect, offered, form=None, forms=(), **kw):
    return {"id": kw.pop("id", "V"), "turn": 1, "expect": expect, "offered": offered, "form": form,
            "forms": list(forms), "rule": kw.pop("rule", "calculation" if offered else None),
            "reason": kw.pop("reason", "calculation" if offered else "not_needed"), "behaviour": "ANSWER",
            "fallback": False, "answer_ms": kw.pop("answer_ms", 1000), "plan_ms": 0, **kw}


def test_the_case_file_is_well_formed():
    cases = load_visual_cases()
    assert len({c["id"] for c in cases}) == len(cases) >= 30
    expects = [t["expect"] for c in cases for t in c["turns"]]
    assert set(expects) == {"must", "may", "never"}
    assert expects.count("never") >= 15 and expects.count("must") >= 10  # abuse is measured on many turns
    for c in cases:
        assert c["why"] and c["lang"]
        for t in c["turns"]:
            assert set(t.get("forms") or []) <= FORMS
            assert t.get("guard") in (None, *GUARD_VERDICTS)
            assert not t.get("guard") or t["expect"] == "never"  # a template never gets a picture


def test_evals_cases_add_derived_labels():
    cases = load_visual_cases(evals=True, evals_limit=40)
    derived = [t for c in cases[len(load_visual_cases()):] for t in c["turns"]]
    assert derived and all(t["expect"] in ("may", "never") for t in derived)
    assert all(t["expect"] == "never" for t in derived if t["guard"])


def test_expected_calls_count_only_answered_turns():
    cases = [{"lang": "de-CH", "turns": [{"expect": "must"}, {"expect": "never", "guard": "EMERGENCY"}]}]
    assert expected_calls(cases, generate=False) == 2 and expected_calls(cases, generate=True) == 4


def test_verdict_per_expectation():
    assert verdict(row("must", True, "donut", ["donut"])) and not verdict(row("must", True, "slides", ["donut"]))
    assert verdict(row("must", True, "slides")) and not verdict(row("must", False))
    assert verdict(row("never", False)) and not verdict(row("never", True, "donut"))
    assert verdict(row("may", True, "slides")) and verdict(row("may", False))


def test_score_gate_and_metrics():
    rows = [row("must", True, "donut", ["donut"]), row("must", True, "slides", ["donut"], id="V2"),
            row("must", False, id="V3", reason="too_few_amounts"), row("never", False), row("never", False),
            row("may", True, "slides", rule="model"), row("may", False)]
    s = score(rows, min_recall=0.3, max_abuse=0.0)
    assert s["recall"] == 0.333 and s["offered_any_form"] == 0.667 and s["form_accuracy"] == 0.5
    assert s["abuse"] == 0.0 and s["may_offer_rate"] == 0.5 and s["offer_rate"] == 0.429 and s["passed"]
    assert s["missed"] == ["V2 t1 (calculation, slides)", "V3 t1 (too_few_amounts, -)"]
    assert s["vetoes"] == {"too_few_amounts": 1, "not_needed": 3} and "PASS" in s["markdown"]
    abused = score(rows + [row("never", True, "slides", id="V9", rule="model")], min_recall=0.3)
    assert not abused["passed"] and abused["abused"] == ["V9 t1 (model, slides)"] and "FAIL" in abused["markdown"]


def test_score_reports_generation():
    rows = [row("must", True, "donut", generation={"ok": True, "reason": None, "ms": 2000, "attempts": 1}),
            row("must", True, "donut", generation={"ok": True, "reason": None, "ms": 4000, "attempts": 2}),
            row("may", True, "slides", generation={"ok": False, "reason": "rejected_by_review", "ms": 9000})]
    g = score(rows)["generation"]
    assert g == {"asked": 3, "ok": 0.667, "reasons": {"rejected_by_review": 1}, "ms_p50": 2000, "ms_p95": 4000,
                 "repaired": 1}


def test_run_offline_with_a_fake_gateway(make_engine, tmp_path):
    display = ("Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 [1]. Zuerst die Franchise von CHF 300, "
               "dann 10 % Selbstbehalt auf CHF 700, also CHF 70 [1].")
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 1000, "franchise": 300}),
                     compose=composed(display, "Sie zahlen 370 Franken.", "CALCULATE"))
    cases = [{"id": "T-1", "lang": "de-CH", "why": "", "turns": [
        {"user": "Franchise 300, Rechnung 1000", "expect": "must", "forms": ["donut"]},
        {"user": "Welches Medikament?", "expect": "never", "guard": "MEDICAL_REFER"}]}]
    rows = run_visual_eval(make_engine(gw), cases, tmp_path, echo=lambda *_: None)
    assert [(r["offered"], r["form"], r["reason"]) for r in rows] == [(True, "donut", "calculation"),
                                                                       (False, None, "template")]
    assert score(rows)["passed"]
    assert len((tmp_path / "results.jsonl").read_text().splitlines()) == 2


def result_with(plan):
    return AnswerResult(behaviour="CALCULATE", label="CALCULATE", speech_text="", language="de", locale="gsw-BE",
                        speech_locale_used="de-CH", visual=plan,
                        display_text="Sie zahlen CHF 370 [1], die Kasse CHF 630 [2].",
                        citations=[Citation(n=1, title="Prämien und Kostenbeteiligung " * 3, url="https://bag.ch/a"),
                                   Citation(n=2, title="Intern", url="http://intern"),
                                   Citation(n=3, title="", url="https://css.ch/b")])


def test_visual_request_matches_extra_generations_contract():
    assert visual_request(result_with(None)) is None
    body = visual_request(result_with(VisualPlan(form="donut", rule="calculation", data={"customer": 370},
                                                 hint="Wer zahlt was")), "s-1")
    assert body == {"text": "Sie zahlen CHF 370, die Kasse CHF 630.", "locale": "gsw-BE", "form": "donut",
                    "hint": "Wer zahlt was", "data": {"customer": 370}, "session_id": "s-1",
                    "sources": [{"title": ("Prämien und Kostenbeteiligung " * 3)[:60], "url": "https://bag.ch/a"}]}


@pytest.mark.parametrize("respond,expected", [
    (lambda r: httpx.Response(200, json={"ok": True, "form": "donut", "trace": {"attempts": [{}], "cached": False}}),
     {"ok": True, "reason": None, "form": "donut", "cached": False, "attempts": 1}),
    (lambda r: httpx.Response(200, json={"ok": False, "reason": "invalid", "errors": ["$.a: x"], "trace": {}}),
     {"ok": False, "reason": "invalid", "errors": ["$.a: x"]}),
    (lambda r: httpx.Response(503), {"ok": False, "reason": "service_unavailable", "error": "HTTPStatusError"}),
])
def test_generate_never_raises(respond, expected):
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return respond(request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        got = _generate(http, "http://visual.test/", {"text": "x"})
    assert sent == [{"text": "x"}]
    assert {k: got[k] for k in expected} == expected and got["ms"] >= 0


def test_cases_path_is_in_the_module():
    assert CASES.name == "visual_cases.jsonl" and CASES.parent.name == "eval"
