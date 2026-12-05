from pathlib import Path

import pytest

from answer_engine.settings import ROOT
from answer_engine.steps import sanitize_slots
from answer_engine.textutil import (
    citation_markers,
    clean_display,
    load_speech_rules,
    number_values,
    numbers,
    spoken_number_values,
    to_speech,
    trim_speech,
)

RULES = load_speech_rules(Path(ROOT / "config" / "speech.yaml"))


@pytest.mark.parametrize(("text", "values"), [
    ("Sie zahlen CHF 370 [1].", {370}),
    ("CHF 1'000 und CHF 1’500 und 2,500", {1000, 1500, 2500}),
    ("10 % Selbstbehalt, 0,5 und 1.5", {10, 0.5, 1.5}),
    ("300 500", {300, 500}),
    ("Siehe [1, 2] und [3]", set()),
])
def test_number_values(text, values):
    assert number_values(text) == values


def test_number_kinds():
    kinds = {n.value: n.kind for n in numbers("CHF 370, 10 % und 13. Woche, 630 Franken")}
    assert kinds == {370: "amount", 10: "percent", 13: "number", 630: "amount"}


def test_citation_markers():
    assert citation_markers("a [1] b [2, 3]") == [1, 2, 3]


@pytest.mark.parametrize(("language", "text", "spoken"), [
    ("de", "Sie zahlen CHF 1'000 (inkl. 10 % Selbstbehalt) [1], z. B. auf **priminfo.admin.ch**.",
     "Sie zahlen 1000 Franken, inklusive 10 Prozent Selbstbehalt, zum Beispiel auf priminfo."),
    ("fr", "Vous payez CHF 370.– et 10% de quote-part, p. ex. sur https://www.priminfo.admin.ch/fr.",
     "Vous payez 370 francs et 10 pour cent de quote-part, par exemple sur priminfo."),
    ("it", "Paga CHF 300, ad es. la franchigia.", "Paga 300 franchi, ad esempio la franchigia."),
    ("en", "You pay 370 CHF, e.g. the deductible.", "You pay 370 francs, for example the deductible."),
])
def test_to_speech(language, text, spoken):
    assert to_speech(text, language, RULES) == spoken


def test_speech_keeps_number_values():
    text = "Sie zahlen CHF 1'370.50 und 10 %."
    assert number_values(to_speech(text, "de", RULES)) == number_values(text)


@pytest.mark.parametrize(("language", "text", "spoken"), [
    ("en", "You pay CHF 1,500, the insurer pays CHF 0.", "You pay 1500 francs, the insurer pays 0 francs."),
    ("en", "Your CHF 3,000.50 bill and 12,000 more.", "Your 3000.50 francs bill and 12000 more."),
    ("de", "Eine Rechnung von CHF 2.400 und 1,50 Franken.", "Eine Rechnung von 2400 Franken und 1,50 Franken."),
    ("fr", "Vous payez CHF 1\u202f000.", "Vous payez 1000 francs."),
])
def test_speech_reads_every_thousands_separator_like_the_number_check(language, text, spoken):
    """English writes CHF 1,500: spoken it must stay 1500 (not "1 francs,500"), or parity fails closed."""
    assert to_speech(text, language, RULES) == spoken
    assert number_values(spoken) == number_values(text)


def test_trim_speech_keeps_whole_sentences():
    assert trim_speech("Eins zwei. Drei vier. Fünf sechs. Sieben acht. Neun.", 60, 4) == \
        "Eins zwei. Drei vier. Fünf sechs. Sieben acht."
    assert trim_speech("Ein sehr langer erster Satz.", 2, 4) == "Ein sehr langer erster Satz."


def test_clean_display():
    assert clean_display("Sie zahlen **CHF 570**. Quelle: [1].") == "Sie zahlen CHF 570. [1]"
    assert clean_display("… 30 novembre. Fonte: [2]") == "… 30 novembre. [2]"
    assert clean_display("Das ist so. Quelle: BAG.") == "Das ist so."
    assert clean_display("Das ist so. Quelle: BAG [1].") == "Das ist so. [1]"


def test_one_bullet_list_becomes_prose_two_bullets_stay():
    from answer_engine.textutil import clean_display as c

    assert c("Intro:\n\n- Une seule puce [1]\n") == "Intro: Une seule puce [1]"
    assert "- a" in c("Intro:\n\n- a [1]\n- b [2]")


def test_restatement_of_the_result_is_dropped():
    from answer_engine.textutil import drop_restatements

    text = "Zuerst die Franchise von CHF 300. Ihr Anteil beträgt also CHF 370, die Kasse übernimmt CHF 630."
    assert drop_restatements(text, {370.0, 630.0}) == "Zuerst die Franchise von CHF 300."


def test_citation_remap_merges_duplicates():
    from answer_engine.textutil import remap_citations

    assert remap_citations("A [1]. B [6]. C [1, 6]", {6: 1}) == "A [1]. B [1]. C [1]"


def test_restatement_split_over_two_sentences_is_dropped():
    from answer_engine.textutil import drop_restatements

    text = "Von CHF 700 zahlen Sie 10 %, das sind CHF 70. Zusammen zahlen Sie CHF 370. Die Kasse übernimmt CHF 630."
    assert drop_restatements(text, {370.0, 630.0}) == "Von CHF 700 zahlen Sie 10 %, das sind CHF 70."


# ---------- amounts said in words (speech-to-text writes what was said, dialect included) ----------


@pytest.mark.parametrize(("text", "values"), [
    ("eine Rechnung über zweitausendvierhundert Franken", {2400}),
    ("tausendzweihundert Franken", {1200}),
    ("e Rächnig vo tuusigzwöihundert Franke", {1200}),
    ("mini Franchise isch drüühundertfüfzg", {350}),
    ("füfezwänzg Tag im Spital", {25}),
    ("einundzwanzig Tage", {21}),
    ("zwei tausend drei hundert Franken", {2300}),
    ("öppe 2 Tuusig Franke", {2000}),
    ("une facture de deux mille six cents francs", {2600}),
    ("mille deux cents francs", {1200}),
    ("quatre-vingt-dix francs", {90}),
    ("septante-cinq francs", {75}),
    ("vingt et un jours", {21}),
])
def test_spoken_number_values(text, values):
    assert spoken_number_values(text) == values


@pytest.mark.parametrize("text", [
    "Achtung, ein Arzt hat eine neue Rechnung geschickt",
    "Elfenbein und Einzelperson",
    "un médecin et une facture",
    "Ich bin neu hier",
])
def test_ordinary_words_are_not_numbers(text):
    assert spoken_number_values(text) == set()


def test_a_slot_said_in_words_is_kept():
    text = "Ich ha e Rächnig vo tuusigzwöihundert Franke übercho, mini Franchise isch drüühundert"
    assert sanitize_slots({"bill": 1200, "franchise": 300}, [text], {}) == {"bill": 1200, "franchise": 300}
    assert sanitize_slots({"bill": 1300}, [text], {}) == {}  # never said: still dropped
