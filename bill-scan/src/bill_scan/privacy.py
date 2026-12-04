"""Step 2: remove personal data before anything leaves this machine (privacy-filter, then Apertus).

Two layers on top of privacy-filter, both deterministic:
- the value after a known label ("Versicherte Person:", "Versicherten-Nr.:", "Patient:") is masked, and that
  name is masked everywhere else on the page too: a bill always prints them, the LLM layer can miss one;
- amounts get a "CHF" in front (amounts.protect), so the table rows are not masked as ID numbers.
"""

from __future__ import annotations

import re

from privacy_filter.anonymize import filter_request
from privacy_filter.models import FilterResult

from .amounts import protect

# label -> placeholder type. Value = rest of the line after the colon.
_LABELS = [
    (r"versicherte\s+person|patient(?:in)?|personne\s+assur[ée]e|persona\s+assicurata|name", "NAME"),
    (r"versicherten-?\s*nr\.?|versichertennummer|kundennummer|n[°o]\s*d[’']assur[ée]|"
     r"n[°o]\s*assicurat[oa]|ahv-?nr\.?|avs", "ID_NUMBER"),
    (r"leistungsabrechnung\s+nr\.?|abrechnung\s+nr\.?|rechnungs?-?\s*nr\.?|d[ée]compte\s+n[°o]", "ID_NUMBER"),
    (r"geburtsdatum|date\s+de\s+naissance|data\s+di\s+nascita", "BIRTHDATE"),
]
# label without colon -> value to the end of the line (the account holder of the payout)
_HOLDER = re.compile(r"(?im)\b(?:in\s+the\s+name\s+of|zugunsten\s+von|lautend\s+auf|au\s+nom\s+de|a\s+nome\s+di)"
                     r"\s+(?P<v>[^\n,.]+)")
# an account number, also as OCR or print gets it wrong ("CHF12 3456 ...", letters for digits)
_ACCOUNT = re.compile(r"\b(?:CH|LI)F?\s?\d{2}(?:\s?[0-9A-Z]){12,30}\b", re.IGNORECASE)
_LABEL_RE = [(re.compile(rf"(?im)\b(?:{p})\s*:\s*(?P<v>[^\n]+?)\s*$"), t) for p, t in _LABELS]


def mask_labels(text: str) -> tuple[str, list[str]]:
    """Mask the values of known labels, and each masked name wherever else it is printed."""
    found: list[str] = []
    names: list[str] = []
    for regex, type_ in _LABEL_RE:
        def repl(m: re.Match[str], type_: str = type_) -> str:
            value = m.group("v")
            if value.startswith("[") and value.endswith("]"):
                return m.group(0)
            if type_ == "NAME":
                names.append(value)
            found.append(type_)
            return m.group(0)[: m.start("v") - m.start()] + f"[{type_}_BILL]"
        text = regex.sub(repl, text)
    for m in list(_HOLDER.finditer(text)):
        names.append(m.group("v").strip())
        found.append("NAME")
    if _ACCOUNT.search(text):
        text = _ACCOUNT.sub("[IBAN_BILL]", text)
        found.append("IBAN")
    for name in sorted(set(names), key=len, reverse=True):
        text = re.sub(re.escape(name), "[NAME_BILL]", text)
    return text, sorted(set(found))


def clean(text: str, language: str = "de", trace_id: str | None = None) -> tuple[FilterResult, list[str]]:
    masked, found = mask_labels(protect(text))
    result = filter_request({"text": masked, "language": language, "trace_id": trace_id})
    return result, found
