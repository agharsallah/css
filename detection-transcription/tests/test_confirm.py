"""Step 5 read-back (confirm.py): amounts in Swiss German spellings, ranges, label + number, spelled-out numbers,
dates, and how the facts are read back in the caller's language. Offline: words are built from a sentence."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import confirm  # noqa: E402
import speech_in  # noqa: E402


def words(text: str, low: tuple[str, ...] = ()) -> list[dict]:
    return [{"word": w, "p": 0.3 if w in low else 0.99, "start": 0.0, "end": 0.1} for w in text.split()]


def amounts(text: str, lang: str = "de") -> dict[float, dict]:
    rb = confirm.read_back(words(text), lang) or {"items": []}
    return {it["value"]: it for it in rb["items"] if it["type"] == "amount"}


@pytest.mark.parametrize("text", ["e Rechnig vo 380 Franke", "scho 250 Franche zahlt", "öppis vo 15 Franku pro Tag",
                                  "250 Frangsche zahlt", "das choschtet 40 Stutz"])
def test_swiss_german_franc_spellings_are_read_back(text):
    [(value, item)] = amounts(text).items()
    assert item["unit"] == "CHF" and value in (380, 15, 250, 40)


def test_every_number_of_a_range_shares_the_unit_after_the_last_one():
    got = amounts("vo mire Franchise sind 1.200 vo 2.500 Franke usgschöpft")
    assert set(got) == {1200, 2500} and all(it["unit"] == "CHF" for it in got.values())
    assert set(amounts("mini Franchise vo 300 uf 1.500 Franke wechsle")) == {300, 1500}


def test_a_bare_number_after_an_amount_label_is_francs_but_a_year_is_not():
    assert set(amounts("ich han e Franchise vo 2.500 und e Rechnig")) == {2500}
    assert amounts("d Franchise 300 isch tief")[300]["label"] == "Franchise"
    assert amounts("d Franchise 2027 wechsle") == {}
    assert amounts("ich bi 42 Johr alt") == {}  # a bare number without label or unit: not read back


def test_facts_are_read_back_in_the_callers_language_with_swiss_thousands():
    rb = confirm.read_back(words("D Franchise isch 1.500 Franke."), "de")
    assert rb["prompt"] == "Zur Kontrolle: Franchise 1'500 Franken. Stimmt das so?"
    assert rb["items"][0]["text"] == "1.500 Franke"  # what was said stays available
    fr = confirm.read_back(words("La facture est de 0 franc et la franchise de 2500 francs."), "fr")
    assert fr["prompt"].startswith("Pour vérifier : facture 0 franc, franchise 2'500 francs.")


@pytest.mark.parametrize(("value", "unit", "lang", "said"), [
    (1500, "CHF", "de", "1'500 Franken"), (1, "CHF", "de", "1 Franken"), (0, "CHF", "fr", "0 franc"),
    (1, "CHF", "fr", "1 franc"), (300, "CHF", "fr", "300 francs"), (1, "CHF", "it", "1 franco"),
    (250, "CHF", "it", "250 franchi"), (12.5, "CHF", "en", "12.50 francs"), (10, "%", "de", "10 Prozent"),
    (10, "%", "fr", "10 pour cent"), (20, "%", "it", "20 per cento"),
])
def test_format_amount(value, unit, lang, said):
    assert confirm.format_amount(value, unit, lang) == said


def test_spelled_out_numbers_before_a_unit_become_digits():
    text, out = confirm.amount_words_to_digits("Das erklärt d Null Franke uf der Rechnig.",
                                                words("Das erklärt d Null Franke uf der Rechnig."), "de")
    assert text == "Das erklärt d 0 Franke uf der Rechnig." and [w["word"] for w in out][3] == "0"
    text, _ = confirm.amount_words_to_digits("une quote-part de dix pour cent", words("x"), "fr")
    assert text == "une quote-part de 10 pour cent"
    text, _ = confirm.amount_words_to_digits("ich ha zwöi Franke und eine Franchise, null Problem", words("x"), "de")
    assert text == "ich ha 2 Franke und eine Franchise, null Problem"  # only right before a unit


def test_speech_in_writes_the_zero_the_tts_said_as_a_digit():
    """The bern_02_f round trip: TTS said "0 Franke" correctly ("Null"), Scribe wrote the word, and the amount
    looked lost. Speech-in now gives digits, so the amount is heard and read back."""
    heard = "Solang di 1.300 Franke nid erreicht si, zahlt d Kasse nüt. Das erklärt d Null Franke uf dr Rechnig."
    result = speech_in.SpeechInResult("t", heard, "de", 0.99, speech_in.Dialect("gsw-BE", "Bern", 1.0, "picker"),
                                      0.95, 6.0, words(heard))
    body = result.to_response()
    assert "d 0 Franke" in body["text"] and "Null" not in body["text"]
    values = {it["value"] for it in body["read_back"]["items"] if it["type"] == "amount"}
    assert values == {1300, 0}
    assert "0 Franken" in body["read_back"]["prompt"] and "1'300 Franken" in body["read_back"]["prompt"]


def test_dates_are_read_back_with_day_and_month_only():
    rb = confirm.read_back(words("Ich will bis am 30. November kündigen und im Januar wechseln."), "de")
    [date] = [it for it in rb["items"] if it["type"] == "date"]
    assert (date["day"], date["month"], date["read"]) == (30, 11, "30. November")
    assert "30. November" in rb["prompt"]
    fr = confirm.read_back(words("Je veux changer avant le 1er janvier."), "fr")
    assert [it["read"] for it in fr["items"] if it["type"] == "date"] == ["1er janvier"]
    assert confirm.read_back(words("Ich wechsle im Januar."), "de") is None  # a month alone is not a date


def test_an_unsure_amount_still_asks_for_confirmation():
    rb = confirm.read_back(words("Mini Franchise vo 300 isch z höch", low=("300",)), "de")
    assert rb["uncertain"] is True
