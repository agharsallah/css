"""Amounts on a bill: find them, read them, and keep them intact through privacy-filter.

privacy-filter masks long digit runs as ID numbers. A table row such as "180.00 180.00 0.00 0.00" looks like
one to it, so the amounts of the bill would be lost. `protect()` writes every amount as "CHF 180.00": the
letters break the run, and privacy-filter keeps numbers next to a currency.
"""

from __future__ import annotations

import re

# 1'200.00 / 1’200.00 / 180.00 / 180,00 ; not a date (15.11.2026) and not part of a longer number
AMOUNT = re.compile(r"(?<![\d'’.,])(\d{1,3}(?:['’]\d{3})+|\d+)[.,](\d{2})(?![\d.,])")
_CHF_BEFORE = re.compile(r"(?:CHF|Fr\.)\s*$", re.IGNORECASE)
INTEGER = re.compile(r"(?<![\d'’.,])(\d{1,3}(?:['’]\d{3})+|\d+)(?![\d'’]|[.,]\d)")
DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.((?:19|20)\d{2})\b")


def to_number(text: str) -> float:
    return float(re.sub(r"['’\s]", "", text).replace(",", "."))


def protect(text: str) -> str:
    """Every amount gets a CHF in front of it (if it has none), so privacy-filter leaves it alone."""
    out = []
    for line in text.split("\n"):
        pieces, last = [], 0
        for m in AMOUNT.finditer(line):
            pieces.append(line[last:m.start()])
            pieces.append(m.group(0) if _CHF_BEFORE.search(line[: m.start()]) else f"CHF {m.group(0)}")
            last = m.end()
        pieces.append(line[last:])
        out.append("".join(pieces))
    return "\n".join(out)


def numbers_in(text: str) -> set[float]:
    """Every number printed in the text (amounts and whole numbers): what an extracted value must be one of."""
    found = {to_number(m.group(0)) for m in AMOUNT.finditer(text)}
    found |= {to_number(m.group(0)) for m in INTEGER.finditer(text)}
    return found


def dates_in(text: str) -> set[str]:
    """Dates as DD.MM.YYYY (zero-padded)."""
    return {f"{int(d):02d}.{int(m):02d}.{y}" for d, m, y in DATE.findall(text)}


def normalise_date(value: str | None) -> str | None:
    if not value:
        return None
    m = DATE.search(str(value))
    return f"{int(m.group(1)):02d}.{int(m.group(2)):02d}.{m.group(3)}" if m else None
