"""Image-in, masking: remove personal data before the bill's text goes to Apertus (to read it, or to
privacy-filter's own Apertus check).

A bill prints its personal data in fixed places, so a deterministic layer runs first. The LLM layer of
privacy-filter can miss a name without a label (tested: "Petra" and "1000 Lausanne" got through). In order:
- the value after a known label ("Versicherte Person:", "Client number of beneficiary:", ...);
- the recipient block after the salutation ("Ms" / "Frau" / "Madame" + name, street, postcode and town);
- the payout account holder ("in the name of ...") and the account number (also misprinted: "CHF12 ...");
- the doctor ("Dr. med. ..."): who treated you is health data;
- streets and "postcode Town";
- every masked name and number again wherever else it is printed, name by name and word by word.
Then privacy-filter. Amounts get a "CHF" in front first (amounts.protect), so the table rows are not
masked as ID numbers.
"""

from __future__ import annotations

import re

from privacy_filter.anonymize import filter_request
from privacy_filter.models import FilterResult

from .amounts import protect

_W = r"[A-ZÄÖÜÉÈ][\wäöüéèàç'-]*"  # a capitalised word
# label -> placeholder type. Value = rest of the line after the colon.
_LABELS = [
    (r"versicherte\s+person|patient(?:in)?|personne\s+assur[ée]e|persona\s+assicurata|insured\s+person|name|nom",
     "NAME"),
    (r"versicherten-?\s*nr\.?|versicherten-?\s*nummer|kunden-?\s*nr\.?|kundennummer|policen-?\s*nr\.?|"
     r"client\s+number(?:\s+of\s+beneficiary)?|customer\s+number|policy\s+number|insurance\s+number|"
     r"n[°o]\s*d[’']assur[ée]|num[ée]ro\s+(?:de\s+)?client|num[ée]ro\s+d[’']assur[ée]|numero\s+(?:di\s+)?cliente|"
     r"n[°o]\s*assicurat[oa]|ahv-?\s*nr\.?|avs", "ID_NUMBER"),
    (r"leistungsabrechnung\s+nr\.?|abrechnung\s+nr\.?|rechnungs?-?\s*nr\.?|statement\s+number|invoice\s+number|"
     r"d[ée]compte\s+n[°o]|num[ée]ro\s+(?:du\s+)?d[ée]compte", "ID_NUMBER"),
    (r"geburtsdatum|date\s+of\s+birth|date\s+de\s+naissance|data\s+di\s+nascita", "BIRTHDATE"),
]
_LABEL_RE = [(re.compile(rf"(?im)\b(?:{p})\s*:\s*(?P<v>[^\n]+?)\s*$"), t) for p, t in _LABELS]
_SALUTATION_LINE = re.compile(r"(?im)^\s*(?:ms|mr|mrs|frau|herr|familie|madame|monsieur|famille|signora|signor|"
                              r"sig\.ra|sig\.)\.?\s*$")
_SALUTATION_INLINE = re.compile(rf"\b(?:Frau|Herr|Madame|Monsieur|Signora|Signor|Mrs?|Ms)\.?[ \t]+"
                                rf"(?P<v>{_W}(?:[ \t]+{_W}){{0,2}})")
_HOLDER = re.compile(r"(?im)\b(?:in\s+the\s+name\s+of|zugunsten\s+von|lautend\s+auf|au\s+nom\s+de|a\s+nome\s+di)"
                     r"\s+(?P<v>[^\n,.]+)")
_ACCOUNT = re.compile(r"\b(?:CH|LI)F?\s?\d{2}(?:\s?[0-9A-Z]){12,30}\b", re.IGNORECASE)
_DOCTOR = re.compile(rf"\b(?:Dr|Dres|Prof|Dott|Docteur)\.?(?:\s*(?:med|méd|dent|pract)\.?)*\s+{_W}(?:\s+{_W}){{0,2}}")
_STREET = re.compile(rf"\b{_W}(?:strasse|straße|str\.|weg|gasse|platz|allee|rain|ring|matte)\s+\d+[a-z]?\b"
                     r"|\b(?:rue|avenue|av\.|chemin|ch\.|route|place|via|viale|piazza|corso)\s+[^\n,\d]{2,40}?\s\d+[a-z]?\b",
                     re.IGNORECASE)
# "1000 Lausanne": a postcode and a town (not an amount: "1200 Franken", "CHF 1000 Selbstbehalt")
_TOWN = re.compile(r"(?<![\d'’.,-])(?<!CHF\s)(?<!Box\s)\b[1-9]\d{3}[ \t]+"
                   r"(?!Franken|Francs?|Franchi|Franchise|Selbstbehalt|Fr\b|Phone|Telefon|Monday|Montag)"
                   r"[A-ZÄÖÜ][a-zäöüéè]+(?:[ \t-][A-ZÄÖÜ][a-zäöüéè]+)?\b")


def _mask_everywhere(text: str, values: list[str], placeholder: str) -> str:
    for value in sorted({v.strip() for v in values if len(v.strip()) >= 3}, key=len, reverse=True):
        text = re.sub(re.escape(value), placeholder, text)
    return text


def mask_labels(text: str) -> tuple[str, list[str]]:
    """The deterministic layer. Returns the masked text and the types it found."""
    found: list[str] = []
    names: list[str] = []
    ids: list[str] = []

    for regex, type_ in _LABEL_RE:
        def repl(m: re.Match[str], type_: str = type_) -> str:
            value = m.group("v")
            if value.startswith("[") and value.endswith("]"):
                return m.group(0)
            (names if type_ == "NAME" else ids).append(value)
            found.append(type_)
            return m.group(0)[: m.start("v") - m.start()] + f"[{type_}_BILL]"
        text = regex.sub(repl, text)

    lines = text.split("\n")
    for i, line in enumerate(lines):  # recipient block: salutation line, then name, street, postcode + town
        if _SALUTATION_LINE.match(line) and i + 1 < len(lines):
            names.append(re.sub(r"\s{2,}.*", "", lines[i + 1]).strip())
            found.append("NAME")
    names += [m.group("v") for m in _SALUTATION_INLINE.finditer(text)]
    names += [m.group("v").strip() for m in _HOLDER.finditer(text)]

    if _ACCOUNT.search(text):
        text = _ACCOUNT.sub("[IBAN_BILL]", text)
        found.append("IBAN")
    if _DOCTOR.search(text):
        text = _DOCTOR.sub("[NAME_BILL]", text)
        found.append("NAME")
    for regex in (_STREET, _TOWN):
        if regex.search(text):
            text = regex.sub("[ADDRESS_BILL]", text)
            found.append("ADDRESS")

    # every masked value again wherever it is printed: whole, then word by word (first name, surname)
    text = _mask_everywhere(text, ids, "[ID_NUMBER_BILL]")
    names = [n for n in names if n and not n.startswith("[")]
    text = _mask_everywhere(text, names, "[NAME_BILL]")
    words = [w for n in names for w in re.split(r"[\s-]+", n) if re.fullmatch(_W, w) and len(w) >= 3]
    for word in sorted(set(words), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(word)}\b", "[NAME_BILL]", text)
    if names:
        found.append("NAME")
    text = re.sub(r"\[NAME_BILL\](?:[ \t-]*\[NAME_BILL\])+", "[NAME_BILL]", text)  # "Petra Muster-Meier" -> one
    return text, sorted(set(found))


def clean(text: str, language: str = "de", trace_id: str | None = None) -> tuple[FilterResult, list[str]]:
    masked, found = mask_labels(protect(text))
    result = filter_request({"text": masked, "language": language, "trace_id": trace_id})
    return result, found
