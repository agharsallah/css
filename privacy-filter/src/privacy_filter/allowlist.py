"""What must survive the filter, because the next modules need it.

Applied to what Apertus reports (the regex rules are narrow enough not to need it). An amount, a domain term,
a month or a canton is not personal data, and masking it would break the calculator and the retrieval.
"""

import re

from css_config import glossary

# Domain terms, amount labels, organisations and places (cantons, cities, every dialect region and alias from
# config/locales.yaml) are defined once for the repo in config/glossary.yaml; see config/README.md.
PROTECTED_WORDS = glossary.protected_words()

_MONTHS_DAYS = re.compile(
    r"^(?:januar|jänner|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    r"janvier|février|mars|avril|juin|juillet|août|septembre|octobre|novembre|décembre|"
    r"gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|dicembre|"
    r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|lundi|mardi|mercredi|jeudi|vendredi|samedi|"
    r"dimanche)$"
)
# Amounts, percentages and short numbers: "CHF 1'000", "300 Franken", "10 %", "2026". Long digit runs are not here.
_AMOUNT = re.compile(
    r"^(?:chf|fr\.?)?\s*\d{1,6}(?:['’.,\s]\d{3})*(?:[.,]\d{1,2})?\s*"
    r"(?:chf|franken|fr\.?|francs?|franchi|%|prozent|pour\s?cent|percento)?$"
)


def is_protected(value: str) -> bool:
    v = value.strip().strip(".,;:!?\"'«»").lower()
    if len(v) < 2:
        return True
    return v in PROTECTED_WORDS or bool(_MONTHS_DAYS.match(v)) or bool(_AMOUNT.match(v))
