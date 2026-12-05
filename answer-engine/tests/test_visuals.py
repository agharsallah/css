"""When an answer is offered a visual (visuals.py): the decision table, then the engine end to end (fake Apertus)."""

import pytest
from conftest import FakeGateway, completion, composed, tool_call, understood

from answer_engine.models import AnswerRequest, GuardInfo
from answer_engine.settings import ROOT, VisualSettings
from answer_engine.visuals import decide, load_visual_rules, memo_key, proposal_of, remember

RULES = load_visual_rules(ROOT / "config" / "visual.yaml")
CALC = {"bill": 1000, "franchise": 300, "franchise_part": 300, "co_payment": 70, "hospital_contribution": 0,
        "customer": 370, "insurer": 630, "co_payment_cap": 700, "assumptions": ["nothing_paid_yet_this_year"]}
LONG = ("Zuerst zahlen Sie die Franchise, danach 10 % Selbstbehalt bis höchstens CHF 700 im Jahr [1]. "
        "Die Krankenkasse übernimmt den Rest der Kosten. Die Franchise gilt pro Kalenderjahr und beginnt im Januar "
        "wieder bei null. Kinder haben keine Franchise, aber einen kleineren Selbstbehalt von höchstens CHF 350 [1].")


def run(behaviour="ANSWER", display=LONG, calculations=(), proposal=None, texts=("Frage",), history=None, turn=0,
        language="de", **settings):
    return decide(VisualSettings(**settings), RULES, behaviour=behaviour, language=language, display_text=display,
                  calculations=list(calculations), proposal=proposal, texts=list(texts),
                  history=history if history is not None else [], turn=turn)


# ---------- who proposes ----------


def test_a_calculation_that_splits_the_bill_gets_a_donut_from_the_calculator():
    d = run("CALCULATE", calculations=[CALC])
    assert d.plan.form == "donut" and d.plan.rule == "calculation" and d.reason == "calculation"
    assert d.plan.data == {"bill": 1000, "franchise": 300, "franchise_part": 300, "co_payment": 70, "customer": 370,
                           "insurer": 630}  # slim: no caps, no codes, no zero hospital contribution
    assert d.plan.hint == "Wer zahlt welchen Teil der Rechnung"


def test_a_bill_below_the_franchise_gets_no_donut():
    """One side pays everything: a one-slice donut explains nothing."""
    below = dict(CALC, customer=200, insurer=0, franchise_part=200, co_payment=0, bill=200)
    assert run("CALCULATE", calculations=[below]).plan is None


def test_a_what_if_over_franchises_gets_a_bar_per_franchise():
    other = dict(CALC, franchise=2500, franchise_part=1000, co_payment=0, customer=1000, insurer=0)
    d = run("CALCULATE", calculations=[CALC, other], language="fr")
    assert d.plan.form == "bar" and d.plan.hint == "Ce que vous payez selon la franchise"
    assert d.plan.data == {"bill": 1000, "by_franchise": [{"franchise": 300, "customer": 370, "insurer": 630},
                                                          {"franchise": 2500, "customer": 1000, "insurer": 0}]}


def test_the_model_may_propose_a_deck_for_a_long_explanation():
    d = run(proposal={"form": "slides", "hint": "Franchise, dann Selbstbehalt"})
    assert d.plan.form == "slides" and d.plan.rule == "model" and d.plan.hint == "Franchise, dann Selbstbehalt"
    assert d.proposed == "slides"


def test_no_proposal_no_calculation_no_ask_means_no_visual():
    d = run()
    assert d.plan is None and d.reason == "not_needed"


@pytest.mark.parametrize("text,language", [("Können Sie mir das als Grafik zeigen?", "de"),
                                           ("Zeig mir das bitte", "de"),
                                           ("Pouvez-vous me montrer un graphique ?", "fr"),
                                           ("Mostrami la differenza", "it"), ("Show me a chart", "en")])
def test_asking_to_see_it_offers_auto(text, language):
    d = run(texts=[text], language=language)
    assert d.asked and d.plan.form == "auto" and d.plan.rule == "asked"


@pytest.mark.parametrize("text", ["Was ist eine Übersicht der Franchisen?", "Wie zeigt sich das auf der Rechnung?",
                                  "Ich habe ein Bild vom Arzt"])
def test_words_near_a_cue_are_not_an_ask(text):
    assert not run(texts=[text]).asked


@pytest.mark.parametrize("raw", [None, "nothing", {"form": "pie"}, {"hint": "x"}, ["slides"], 3])
def test_a_malformed_proposal_is_no_proposal(raw):
    assert proposal_of(raw) == (None, None)


# ---------- vetoes ----------


@pytest.mark.parametrize("behaviour", ["CLARIFY", "HANDOVER"])
def test_clarify_and_handover_never_get_one_even_when_asked(behaviour):
    d = run(behaviour, calculations=[CALC], proposal="slides", texts=["Zeig mir eine Grafik"])
    assert d.plan is None and d.reason == "behaviour"


def test_disabled_offers_nothing():
    assert run("CALCULATE", calculations=[CALC], enabled=False).reason == "disabled"


def test_a_proposed_chart_needs_two_amounts_in_the_answer():
    d = run(display="Die ordentliche Franchise beträgt CHF 300 [1].", proposal={"form": "bar"})
    assert d.plan is None and d.reason == "too_few_amounts"
    assert run(display="Mit Franchise 300 zahlen Sie CHF 370, mit 2500 CHF 1000.", proposal="bar").plan.form == "bar"


def test_slides_for_a_short_answer_only_when_asked():
    short = "Die Franchise ist der Betrag, den Sie zuerst zahlen [1]."
    assert run(display=short, proposal="slides").reason == "too_short"
    assert run(display=short, proposal="slides", texts=["Zeig mir das als Folien"]).plan.form == "slides"


def test_model_proposals_can_be_switched_off():
    d = run(proposal="slides", model_proposals=False)
    assert d.plan is None and d.proposed is None


# ---------- session limits ----------


def test_the_same_visual_twice_in_a_row_is_not_offered_again():
    history: list = []
    first = run("CALCULATE", calculations=[CALC], history=history)
    remember(history, first.plan, 0)
    again = run("CALCULATE", calculations=[CALC], history=history, turn=1)  # "einfacher bitte" on the same bill
    assert again.plan is None and again.reason == "repeat"
    other = run("CALCULATE", calculations=[dict(CALC, bill=2000, insurer=1560, customer=440, co_payment=170)],
                history=history, turn=1)
    assert other.plan is not None  # new numbers: a new picture


def test_no_deck_right_after_a_deck():
    history: list = []
    remember(history, run(proposal="slides").plan, 0)
    assert run(proposal={"form": "slides", "hint": "anders"}, history=history, turn=2).reason == "cooldown"
    assert run(proposal={"form": "slides", "hint": "anders"}, history=history, turn=3).plan is not None


def test_at_most_max_per_session_unless_asked():
    history = [{"turn": i, "form": "donut", "key": f"donut:{i}"} for i in range(4)]
    assert run("CALCULATE", calculations=[CALC], history=history, turn=9).reason == "session_limit"
    asked = run("CALCULATE", calculations=[CALC], history=history, turn=9, texts=["Zeig mir das als Grafik"])
    assert asked.plan.form == "donut"


def test_remember_keeps_a_short_history():
    history: list = []
    plan = run("CALCULATE", calculations=[CALC]).plan
    for i in range(30):
        remember(history, plan, i)
    assert len(history) == 20 and history[-1] == {"turn": 29, "form": "donut", "key": memo_key(plan)}


# ---------- the engine ----------

CALC_DISPLAY = ("Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 [1]. Zuerst die Franchise von CHF 300, "
                "dann 10 % Selbstbehalt auf CHF 700, also CHF 70 [1].")
CALC_SPEECH = "Sie zahlen 370 Franken, die Krankenkasse übernimmt 630 Franken. Zuerst kommt die Franchise."


def ask(engine, text="Frage", session_id=None, **kw):
    return engine.answer(AnswerRequest(text=text, locale="de-CH", session_id=session_id, **kw))


def plan_step(result):
    return next(s for s in result.trace.steps if s.name == "visual_plan")


def test_engine_offers_a_donut_for_a_calculation_and_traces_the_decision(make_engine):
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 1000, "franchise": 300}, question="Was zahle ich?"),
                     compose=composed(CALC_DISPLAY, CALC_SPEECH, "CALCULATE"))
    result = ask(make_engine(gw), "Rechnung 1000, Franchise 300")
    assert result.visual.form == "donut" and result.visual.data["customer"] == 370
    assert result.visual.question == "Was zahle ich?"
    step = plan_step(result)
    assert step.detail == {"offered": True, "form": "donut", "rule": "calculation", "reason": "calculation",
                           "asked": False, "proposed": None, "data": True}
    assert len(gw.calls) == 2  # understand + compose: the decision costs no model call


def test_engine_repeats_no_visual_in_one_session_and_forgets_nothing_else(make_engine):
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 1000, "franchise": 300}),
                     compose=composed(CALC_DISPLAY, CALC_SPEECH, "CALCULATE"))
    engine = make_engine(gw)
    assert ask(engine, "Rechnung 1000, Franchise 300", session_id="s1").visual is not None
    second = ask(engine, "Nochmal einfacher bitte", session_id="s1")
    assert second.visual is None and plan_step(second).detail["reason"] == "repeat"
    assert engine.store.load("s1").visuals[0]["form"] == "donut"


def test_engine_takes_the_models_proposal(make_engine):
    gw = FakeGateway(understand=understood("ANSWER"),
                     compose=composed(LONG, "Zuerst die Franchise, dann der Selbstbehalt.",
                                      visual={"form": "slides", "hint": "Franchise und Selbstbehalt"}))
    result = ask(make_engine(gw), "Wie funktioniert die Kostenbeteiligung?")
    assert result.visual.form == "slides" and result.visual.rule == "model" and result.visual.data is None


def test_engine_tool_calculations_make_a_comparison(make_engine):
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 1000, "franchise": 300}),
                     compose=[completion(tool_calls=[tool_call("calculate_cost_share",
                                                               {"bill": 1000, "franchise": 2500})]),
                              completion(composed(CALC_DISPLAY + " Mit Franchise CHF 2'500 zahlen Sie CHF 1'000 [1].",
                                                  CALC_SPEECH, "CALCULATE"))])
    result = ask(make_engine(gw), "Was zahle ich mit 300 und mit 2500?")
    assert result.visual.form == "bar"
    assert [r["franchise"] for r in result.visual.data["by_franchise"]] == [300, 2500]


def test_engine_template_and_clarify_get_none(make_engine):
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 900}),
                     compose=composed("Wie hoch ist Ihre Franchise?", "Wie hoch ist Ihre Franchise?", "CLARIFY"))
    engine = make_engine(gw)
    assert ask(engine, "Zeig mir eine Grafik meiner Rechnung über 900").visual is None
    blocked = ask(engine, "Welches Medikament?", guard=GuardInfo(verdict="MEDICAL_REFER"))
    assert blocked.visual is None and all(s.name != "visual_plan" for s in blocked.trace.steps)


def test_compose_prompt_offers_the_visual_field_only_when_enabled(make_engine):
    gw = FakeGateway(understand=understood("ANSWER"), compose=composed("Die Franchise ist CHF 300 [1].", "Kurz."))
    ask(make_engine(gw))
    system = gw.bodies("compose")[0]["messages"][0]["content"]
    assert "# Visual" in system and '"visual": null' in system
    gw = FakeGateway(understand=understood("ANSWER"), compose=composed("Die Franchise ist CHF 300 [1].", "Kurz."))
    ask(make_engine(gw, visual__model_proposals=False))
    system = gw.bodies("compose")[0]["messages"][0]["content"]
    assert "# Visual" not in system and '"visual"' not in system
