"""Step 3: Apertus reads the fields from the masked text; code checks each one against the document.

The model only copies values. Every number it returns must be printed in the text, and every date too:
a value that is not there is dropped (set to null) and reported in `rejected`. So the calculator never runs
on a number the model invented.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal

from apertus_client import ApertusClient
from pydantic import BaseModel, Field

from .amounts import dates_in, normalise_date, numbers_in

log = logging.getLogger("bill_scan.extract")

PROMPT_FILE = Path(__file__).resolve().parents[2] / "prompts" / "extract.md"

NUMBER_FIELDS = ("total_amount", "franchise_this_bill", "co_payment_this_bill", "hospital_contribution_this_bill",
                 "customer_share_this_bill", "insurer_pays_this_bill", "franchise_level", "franchise_used_year",
                 "co_payment_used_year", "co_payment_cap", "calendar_year", "hospital_days", "total_you_receive",
                 "total_you_pay", "net_you_receive", "net_you_pay")
DATE_FIELDS = ("invoice_date", "treatment_date")


class LineItem(BaseModel):
    service: str
    amount: float


class Invoice(BaseModel):
    """One row of a statement overview (CSS layout "Invoice amount / You receive / You pay")."""

    provider: str | None = None
    date: str | None = None
    amount: float
    you_receive: float | None = None
    you_pay: float | None = None

    def customer_share(self) -> tuple[float, bool]:
        """What the person bears for this invoice, and whether that reading is certain.
        You receive > 0: they paid the doctor (tiers garant), the insurer refunds part -> amount - receive + pay.
        Only You pay > 0: the insurer paid the doctor (tiers payant), they owe their share -> pay.
        Both 0: either all of it was franchise (they paid the doctor) or the insurer paid all: ambiguous."""
        receive, pay = self.you_receive or 0.0, self.you_pay or 0.0
        if receive > 0:
            return round(self.amount - receive + pay, 2), True
        if pay > 0:
            return pay, True
        return self.amount, False


class BillFields(BaseModel):
    document_type: Literal["statement", "invoice", "other"] = "other"
    insurance: Literal["basic", "supplementary"] | None = None
    care_type: Literal["outpatient", "inpatient"] | None = None
    invoice_date: str | None = None
    treatment_date: str | None = None
    total_amount: float | None = None
    franchise_this_bill: float | None = None
    co_payment_this_bill: float | None = None
    hospital_contribution_this_bill: float | None = None
    customer_share_this_bill: float | None = None
    insurer_pays_this_bill: float | None = None
    franchise_level: float | None = None
    franchise_used_year: float | None = None
    co_payment_used_year: float | None = None
    co_payment_cap: float | None = None
    calendar_year: int | None = None
    hospital_days: int | None = None
    total_you_receive: float | None = None
    total_you_pay: float | None = None
    net_you_receive: float | None = None
    net_you_pay: float | None = None
    invoices: list[Invoice] = Field(default_factory=list)
    line_items: list[LineItem] = Field(default_factory=list)

    def bill_total(self) -> float | None:
        if self.total_amount is not None:
            return self.total_amount
        return round(sum(i.amount for i in self.invoices), 2) if self.invoices else None

    def year(self) -> int | None:
        """The calendar year that decides the cost-sharing rules: the treatment date wins."""
        for d in (self.treatment_date, self.invoice_date):
            if d:
                return int(d[-4:])
        return self.calendar_year


def system_prompt() -> str:
    return PROMPT_FILE.read_text(encoding="utf-8")


def ground(raw: dict[str, Any], text: str) -> tuple[BillFields, list[str]]:
    """Keep only values printed in the document. Returns the fields and the names of the rejected ones."""
    numbers, dates = numbers_in(text), dates_in(text)
    clean: dict[str, Any] = {}
    rejected: list[str] = []
    for key in NUMBER_FIELDS:
        value = raw.get(key)
        if value is None or value == "":
            continue
        try:
            number = float(str(value).replace("'", "").replace("’", ""))
        except ValueError:
            rejected.append(key)
            continue
        if number not in numbers:
            rejected.append(key)
            continue
        clean[key] = int(number) if key in ("calendar_year", "hospital_days") else number
    for key in DATE_FIELDS:
        value = normalise_date(raw.get(key))
        if raw.get(key) and value not in dates:
            rejected.append(key)
        elif value:
            clean[key] = value
    choices = (("document_type", ("statement", "invoice", "other")), ("insurance", ("basic", "supplementary")),
               ("care_type", ("outpatient", "inpatient")))
    for key, allowed in choices:
        if raw.get(key) in allowed:
            clean[key] = raw[key]
    items = []
    for item in raw.get("line_items") or []:
        try:
            amount = float(item.get("amount"))
        except (TypeError, ValueError, AttributeError):
            continue
        if amount in numbers and str(item.get("service") or "").strip():
            items.append(LineItem(service=str(item["service"]).strip()[:80], amount=amount))
    clean["line_items"] = items
    invoices = []
    for i, inv in enumerate(raw.get("invoices") or []):
        if not isinstance(inv, dict):
            continue
        row: dict[str, Any] = {"provider": (str(inv.get("provider") or "").strip()[:80] or None)}
        ok = True
        for key in ("amount", "you_receive", "you_pay"):
            v = inv.get(key)
            if v is None:
                continue
            try:
                v = float(v)
            except (TypeError, ValueError):
                ok = False
                continue
            if v not in numbers:
                ok = False
            row[key] = v
        date = normalise_date(inv.get("date"))
        row["date"] = date if date in dates else None
        if ok and "amount" in row:
            invoices.append(Invoice.model_validate(row))
        else:
            rejected.append(f"invoices[{i}]")
    clean["invoices"] = invoices
    sanity(clean, rejected)
    if rejected:
        log.info("not in the document, dropped: %s", ",".join(rejected))
    return BillFields.model_validate(clean), rejected


def sanity(clean: dict[str, Any], rejected: list[str]) -> None:
    """Layout rules a model gets wrong: in a "You receive / You pay" overview the column totals are not the
    customer's share or the insurer's payment, and a net of 0 next to a printed net in the other direction is
    not printed: it is a guess."""
    overview = clean.get("total_you_receive") is not None or clean.get("total_you_pay") is not None
    if overview:  # no franchise / co-payment columns in this layout: a column total copied there is a misread
        columns = {clean.get(k) for k in ("total_you_pay", "total_you_receive", "net_you_receive",
                                          "net_you_pay")} - {None}
        for key in ("customer_share_this_bill", "insurer_pays_this_bill", "franchise_this_bill",
                    "co_payment_this_bill"):
            if key in clean and clean[key] in columns:
                del clean[key]
                rejected.append(key)
    for key, other in (("net_you_pay", "net_you_receive"), ("net_you_receive", "net_you_pay")):
        if clean.get(key) == 0 and clean.get(other):
            del clean[key]


def extract(client: ApertusClient, clean_text: str, *, model: str | None = None) -> tuple[BillFields, list[str]]:
    """Apertus (JSON mode, temperature 0) -> grounded fields."""
    raw = client.chat_json(
        [{"role": "user", "content": f"Document:\n<<<\n{clean_text}\n>>>\nAnswer with the JSON object only."}],
        system=system_prompt(), model=model, temperature=0.0, max_tokens=900,
    )
    if not isinstance(raw, dict):
        raw = {}
    return ground(raw, clean_text)
