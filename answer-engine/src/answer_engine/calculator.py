"""The KVG/LAMal cost split, in plain Python: the model never does the maths.

Order (BAG): first the franchise, then 10 % co-payment (Selbstbehalt) on the rest up to the yearly cap, plus
CHF 15 per hospital day for adults. Parameters per calendar year come from config/cost_sharing.yaml; the numbers
are the ones of Evals/facts.md and are tested against every CALCULATE case of Evals/all_cases.jsonl.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml


@dataclass(frozen=True)
class CostParams:
    year: int
    co_payment_rate: float
    co_payment_rate_generic: float
    co_payment_cap_adult: float
    co_payment_cap_child: float
    co_payment_cap_multimed_adult: float
    hospital_contribution_per_day: float
    franchise_ordinary_adult: float
    franchise_ordinary_child: float
    franchise_options_adult: tuple[float, ...]
    franchise_options_child: tuple[float, ...]
    sources: tuple[str, ...] = ()


@lru_cache(maxsize=8)
def load_params(path: Path, year: int) -> CostParams:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    years = data["years"]
    if year not in years:
        raise ValueError(f"{path}: no cost-sharing parameters for {year} (have {sorted(years)})")
    p = dict(years[year])
    for key in ("franchise_options_adult", "franchise_options_child", "sources"):
        p[key] = tuple(p.get(key, ()))
    return CostParams(year=year, **p)


@dataclass
class CostShare:
    bill: float
    franchise_part: float  # paid from the franchise (deductible)
    co_payment: float  # Selbstbehalt / quote-part / aliquota
    hospital_contribution: float
    customer: float  # what the insured person pays in total for this bill
    insurer: float  # what the insurer pays
    co_payment_cap: float
    co_payment_rate: float
    franchise_remaining_after: float
    co_payment_cap_remaining_after: float
    assumptions: list[str] = field(default_factory=list)  # machine-readable assumption codes
    warnings: list[str] = field(default_factory=list)
    year: int = 0
    co_payment_base: float = 0  # the rest of the bill after the franchise part: the co-payment is a share of it
    hospital_contribution_per_day: float = 0  # the daily rate applied (0: no inpatient days, or exempt)

    def as_dict(self) -> dict[str, Any]:
        out = {k: _clean(v) for k, v in self.__dict__.items()}
        out["co_payment_cap_reached"] = self.co_payment_cap_remaining_after == 0 and self.co_payment_rate > 0
        return out


# What an assumption code means, for the model (it phrases it in the answer language).
ASSUMPTION_TEXT = {
    "nothing_paid_yet_this_year": "assumed: nothing paid yet this calendar year (franchise and co-payment unused)",
    "outpatient_no_hospital_days": "assumed: outpatient treatment, no hospital stay",
    "hospital_contribution_exempt": "no hospital contribution: the person is exempt (child, young adult in education)",
    "maternity_no_cost_sharing": "maternity services: no franchise and no co-payment",
}


SILENT_ASSUMPTIONS = {"outpatient_no_hospital_days"}


def for_model(result: dict[str, Any]) -> dict[str, Any]:
    """The calculator result as the compose model sees it: explicit facts, no codes to misread.
    E.g. the cap is stated as "exists, not reached" so the model cannot say "there is no cap"."""
    cap, reached = result["co_payment_cap"], result.get("co_payment_cap_reached")
    return {
        "bill": result["bill"],
        "customer_pays": result["customer"],
        "insurer_pays": result["insurer"],
        "steps": {"1_franchise_part": result["franchise_part"],
                  "2_rest_of_bill_after_franchise": result.get("co_payment_base", 0),
                  "3_co_payment": result["co_payment"],
                  "4_hospital_contribution": result["hospital_contribution"]},
        "co_payment_rate_percent": round(result["co_payment_rate"] * 100),
        "co_payment_yearly_cap": cap,
        "co_payment_cap_status": (
            f"the yearly cap of CHF {cap} exists and IS reached with this bill" if reached
            else f"the yearly cap of CHF {cap} exists and is NOT reached (do not say there is no cap)"
        ),
        # only assumptions that change the amount are shown; "no hospital stay" for an ordinary bill is noise
        "assumptions": [ASSUMPTION_TEXT.get(a, a) for a in result.get("assumptions", [])
                        if a not in SILENT_ASSUMPTIONS],
        "warnings": result.get("warnings", []),
    }


def _clean(value: Any) -> Any:
    if isinstance(value, float):
        value = round(value, 2)
        return int(value) if value == int(value) else value
    return value


def cost_share(
    params: CostParams,
    bill: float,
    franchise: float,
    franchise_already_paid: float = 0,
    co_payment_already_paid: float = 0,
    age_group: Literal["adult", "child"] = "adult",
    hospital_days: int = 0,
    hospital_exempt: bool = False,
    generic_medicine: bool = False,
    maternity: bool = False,
    multimed: bool = False,
) -> CostShare:
    """Split one bill between the insured person and the insurer."""
    for name, value in (("bill", bill), ("franchise", franchise), ("franchise_already_paid", franchise_already_paid),
                        ("co_payment_already_paid", co_payment_already_paid), ("hospital_days", hospital_days)):
        if value is None or value < 0:
            raise ValueError(f"{name} must be a number >= 0")
    child = age_group == "child"
    if child:
        cap = params.co_payment_cap_child
    else:
        cap = params.co_payment_cap_multimed_adult if multimed else params.co_payment_cap_adult
    rate = params.co_payment_rate_generic if generic_medicine else params.co_payment_rate
    assumptions: list[str] = []
    warnings: list[str] = []
    options = params.franchise_options_child if child else params.franchise_options_adult
    if franchise not in options:
        warnings.append("franchise_not_a_standard_level")
    if franchise_already_paid > franchise:
        warnings.append("franchise_already_paid_above_franchise")
    if not franchise_already_paid:
        assumptions.append("nothing_paid_yet_this_year")
    if not hospital_days:
        assumptions.append("outpatient_no_hospital_days")

    if maternity:
        return CostShare(bill=bill, franchise_part=0, co_payment=0, hospital_contribution=0, customer=0,
                         insurer=bill, co_payment_cap=cap, co_payment_rate=0,
                         franchise_remaining_after=max(franchise - franchise_already_paid, 0),
                         co_payment_cap_remaining_after=max(cap - co_payment_already_paid, 0),
                         assumptions=[*assumptions, "maternity_no_cost_sharing"], warnings=warnings, year=params.year)

    franchise_part = min(bill, max(franchise - franchise_already_paid, 0))
    rest = bill - franchise_part
    co_payment = min(round(rest * rate, 2), max(cap - co_payment_already_paid, 0))
    exempt = child or hospital_exempt
    hospital = 0 if exempt else hospital_days * params.hospital_contribution_per_day
    if hospital_days and exempt:
        assumptions.append("hospital_contribution_exempt")
    customer = franchise_part + co_payment + hospital
    return CostShare(
        bill=bill, franchise_part=franchise_part, co_payment=co_payment, hospital_contribution=hospital,
        customer=customer, insurer=bill - customer, co_payment_cap=cap, co_payment_rate=rate,
        franchise_remaining_after=max(franchise - franchise_already_paid - franchise_part, 0),
        co_payment_cap_remaining_after=max(cap - co_payment_already_paid - co_payment, 0),
        assumptions=assumptions, warnings=warnings, year=params.year, co_payment_base=rest,
        hospital_contribution_per_day=params.hospital_contribution_per_day if hospital else 0,
    )


# Slot names (understand step, memory) -> calculator arguments.
SLOT_TO_ARG = {
    "bill": "bill",
    "franchise": "franchise",
    "franchise_already_paid": "franchise_already_paid",
    "co_payment_already_paid": "co_payment_already_paid",
    "age_group": "age_group",
    "hospital_days": "hospital_days",
    "hospital_exempt": "hospital_exempt",
    "generic_medicine": "generic_medicine",
    "maternity": "maternity",
    "multimed": "multimed",
}
REQUIRED_SLOTS = ("bill", "franchise")


def missing_slots(slots: dict[str, Any]) -> list[str]:
    """Required calculator inputs still unknown. The others have defaults that are stated as assumptions."""
    return [s for s in REQUIRED_SLOTS if slots.get(s) is None]


def from_slots(params: CostParams, slots: dict[str, Any]) -> CostShare:
    args = {SLOT_TO_ARG[k]: v for k, v in slots.items() if k in SLOT_TO_ARG and v is not None}
    if "multimed" in str(slots.get("insurance_model") or "").lower():
        args["multimed"] = True
    return cost_share(params, **args)


# ---------- "my year": several bills across one calendar year ----------

PHASES = ("franchise", "co_payment", "cap_reached")


def year_timeline(
    params: CostParams,
    bills: list[dict[str, Any]],
    franchise: float,
    age_group: Literal["adult", "child"] = "adult",
    multimed: bool = False,
) -> dict[str, Any]:
    """Run the calculator bill after bill through one calendar year (in date order): the franchise is used up
    first, then 10 % co-payment applies, then the yearly cap is reached and the insurer pays the rest.

    bills: [{"amount": 180, "date": "2026-02-10", "label": "GP"}, ...] (date and label optional). Each row
    carries what was paid on that bill and the running totals, so a chart can draw the year."""
    rows: list[dict[str, Any]] = []
    franchise_paid = co_paid = customer_total = insurer_total = 0.0
    ordered = sorted(enumerate(bills), key=lambda ib: (str(ib[1].get("date") or ""), ib[0]))
    for i, b in ordered:
        share = cost_share(params, bill=float(b["amount"]), franchise=franchise, franchise_already_paid=franchise_paid,
                           co_payment_already_paid=co_paid, age_group=age_group,
                           hospital_days=int(b.get("hospital_days") or 0), multimed=multimed)
        franchise_paid += share.franchise_part
        co_paid += share.co_payment
        customer_total += share.customer
        insurer_total += share.insurer
        phase = ("franchise" if share.franchise_remaining_after > 0
                 else "cap_reached" if share.co_payment_cap_remaining_after == 0 else "co_payment")
        rows.append({
            "index": i, "date": b.get("date"), "label": b.get("label"), "bill": _clean(share.bill),
            "franchise_part": _clean(share.franchise_part), "co_payment": _clean(share.co_payment),
            "hospital_contribution": _clean(share.hospital_contribution),
            "customer": _clean(share.customer), "insurer": _clean(share.insurer),
            "franchise_used": _clean(franchise_paid), "co_payment_used": _clean(co_paid),
            "customer_total": _clean(customer_total), "insurer_total": _clean(insurer_total),
            "phase_after": phase,
        })
    cap = share.co_payment_cap if rows else (
        params.co_payment_cap_child if age_group == "child"
        else params.co_payment_cap_multimed_adult if multimed else params.co_payment_cap_adult)
    return {
        "year": params.year, "franchise": _clean(franchise), "co_payment_cap": _clean(cap),
        "co_payment_rate": params.co_payment_rate, "rows": rows,
        "max_out_of_pocket": _clean(franchise + cap),  # without hospital contributions
        "totals": {"bills": _clean(sum(r["bill"] for r in rows)), "customer": _clean(customer_total),
                   "insurer": _clean(insurer_total), "franchise_used": _clean(franchise_paid),
                   "co_payment_used": _clean(co_paid)},
        "sources": list(params.sources),
    }
