"""Step 3: Apertus reads the fields from the masked text; code checks each one against the document.

The model only copies values. Every number it returns must be printed in the text, and every date too:
a value that is not there is dropped (set to null) and reported in `rejected`. So the calculator never runs
on a number the model invented.
"""

from __future__ import annotations

import logging
import re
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


# Fields whose number must be printed on a line that names it.
_FRANCHISE = r"franchise|deductible|franchigia"
LABELLED = {
    "franchise_level": _FRANCHISE,
    "franchise_used_year": _FRANCHISE,
    "co_payment_used_year": r"selbstbehalt|quote-part|aliquota|co-?payment|kostenbeteiligung|participation",
    "co_payment_cap": r"max|höchstens|hochstens|plafond|massim|cap\b|limit",
    "hospital_days": r"tag|tage|jour|giorn|day",
}


def on_labelled_line(number: float, text: str, pattern: str) -> bool:
    label = re.compile(pattern, re.IGNORECASE)
    return any(number in numbers_in(line) for line in text.split("\n") if label.search(line))


def consistency(f: BillFields) -> list[str]:
    """Arithmetic a correct reading of a "You receive / You pay" overview satisfies. Each failure is reported on
    the read-back (the user checks the amounts) and the statement is then not judged right or wrong."""
    if not f.invoices:
        return []
    issues = []

    def differs(a: float | None, b: float) -> bool:
        return a is not None and abs(a - b) > 0.05

    if differs(f.total_amount, sum(i.amount for i in f.invoices)):
        issues.append("invoice_rows_do_not_add_up_to_the_total")
    if differs(f.total_you_receive, sum(i.you_receive or 0 for i in f.invoices)):
        issues.append("you_receive_rows_do_not_add_up")
    if differs(f.total_you_pay, sum(i.you_pay or 0 for i in f.invoices)):
        issues.append("you_pay_rows_do_not_add_up")
    if f.total_you_receive is not None and f.total_you_pay is not None:
        net = round(f.total_you_receive - f.total_you_pay, 2)
        if differs(f.net_you_receive, net) or differs(f.net_you_pay, -net):
            issues.append("payout_is_not_receive_minus_pay")
    return issues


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
        if number not in numbers or (key in LABELLED and not on_labelled_line(number, text, LABELLED[key])):
            rejected.append(key)  # not printed, or printed but not next to its label (an invoice amount
            continue              # is not a franchise just because both are 500)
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
    # the overview is the layout with "you receive / you pay" per invoice; its totals alone do not make one
    overview = any(i.you_receive is not None or i.you_pay is not None for i in clean.get("invoices") or [])
    split = any(clean.get(k) is not None for k in ("customer_share_this_bill", "franchise_this_bill",
                                                    "co_payment_this_bill", "insurer_pays_this_bill"))
    if not overview and split:  # a classic statement: "your share" copied into "you pay" is the misread
        for key in ("total_you_receive", "total_you_pay", "net_you_receive", "net_you_pay"):
            if clean.pop(key, None) is not None:
                rejected.append(key)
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
