"""The calculator tool: from the bill's fields to the Brain's slots, the KVG split, and a check of the statement.

The calculator is the answer-engine's (answer_engine.calculator, parameters in answer-engine/config/
cost_sharing.yaml): one implementation of the KVG split for the whole bot. It is a tool, not the model:
- it splits the bill once bill amount and franchise are known (else the Brain asks: CLARIFY);
- it checks the statement line by line: if the insurer's figures differ from ours, the user is told so;
- if the statement prints no franchise (the CSS "You receive / You pay" overview), it tries every franchise
  level: when exactly one reproduces every invoice, that level is offered on the confirmation screen as a
  suggestion ("probably CHF 300"). It is used only once the user confirms it.
"""

from __future__ import annotations

import re
from dataclasses import asdict
from typing import Any

from answer_engine import calculator as calc
from answer_engine.settings import get_settings
from answer_engine.textutil import numbers

from .extract import BillFields, consistency

TOLERANCE = 0.05  # CHF; rounding to 5 Rappen
# yearly co-payment cap -> what it tells us about the person (cost_sharing.yaml, 2026)
_CAP_HINTS = {350.0: {"age_group": "child"}, 400.0: {"insurance_model": "Multimed"}}


def _before(used_year: float | None, this_bill: float | None) -> float | None:
    """Paid this year BEFORE this bill: the statement prints the yearly total including this bill."""
    if used_year is None or this_bill is None:
        return None
    return round(max(used_year - this_bill, 0.0), 2)


def statement_customer_share(f: BillFields) -> float | None:
    """What the statement says the person bears in total."""
    if f.customer_share_this_bill is not None:
        return f.customer_share_this_bill
    if f.invoices:
        return round(sum(i.customer_share()[0] for i in f.invoices), 2)
    return None


def to_slots(f: BillFields) -> dict[str, Any]:
    """The answer-engine's slot names (calculator.SLOT_TO_ARG). None = unknown: the Brain asks for it."""
    slots: dict[str, Any] = {
        "bill": f.bill_total(),
        "franchise": f.franchise_level,
        "franchise_already_paid": _before(f.franchise_used_year, f.franchise_this_bill),
        "co_payment_already_paid": _before(f.co_payment_used_year, f.co_payment_this_bill),
    }
    if f.care_type == "inpatient" and f.hospital_days:
        slots["hospital_days"] = f.hospital_days
    if f.co_payment_cap in _CAP_HINTS:
        slots.update(_CAP_HINTS[f.co_payment_cap])
    # what the statement says: numbers the Brain may repeat (its number check allows slot values)
    for key, value in (("statement_customer_share", statement_customer_share(f)),
                       ("statement_insurer_pays", f.insurer_pays_this_bill),
                       ("statement_you_receive", f.total_you_receive), ("statement_you_pay", f.total_you_pay),
                       ("statement_net_you_receive", f.net_you_receive), ("statement_net_you_pay", f.net_you_pay)):
        slots[key] = value
    return {k: v for k, v in slots.items() if v is not None}


def params_for(year: int | None) -> tuple[calc.CostParams, list[str]]:
    s = get_settings()
    path = s.path(s.calculator.params_file)
    if year:
        try:
            return calc.load_params(path, year), []
        except ValueError:
            pass
    return calc.load_params(path, s.calculator.year), [f"no_parameters_for_{year}_used_{s.calculator.year}"]


def params_dict(year: int | None) -> dict[str, Any]:
    return asdict(params_for(year)[0])


_FRANCHISE_WORD = re.compile(r"franchise|franchigia|deductible|selbstbehalt-?stufe", re.IGNORECASE)


def asked_franchise(text: str, year: int | None) -> float | None:
    """A franchise level named in a follow-up ("und wenn meine Franchise 500 wäre?"), or None.
    Only a real level counts (cost_sharing.yaml), so an amount of the bill is not taken for one."""
    if not _FRANCHISE_WORD.search(text):
        return None
    params, _ = params_for(year)
    levels = set(params.franchise_options_adult) | set(params.franchise_options_child)
    for n in numbers(text):
        if n.value in levels and n.kind != "percent":
            return n.value
    return None


_STATEMENT_SPLIT = ("customer_share_this_bill", "insurer_pays_this_bill", "franchise_this_bill",
                    "co_payment_this_bill", "hospital_contribution_this_bill", "total_you_receive", "total_you_pay",
                    "net_you_receive", "net_you_pay")


def what_if(f: BillFields, franchise: float) -> BillFields:
    """The confirmed bill as it would be with another franchise: the statement's own split is replaced by the
    calculator's. Per invoice: if you paid the doctor (you received a refund), you get back the amount minus your
    share; if the insurer paid the doctor (you had to pay), you owe your share."""
    g = f.model_copy(update={"franchise_level": franchise, **{k: None for k in _STATEMENT_SPLIT}})
    if not f.invoices:
        return g
    params, _ = params_for(f.year())
    rows = {r["n"]: r for r in per_invoice(params, g, franchise)}
    invoices = []
    for n, inv in enumerate(f.invoices, 1):
        share = rows[n]["calculator"]
        paid_doctor = (inv.you_receive or 0) > 0 or not (inv.you_pay or 0) > 0
        receive, pay = (round(inv.amount - share, 2), 0.0) if paid_doctor else (0.0, round(share, 2))
        invoices.append(inv.model_copy(update={"you_receive": receive, "you_pay": pay}))
    receive, pay = round(sum(i.you_receive for i in invoices), 2), round(sum(i.you_pay for i in invoices), 2)
    net = round(receive - pay, 2)
    return g.model_copy(update={"invoices": invoices, "total_you_receive": receive, "total_you_pay": pay,
                                "net_you_receive": net if net >= 0 else None,
                                "net_you_pay": -net if net < 0 else None})


def label(n: int, date: str | None) -> str:
    """Invoice number on the statement, with its date when it was read ("1 (01.01.2022)")."""
    return f"{n} ({date})" if date else str(n)


def per_invoice(params: calc.CostParams, f: BillFields, franchise: float, franchise_before: float = 0,
                co_payment_before: float = 0) -> list[dict[str, Any]]:
    """Each invoice through the calculator in date order, carrying franchise and co-payment forward."""
    out = []
    f_paid, c_paid = franchise_before, co_payment_before
    invoices = list(enumerate(f.invoices, 1))
    if all(inv.date for _, inv in invoices):  # else keep the printed order (a statement lists them by date)
        invoices.sort(key=lambda x: x[1].date[-4:] + x[1].date[3:5] + x[1].date[:2])
    for n, inv in invoices:
        r = calc.cost_share(params, inv.amount, franchise, f_paid, c_paid)
        f_paid += r.franchise_part
        c_paid += r.co_payment
        share, certain = inv.customer_share()
        out.append({"n": n, "invoice": label(n, inv.date), "amount": inv.amount, "statement": share,
                    "franchise_part": round(r.franchise_part, 2), "co_payment": round(r.co_payment, 2),
                    "you_receive": inv.you_receive, "you_pay": inv.you_pay,
                    "calculator": round(r.customer, 2), "insurer": round(inv.amount - r.customer, 2),
                    "certain": certain,
                    "match": abs(share - r.customer) <= TOLERANCE})
    return out


def suggest_franchise(f: BillFields) -> dict[str, Any] | None:
    """The one franchise level that reproduces every invoice of the statement (nothing paid before), or None."""
    if f.franchise_level is not None or not f.invoices or not any(i.customer_share()[1] for i in f.invoices):
        return None
    params, _ = params_for(f.year())
    fits = [level for level in params.franchise_options_adult
            if all(r["match"] for r in per_invoice(params, f, level))]
    if len(fits) != 1:
        return None
    return {"franchise": fits[0], "assumes": "nothing_paid_yet_this_year",
            "reason": "the only franchise level that gives the statement's amounts"}


def calculate(f: BillFields) -> dict[str, Any]:
    """The calculator tool. Returns {"ok", "missing", "result", "check", "warnings", "suggestion"}."""
    out: dict[str, Any] = {"ok": False, "missing": [], "result": None, "check": None, "warnings": [],
                           "suggestion": None}
    if f.insurance == "supplementary":
        out["warnings"].append("supplementary_insurance_no_kvg_split")
        return out
    issues = consistency(f)
    out["warnings"] += [f"amounts_inconsistent:{i}" for i in issues]
    slots = to_slots(f)
    out["missing"] = calc.missing_slots(slots)
    if out["missing"]:  # no suggestion from rows that do not add up
        out["suggestion"] = suggest_franchise(f) if "franchise" in out["missing"] and not issues else None
        return out
    params, warnings = params_for(f.year())
    warnings = out["warnings"] + warnings
    try:
        result = calc.from_slots(params, slots).as_dict()
    except ValueError as exc:
        out["warnings"].append(f"invalid: {exc}")
        return out
    invoices = (per_invoice(params, f, slots["franchise"], slots.get("franchise_already_paid", 0),
                            slots.get("co_payment_already_paid", 0)) if f.invoices else [])
    check = compare(f, result, params, slots)
    if check is not None:
        check["reliable"] = not issues  # a reading that does not add up cannot prove the statement wrong
    return {**out, "ok": True, "result": result, "check": check, "warnings": warnings, "invoices": invoices}


def compare(f: BillFields, result: dict[str, Any], params: calc.CostParams,
            slots: dict[str, Any]) -> dict[str, Any] | None:
    """Our split next to the statement's. None if the document prints no split (an invoice)."""
    pairs = [("customer", f.customer_share_this_bill, result["customer"]),
             ("franchise_part", f.franchise_this_bill, result["franchise_part"]),
             ("co_payment", f.co_payment_this_bill, result["co_payment"]),
             ("insurer", f.insurer_pays_this_bill, result["insurer"])]
    rows = [{"item": k, "statement": s, "calculator": c, "match": abs(s - c) <= TOLERANCE}
            for k, s, c in pairs if s is not None]
    if f.invoices:
        for r in per_invoice(params, f, slots["franchise"], slots.get("franchise_already_paid", 0),
                             slots.get("co_payment_already_paid", 0)):
            rows.append({"item": f"invoice {r['invoice']}", "statement": r["statement"],
                         "calculator": r["calculator"], "match": r["match"] or not r["certain"]})
        share = statement_customer_share(f)
        if f.customer_share_this_bill is None and share is not None:
            rows.append({"item": "customer", "statement": share, "calculator": result["customer"],
                         "match": abs(share - result["customer"]) <= TOLERANCE})
    if not rows:
        return None
    return {"matches": all(r["match"] for r in rows), "rows": rows}
