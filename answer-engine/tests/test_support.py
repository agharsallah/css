"""Per-sentence support: sourced / calculated / general (✓ / ⚠ on screen)."""

from conftest import FakeGateway, composed, understood

from answer_engine.evidence import Evidence
from answer_engine.knowledge import Passage
from answer_engine.models import AnswerRequest
from answer_engine.support import annotate

PASSAGE = Passage(id="bag-1", content_id="c1", title="Kostenbeteiligung", url="https://www.bag.admin.ch/x",
                  text="Die Franchise ist der feste Betrag, den Versicherte pro Kalenderjahr selbst bezahlen. "
                       "Danach zahlen Erwachsene einen Selbstbehalt von 10 Prozent der Kosten. "
                       "Der Selbstbehalt beträgt höchstens 700 Franken pro Jahr.")


def evidence() -> Evidence:
    e = Evidence()
    e.add([PASSAGE])
    return e


def test_marked_overlapping_calculated_and_general_sentences():
    text = ("Die Franchise ist ein fester Betrag pro Kalenderjahr. [1] Danach zahlen Erwachsene einen Selbstbehalt "
            "von 10 Prozent der Kosten. Bei Ihrer Rechnung zahlen Sie CHF 340. Das ist oft eine Überraschung.")
    out = annotate(text, evidence(), [{"customer": 340, "insurer": 360}], cited=[1])
    assert [s.status for s in out] == ["sourced", "sourced", "calculated", "general"]
    assert out[0].sources == [1] and "Franchise" in out[0].passage
    assert out[1].sources == [1] and out[1].overlap >= 0.5 and "10 Prozent" in out[1].passage
    assert out[2].text == "Bei Ihrer Rechnung zahlen Sie CHF 340."


def test_a_marker_after_the_full_stop_belongs_to_the_sentence_before():
    out = annotate("Der Selbstbehalt beträgt höchstens 700 Franken. [1] Das gilt für Erwachsene.", evidence())
    assert [s.status for s in out] == ["sourced", "general"]
    assert out[0].text == "Der Selbstbehalt beträgt höchstens 700 Franken." and out[1].sources == []


def test_the_answer_carries_its_sentences(make_engine):
    gw = FakeGateway(understand=understood(),
                     compose=composed("Die Franchise ist CHF 300 [1]. Fragen Sie bei Unklarheiten nach.", "300."))
    result = make_engine(gw).answer(AnswerRequest(text="Wie hoch ist die Franchise?"))
    assert [s.status for s in result.sentences] == ["sourced", "general"]
