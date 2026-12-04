import pytest

from privacy_filter.regex_rules import ahv_checksum_ok, find_spans, iban_checksum_ok


def found(text: str) -> list[tuple[str, str]]:
    return [(text[s.start : s.end], s.type) for s in find_spans(text)]


def test_ahv_checksum():
    assert ahv_checksum_ok("7569217076985")
    assert not ahv_checksum_ok("7569217076986")


def test_iban_checksum():
    assert iban_checksum_ok("CH93 0076 2011 6238 5295 7")
    assert not iban_checksum_ok("CH94 0076 2011 6238 5295 7")


@pytest.mark.parametrize(
    ("text", "value", "type_"),
    [
        ("Meine AHV-Nummer ist 756.9217.0769.85, danke.", "756.9217.0769.85", "AHV"),
        ("AHV 756 9217 0769 85", "756 9217 0769 85", "AHV"),
        ("IBAN CH93 0076 2011 6238 5295 7 bitte", "CH93 0076 2011 6238 5295 7", "IBAN"),
        ("Rufen Sie mich an: 079 123 45 67.", "079 123 45 67", "PHONE"),
        ("ou au +41 61 234 56 78 svp", "+41 61 234 56 78", "PHONE"),
        ("Mail an lea.brunner@example.ch", "lea.brunner@example.ch", "EMAIL"),
        ("Kartennummer 80756 01234 56789 01234", "80756 01234 56789 01234", "INSURANCE_NUMBER"),
        ("Meine Versichertennummer ist 123.456.78, bitte.", "123.456.78", "INSURANCE_NUMBER"),
        ("mon numéro d'assuré est 4455-889", "4455-889", "INSURANCE_NUMBER"),
        ("Ich bin am 03.04.1999 geboren.", "03.04.1999", "BIRTHDATE"),
        ("Geburtsdatum: 3. März 1999", "3. März 1999", "BIRTHDATE"),
        ("Ich wohne an der Bahnhofstrasse 12 in Basel.", "Bahnhofstrasse 12", "ADDRESS"),
        ("j'habite 12 rue du Lac à Genève", "12 rue du Lac", "ADDRESS"),
        ("an der Dorfstrasse 3, 6370 Stans, und", "Dorfstrasse 3, 6370 Stans", "ADDRESS"),
        ("au chemin des Vignes 4, 1800 Vevey.", "chemin des Vignes 4, 1800 Vevey", "ADDRESS"),
        ("Die Nummer ist 1234 5678 90.", "1234 5678 90", "ID_NUMBER"),
    ],
)
def test_detects(text, value, type_):
    assert (value, type_) in found(text)


def test_spoken_digits_from_speech_to_text():
    text = "Meine Nummer ist sieben fünf sechs Punkt eins zwei drei vier, und die Rechnung ist 1000 Franken."
    spans = found(text)
    assert spans == [("sieben fünf sechs Punkt eins zwei drei vier", "ID_NUMBER")]


@pytest.mark.parametrize(
    "text",
    [
        # challenge test cases 2 and 9: everything here is needed by the calculator
        "Nehmen wir an, meine Franchise beträgt 300 Franken und ich bekomme eine anerkannte Arztrechnung über "
        "1’000 Franken. Wie viel müsste ich in diesem Beispiel selber bezahlen?",
        "Wenn ich eine Rechnung über 1’000 Franken habe und meine Franchise 300 Franken beträgt, was zahle zuerst ich?",
        "Ich war im Dezember beim Arzt und die Rechnung habe ich erst im Januar 2026 erhalten.",
        "Die Rechnung vom 12.01.2026 ist über 380 Franken, die Behandlung war am 28.12.2025.",
        "Le plafond est de 700 francs par an, la quote-part de 10 pour cent.",
        "Une facture de 200 francs, un deux trois fois chez le médecin.",
        "Meine Franchise ist 2500, ich zahle CHF 12'345'678 nicht.",
    ],
)
def test_keeps_amounts_and_dates(text):
    assert found(text) == []
