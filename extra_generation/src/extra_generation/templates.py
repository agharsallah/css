"""Visuals built in code from the calculator's numbers: no model writes them, so no guard needs to read them.

A calculation is fully known before any picture is drawn: the bill, the franchise part, the co-payment, what the
insurer pays. Asking an 8B model to copy those numbers into JSON and a 70B model to judge its wording costs 2-13 s
and fails where nothing is uncertain. So when `data` has the calculator's shape, the visual is filled from reviewed
texts (templates/cost_share.yaml) instead, then checked exactly like a written one (the UI's validator, the form,
the grounding of every number). Anything else, or a template that fails its checks, goes to the model as before.

    donut  data {bill, franchise_part, co_payment, customer, insurer[, hospital_contribution]}: who pays which part
           form donut, chart or auto
    bar    data {bill, by_franchise: [{franchise, customer, insurer}, ...]} (2-12 rows): one bill, several
           franchises, stacked (your part, the insurer's)                                   form bar, chart or auto

Off with EXTRA_GEN_TEMPLATES=off (every visual is written by the model).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .models import VisualRequest
from .prompts import ROOT

TEMPLATES = ROOT / "templates" / "cost_share.yaml"
DONUT_KEYS = ("bill", "franchise_part", "co_payment", "customer", "insurer")


@lru_cache(maxsize=2)
def load(path: Path = TEMPLATES) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def version(path: Path = TEMPLATES) -> str:
    return f"template-{load(path)['version']}"


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    return float(value)


def chf(value: float) -> str:
    """CHF 1'000 / CHF 1'234.50: the Swiss way, which the grounding check and the renderer read alike."""
    whole, cents = divmod(round(value * 100), 100)
    text = f"{whole:,}".replace(",", "'")
    return f"CHF {text}" + (f".{cents:02d}" if cents else "")


def plain(value: float) -> str:
    return f"{value:,.0f}".replace(",", "'") if value == int(value) else f"{value:,.2f}".replace(",", "'")


def _clean(value: float) -> int | float:
    return int(value) if value == int(value) else round(value, 2)


def donut(data: dict[str, Any], texts: dict[str, Any]) -> dict[str, Any] | None:
    values = {k: _num(data.get(k)) for k in DONUT_KEYS}
    if any(v is None for v in values.values()):
        return None
    hospital = _num(data.get("hospital_contribution")) or 0.0
    bill, customer, insurer = values["bill"], values["customer"], values["insurer"]
    assert bill is not None and customer is not None and insurer is not None
    parts = [("franchise", values["franchise_part"]), ("co_payment", values["co_payment"]), ("hospital", hospital)]
    parts = [(k, v) for k, v in parts if v]
    # the calculator's own identities: the parts make the customer's share, and the two shares the bill
    if abs(sum(v for _, v in parts) - customer) > 0.01 or abs(customer + insurer - bill) > 0.01:
        return None
    if not insurer or not parts:  # one side pays it all: a one-slice ring explains nothing
        return None
    fill = {"bill": chf(bill), "customer": chf(customer), "insurer": chf(insurer),
            "franchise_part": chf(values["franchise_part"] or 0), "co_payment": chf(values["co_payment"] or 0),
            "hospital": chf(hospital)}
    t = texts
    joined = t["parts"]["join"].join(t["parts"][k].format(**fill) for k, _ in parts)
    return {
        "kind": "chart",
        "title": t["title"].format(**fill),
        "alt": t["alt"].format(parts=joined, **fill),
        "chart": {"type": "donut", "unit": "CHF",
                  "segments": [{"label": t[k], "value": _clean(v)} for k, v in parts]
                  + [{"label": t["insurer"], "value": _clean(insurer)}],
                  "center_label": fill["bill"]},
        "takeaway": t["takeaway"].format(**fill),
    }


def bar(data: dict[str, Any], texts: dict[str, Any]) -> dict[str, Any] | None:
    bill, rows = _num(data.get("bill")), data.get("by_franchise")
    if bill is None or not isinstance(rows, list) or not 2 <= len(rows) <= 12:
        return None
    clean_rows = []
    for row in rows:
        if not isinstance(row, dict):
            return None
        f, c, i = (_num(row.get(k)) for k in ("franchise", "customer", "insurer"))
        if f is None or c is None or i is None or abs(c + i - bill) > 0.01:
            return None
        clean_rows.append((f, c, i))
    if len({f for f, _, _ in clean_rows}) != len(clean_rows):
        return None
    clean_rows.sort()
    t = texts
    categories = [t["category"].format(franchise=plain(f)) for f, _, _ in clean_rows]
    own = [c for _, c, _ in clean_rows]
    return {
        "kind": "chart",
        "title": t["title"].format(bill=chf(bill)),
        "alt": t["alt"].format(bill=chf(bill), rows="; ".join(
            t["row"].format(franchise=plain(f), customer=chf(c), insurer=chf(i)) for f, c, i in clean_rows)),
        "chart": {"type": "bar", "unit": "CHF", "categories": categories, "stacked": True,
                  "series": [{"name": t["customer"], "values": [_clean(c) for c in own]},
                             {"name": t["insurer"], "values": [_clean(i) for _, _, i in clean_rows]}]},
        "takeaway": t["takeaway"].format(cheapest=chf(min(own)), dearest=chf(max(own))),
    }


def build(request: VisualRequest, language: str, path: Path = TEMPLATES) -> dict[str, Any] | None:
    """The visual for calculator data, or None (not that shape, a form that does not fit, numbers that do not add
    up): then the model writes it."""
    data = request.data
    if not isinstance(data, dict):
        return None
    table = load(path)
    if "by_franchise" in data and request.form in ("bar", "chart", "auto"):
        texts = table["bar"].get(language) or table["bar"]["de"]
        return bar(data, texts)
    if all(k in data for k in DONUT_KEYS) and request.form in ("donut", "chart", "auto"):
        texts = table["donut"].get(language) or table["donut"]["de"]
        return donut(data, texts)
    return None
