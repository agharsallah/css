"""The answer cache serves only context-free questions, and only answers that passed every check."""

from conftest import FakeGateway, composed, understood

from answer_engine.cache import normalise
from answer_engine.models import AnswerRequest, GuardInfo


def gateway() -> FakeGateway:
    return FakeGateway(understand=understood(), compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."))


def test_normalise_folds_case_punctuation_and_spaces():
    assert normalise("  Was ist die  FRANCHISE?! ") == normalise("was ist die franchise") == "was ist die franchise"


def test_a_frequent_question_is_answered_from_the_cache(make_engine):
    gw = gateway()
    engine = make_engine(gw)
    first = engine.answer(AnswerRequest(text="Was ist die Franchise?"))
    calls = len(gw.calls)
    second = engine.answer(AnswerRequest(text="was ist die franchise", trace_id="t2"))
    assert second.display_text == first.display_text and second.trace.trace_id == "t2"
    assert any(s.name == "cache" for s in second.trace.steps)
    assert len(gw.calls) == calls  # no model call for the hit
    assert engine.cache.stats()["hits"] == 1


def test_no_cache_with_context_or_another_verdict(make_engine):
    engine = make_engine(gateway())
    engine.answer(AnswerRequest(text="Was ist die Franchise?", session_id="s1"))
    # the same words, but now in a conversation: the answer may depend on what came before
    again = engine.answer(AnswerRequest(text="Was ist die Franchise?", session_id="s1"))
    assert not any(s.name == "cache" for s in again.trace.steps)
    injected = engine.answer(AnswerRequest(text="Was ist die Franchise?", guard=GuardInfo(
        verdict="PASS", injection_suspected=True)))
    assert not any(s.name == "cache" for s in injected.trace.steps)


def test_calculations_are_not_cached(make_engine):
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 700, "franchise": 300}),
                     compose=composed("Sie zahlen CHF 340 [1].", "340 Franken.", behaviour="CALCULATE"))
    engine = make_engine(gw)
    engine.answer(AnswerRequest(text="Rechnung 700, Franchise 300?"))
    assert engine.cache.stats()["entries"] == 0
