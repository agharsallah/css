"""Layer 1: deterministic detection of structured personal data.

Runs before Apertus, so the most dangerous identifiers (AHV, IBAN, insurance numbers) never reach the LLM gateway.
Every rule returns spans on the original text; overlaps are resolved by rule priority (the order of RULES).
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

DIGIT_WORDS = [
    *("null", "eins", "zwei", "zwo", "drei", "vier", "fünf", "fuenf", "sechs", "sieben", "acht", "neun"),  # de
    *("zéro", "zero", "un", "une", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf"),  # fr
    *("uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove"),  # it
]
_DIGIT_TOKEN = r"(?:\d+|" + "|".join(sorted(set(DIGIT_WORDS), key=len, reverse=True)) + r")"
_SPOKEN_SEP = r"(?:[\s,;-]+(?:(?:punkt|point|punto|komma|virgule|strich|tiret)[\s,;-]+)?)"

_MONTHS = (
    "januar|jänner|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    "janvier|février|fevrier|mars|avril|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
    "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|dicembre"
)
_DATE = (
    r"(?:\d{1,2}\.\s?\d{1,2}\.\s?(?:19|20)?\d{2}"  # 14.07.2001
    rf"|\d{{1,2}}\.?\s(?:{_MONTHS})\s(?:19|20)\d{{2}}"  # 3. März 1999
    r"|\d{1,2}/\d{1,2}/(?:19|20)?\d{2})"  # 14/07/2001
)
_BIRTH_WORDS = r"(?:geboren|geb\.|geburtsdatum|jahrgang|né|née|nés|date de naissance|nato|nata|data di nascita)"

_ID_KEYWORDS = (
    r"(?:versichertennummer|versicherungsnummer|versicherten-nummer|kundennummer|policennummer|policenummer|"
    r"polizzennummer|mitgliedernummer|vertragsnummer|karten-?nummer|"
    r"num[ée]ro d['’]assur[ée]e?|num[ée]ro de police|num[ée]ro de client|num[ée]ro de carte|"
    r"numero d['’]assicurato|numero di polizza|numero cliente|numero della tessera)"
)

_CURRENCY_AFTER = re.compile(r"^\s*(?:chf|franken|fr\.|francs?|franchi|%|prozent)", re.IGNORECASE)
_CURRENCY_BEFORE = re.compile(r"(?:chf|fr\.)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    type: str


# ---------- checksums ----------


def ahv_checksum_ok(digits: str) -> bool:
    """EAN-13 check digit, as used by the AHV number (756.xxxx.xxxx.xC)."""
    if len(digits) != 13 or not digits.isdigit():
        return False
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digits[:12]))
    return (10 - total % 10) % 10 == int(digits[12])


def iban_checksum_ok(iban: str) -> bool:
    s = re.sub(r"\s", "", iban).upper()
    if len(s) < 15:
        return False
    rearranged = s[4:] + s[:4]
    numeric = "".join(str(int(c, 36)) for c in rearranged)
    return int(numeric) % 97 == 1


# ---------- rules ----------


def _matches(pattern: re.Pattern[str], text: str, type_: str, group: str | int = 0) -> Iterator[Span]:
    for m in pattern.finditer(text):
        yield Span(m.start(group), m.end(group), type_)


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IBAN = re.compile(r"\b(?:CH|LI)\d{2}(?:\s?[0-9A-Z]){17}\b", re.IGNORECASE)
_CARD = re.compile(r"\b80756(?:[\s.]?\d){15}\b")  # Swiss insurance card number (20 digits)
_AHV = re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")
_KEYWORD_ID = re.compile(
    _ID_KEYWORDS + r"\s*(?:ist|lautet|est|è|:)?\s*(?P<v>[A-Z]{0,3}\d[\d.\-/ ]{2,}\d)", re.IGNORECASE
)
_PHONE = re.compile(r"(?<![\w+])(?:\+41|0041|0)\s?(?:\(0\)\s?)?\d{2}[\s.]?\d{3}[\s.]?\d{2}[\s.]?\d{2}\b")
_BIRTH_BEFORE = re.compile(_BIRTH_WORDS + r"(?:\s+(?:am|le|il|on))?\s*:?\s*(?P<v>" + _DATE + ")", re.IGNORECASE)
_BIRTH_AFTER = re.compile(r"(?P<v>" + _DATE + r")\s+(?:\w+\s+)?" + _BIRTH_WORDS, re.IGNORECASE)
_PLAIN_DATE = re.compile(r"\d{1,2}\.\d{1,2}\.(?:19|20)\d{2}")
# Postal code and town right after a street: "Dorfstrasse 3, 6370 Stans". A postal code alone is left to Apertus.
_POSTCODE_TOWN = r"(?:,?\s(?:in\s|à\s|a\s)?[1-9]\d{3}\s[A-ZÄÖÜÉÈ][\wäöüéèà-]+(?:\s[A-Z]{2}\b)?)?"
_STREET_DE = re.compile(
    r"\b[A-ZÄÖÜ][\wäöüéèà-]*(?:strasse|straße|gasse|weg|platz|allee|ring|rain|matte)\s+\d+[a-z]?\b" + _POSTCODE_TOWN
)
_STREET_FR_IT = re.compile(
    r"(?:\b\d+[a-z]?,?\s)?\b(?:rue|chemin|ch\.|avenue|av\.|route|rte|place|via|viale|piazza)\s+"
    r"(?:de\s+la\s+|de\s+l['’]|du\s+|des\s+|de\s+|del\s+|della\s+)?[A-ZÉÈ][\w'’-]+(?:\s[A-ZÉÈ][\w-]+)?(?:,?\s\d+[a-z]?\b)?"
    + _POSTCODE_TOWN
)
_SPOKEN = re.compile(rf"\b{_DIGIT_TOKEN}(?:{_SPOKEN_SEP}{_DIGIT_TOKEN}){{5,}}\b", re.IGNORECASE)
_LONG_DIGITS = re.compile(r"(?<![\d'’])\d(?:[.\-/ ]?\d){7,}(?![\d'’])")


def _ahv(text: str) -> Iterator[Span]:
    # The 756 prefix is specific enough: masked even if the check digit is wrong (a misheard digit is still an AHV).
    yield from _matches(_AHV, text, "AHV")


def _iban(text: str) -> Iterator[Span]:
    for m in _IBAN.finditer(text):
        yield Span(m.start(), m.end(), "IBAN" if iban_checksum_ok(m.group()) else "ID_NUMBER")


def _spoken(text: str) -> Iterator[Span]:
    """A number read aloud digit by digit ("sieben fünf sechs punkt eins zwei ..."), as speech-to-text writes it."""
    for m in _SPOKEN.finditer(text):
        tokens = re.findall(_DIGIT_TOKEN, m.group(), re.IGNORECASE)
        # At least 6 tokens, and mostly digit words: "1000 und 300" never gets here, "un deux trois..." does.
        if sum(t.lower() in DIGIT_WORDS for t in tokens) >= 4:
            yield Span(m.start(), m.end(), "ID_NUMBER")


def _long_digits(text: str) -> Iterator[Span]:
    """8+ digits in a row (spaces, dots, dashes allowed): an identifier, not an amount."""
    for m in _LONG_DIGITS.finditer(text):
        if _CURRENCY_AFTER.match(text[m.end():]) or _CURRENCY_BEFORE.search(text[: m.start()]):
            continue
        if _PLAIN_DATE.fullmatch(m.group()):  # a bill or treatment date ("12.01.2026"): needed for the calendar year
            continue
        yield Span(m.start(), m.end(), "ID_NUMBER")


RULES: list[Callable[[str], Iterator[Span]]] = [
    lambda t: _matches(_EMAIL, t, "EMAIL"),
    _iban,
    lambda t: _matches(_CARD, t, "INSURANCE_NUMBER"),
    _ahv,
    lambda t: _matches(_KEYWORD_ID, t, "INSURANCE_NUMBER", "v"),
    lambda t: _matches(_PHONE, t, "PHONE"),
    lambda t: _matches(_BIRTH_BEFORE, t, "BIRTHDATE", "v"),
    lambda t: _matches(_BIRTH_AFTER, t, "BIRTHDATE", "v"),
    lambda t: _matches(_STREET_DE, t, "ADDRESS"),
    lambda t: _matches(_STREET_FR_IT, t, "ADDRESS"),
    _spoken,
    _long_digits,
]


def find_spans(text: str) -> list[Span]:
    """All personal data the rules find, without overlaps, sorted by position."""
    chosen: list[Span] = []
    for rule in RULES:  # earlier rules win an overlap
        for span in rule(text):
            if span.end > span.start and not any(span.start < c.end and c.start < span.end for c in chosen):
                chosen.append(span)
    return sorted(chosen, key=lambda s: s.start)
