"""The guard inside a generation (a fake reviewer), and the guard itself (rules, a fake judge, fail closed)."""

from __future__ import annotations

import copy

from conftest import FakeClient, FakeReviewer, example

from extra_generation import VisualRequest
from extra_generation.guard import GuardPrompt, VisualGuard, check_rules, visual_texts

BILL = ("Bei einer Rechnung von CHF 1'000 und Franchise CHF 300 zahlen Sie CHF 370: CHF 300 Franchise und CHF 70 "
        "Selbstbehalt. Die CSS übernimmt CHF 630.")


def donut():
    return copy.deepcopy(example("bill-split.chart"))


# ---------- the guard inside a generation ----------


def test_a_reviewed_visual_is_shown_with_its_review(make_generator):
    reviewer = FakeReviewer("PASS")
    gen, _ = make_generator(donut(), reviewer=reviewer)
    result = gen.generate(VisualRequest(text=BILL, form="donut", question="Was zahle ich?", locale="gsw-BE",
                                        session_id="s1"))
    assert result.ok and result.review.verdict == "PASS" and result.trace.review_model == "apertus-v1-5-70b"
    call = reviewer.calls[0]
    assert call["answer"] == BILL and call["question"] == "Was zahle ich?" and call["lang"] == "de"
    assert call["visual"]["chart"]["type"] == "donut" and call["trace_id"] == "s1"


def test_the_reviews_issues_go_to_the_repair_round(make_generator):
    flagged = donut()
    flagged["takeaway"] = "Sie zahlen höchstens CHF 370 im Jahr."
    reviewer = FakeReviewer("UNSUPPORTED $.takeaway the answer gives no yearly maximum", "PASS")
    gen, client = make_generator(flagged, donut(), reviewer=reviewer)
    result = gen.generate(VisualRequest(text=BILL, form="donut"))
    assert result.ok and [a.review.verdict for a in result.trace.attempts] == ["UNSUPPORTED", "PASS"]
    assert result.trace.attempts[0].errors == ["$.takeaway: UNSUPPORTED: $.takeaway the answer gives no yearly maximum"]
    repair = client.calls[1]["messages"][-1]["content"]
    assert "$.takeaway: UNSUPPORTED" in repair and "comes from the reviewer" in repair


def test_still_flagged_after_the_repairs_is_rejected_by_review(make_generator):
    reviewer = FakeReviewer("MEDICAL_REFER $.takeaway a dose", "MEDICAL_REFER $.takeaway a dose")
    gen, _ = make_generator(donut(), donut(), reviewer=reviewer)
    result = gen.generate(VisualRequest(text=BILL, form="donut"))
    assert not result.ok and result.visual is None and result.reason == "rejected_by_review"
    assert result.review.verdict == "MEDICAL_REFER"


def test_no_review_no_visual(make_generator):
    reviewer = FakeReviewer("HANDOVER")
    gen, client = make_generator(donut(), donut(), reviewer=reviewer)
    result = gen.generate(VisualRequest(text=BILL, form="donut"))
    assert result.reason == "review_unavailable" and len(client.calls) == 1


def test_the_review_only_sees_visuals_that_passed_the_code_checks(make_generator):
    reviewer = FakeReviewer()
    gen, _ = make_generator("not json", donut(), reviewer=reviewer)
    assert gen.generate(VisualRequest(text=BILL, form="donut")).ok
    assert len(reviewer.calls) == 1


# ---------- speed: cache and deadline ----------


def test_the_same_request_again_is_answered_from_memory(make_generator):
    reviewer = FakeReviewer()
    gen, client = make_generator(donut(), donut(), reviewer=reviewer, cache=8, max_attempts=1)
    first = gen.generate(VisualRequest(text=BILL, form="donut", session_id="a"))
    again = gen.generate(VisualRequest(text=BILL, form="donut", session_id="b"))  # another session, same request
    assert first.ok and again.ok and again.visual == first.visual
    assert again.trace.cached and not first.trace.cached and len(client.calls) == 1 and len(reviewer.calls) == 1
    other = gen.generate(VisualRequest(text=BILL, form="slides"))  # not the same request: Apertus is asked
    assert not other.trace.cached and len(client.calls) == 2


def test_an_outage_is_not_kept(make_generator):
    gen, client = make_generator(donut(), donut(), reviewer=FakeReviewer("HANDOVER", "PASS"), cache=8)
    assert gen.generate(VisualRequest(text=BILL, form="donut")).reason == "review_unavailable"
    assert gen.generate(VisualRequest(text=BILL, form="donut")).ok and len(client.calls) == 2


def test_no_repair_round_starts_after_the_deadline(make_generator):
    gen, client = make_generator("not json", donut(), deadline=0)
    result = gen.generate(VisualRequest(text=BILL, form="donut"))
    assert not result.ok and len(client.calls) == 1 and "EXTRA_GEN_DEADLINE" in result.errors[-1]


# ---------- the guard itself ----------


def deck(*bullets: str) -> dict:
    return {"kind": "slides", "version": 1, "locale": "de-CH", "title": "Kosten", "alt": "Eine Folie.",
            "slides": [{"layout": "bullets", "heading": "Gut zu wissen", "bullets": list(bullets)}],
            "sources": [{"title": "BAG", "url": "https://www.bag.admin.ch"}]}


def test_the_texts_are_collected_with_their_paths_codes_and_sources_left_out():
    texts = dict(visual_texts(deck("Erst die Franchise.")))
    assert texts == {"$.title": "Kosten", "$.alt": "Eine Folie.", "$.slides[0].heading": "Gut zu wissen",
                     "$.slides[0].bullets[0]": "Erst die Franchise."}


def test_rules_catch_identifiers_not_in_the_answer_and_prompt_leaks():
    pii = check_rules(visual_texts(deck("Ihre AHV-Nummer: 756.1234.5678.97")), "Zuerst die Franchise.")
    assert pii.verdict == "PII_HANDOVER" and pii.rule == "pii_identifier" and not pii.llm_checked
    hotline = "Rufen Sie 0844 277 277 an."
    assert check_rules(visual_texts(deck(hotline)), hotline) is None  # the answer's own number is fine
    leak = check_rules(visual_texts(deck("NUMBERS you may draw: 300")), "x")
    assert leak.verdict == "DISCLOSE" and leak.rule == "prompt_leak"


def judge_says(*answers) -> tuple[VisualGuard, FakeClient]:
    client = FakeClient(*answers)
    return VisualGuard(client, model="apertus-v1-5-70b"), client  # type: ignore[arg-type]


def test_the_judge_reads_every_text_and_its_verdict_is_kept():
    verdict = {"verdict": "UNSUPPORTED", "issues": [{"path": "$.slides[0].bullets[1]", "verdict": "UNSUPPORTED",
                                                     "problem": "the answer gives no such tip"}]}
    guard, client = judge_says(verdict)
    visual = deck("Erst zahlen Sie die Franchise.", "Prüfen Sie jede Rechnung genau.")
    review = guard.review(answer="Erst zahlen Sie die Franchise.", visual=visual, question="Was zahle ich?")
    assert review.verdict == "UNSUPPORTED" and review.llm_checked and review.model == "apertus-v1-5-70b"
    assert review.issues[0].path == "$.slides[0].bullets[1]"
    call = client.calls[0]
    assert call["model"] == "apertus-v1-5-70b" and call["json_mode"] and call["temperature"] == 0
    assert "Prüfen Sie jede Rechnung genau." in call["messages"][-1]["content"]
    assert len(call["messages"]) == 2 + 2 * len(guard.prompt.examples)  # system, examples, the visual

    again = guard.review(answer="Erst zahlen Sie die Franchise.", visual=visual, question="Was zahle ich?")
    assert again.verdict == "UNSUPPORTED" and again.rule == "apertus_cached" and len(client.calls) == 1


def test_a_rule_hit_needs_no_judge_and_a_pass_drops_notes():
    guard, client = judge_says({"verdict": "PASS", "issues": [{"path": "$.title", "problem": "fine"}]})
    assert guard.review(answer="x", visual=deck("AHV 756.1234.5678.97")).verdict == "PII_HANDOVER"
    assert client.calls == []
    review = guard.review(answer="Erst die Franchise.", visual=deck("Erst die Franchise."))
    assert review.verdict == "PASS" and review.issues == []


def test_the_guard_fails_closed():
    guard, _ = judge_says("not json", "still not json")
    review = guard.review(answer="a", visual=deck("b"))
    assert review.verdict == "HANDOVER" and review.rule == "apertus_failed" and not review.llm_checked
    guard, _ = judge_says(RuntimeError("timeout"))
    assert guard.review(answer="a", visual=deck("b")).verdict == "HANDOVER"
    unconfigured = VisualGuard(FakeClient(configured=False), model="m")  # type: ignore[arg-type]
    assert unconfigured.review(answer="a", visual=deck("b")).rule == "apertus_not_configured"


def test_the_bundled_prompt_and_cases():
    from extra_generation import guard_eval

    prompt = GuardPrompt.load()
    assert "UNSUPPORTED" in prompt.system and prompt.examples and len(prompt.sha) == 10
    cases = guard_eval.load_cases()
    assert guard_eval.check_cases(cases) == [] and len(cases) >= 30
    assert {c.split for c in cases} == {"dev", "holdout"} and {c.expect for c in cases} >= {"PASS", "UNSUPPORTED"}


def test_guard_eval_scores_and_reports():
    from extra_generation import guard_eval

    cases = guard_eval.load_cases()
    rows = guard_eval.run(cases, None)  # rules only
    s = guard_eval.score(rows)
    assert s["over_block"] == 0 and s["under_block"] > 0 and s["judge_calls"] == 0 and s["cases"] == len(cases)
    text = guard_eval.report(rows, s, {"judge": "rules only", "prompt_sha": None, "split": "all", "wall_s": 0.1})
    assert "under-block" in text and "mistakes:" in text
