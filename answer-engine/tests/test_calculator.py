"""The calculator against every CALCULATE turn of Evals/all_cases.jsonl (numbers recomputed by Evals/build.py)."""

import json

import pytest

from answer_engine.calculator import cost_share, from_slots, load_params, missing_slots
from answer_engine.settings import ROOT

PARAMS = load_params(ROOT / "config" / "cost_sharing.yaml", 2026)
CASES = [json.loads(line) for line in (ROOT.parent / "Evals" / "all_cases.jsonl").read_text("utf-8").splitlines()
         if line.strip()]
CALC_TURNS = [(c["id"], i, t) for c in CASES for i, t in enumerate(c["turns"]) if t.get("calc")]
# Evals field -> calculator argument / result field
ARGS = {"franchise_used": "franchise_already_paid", "sb_used": "co_payment_already_paid",
        "generic_rate": "generic_medicine", "bill": "bill", "franchise": "franchise", "hospital_days": "hospital_days",
        "hospital_exempt": "hospital_exempt", "maternity": "maternity", "multimed": "multimed"}
RESULT = {"franchise": "franchise_part", "selbstbehalt": "co_payment", "hospital": "hospital_contribution",
          "customer": "customer", "insurer": "insurer"}


def test_there_are_calculation_cases():
    assert len(CALC_TURNS) >= 40


@pytest.mark.parametrize(("case_id", "turn", "data"), CALC_TURNS, ids=[f"{c}-t{i + 1}" for c, i, _ in CALC_TURNS])
def test_matches_every_eval_calculation(case_id, turn, data):
    calc = data["calc"]
    args = {ARGS[k]: v for k, v in calc.items() if k in ARGS}
    if calc.get("child"):
        args["age_group"] = "child"
    result = cost_share(PARAMS, **args).as_dict()
    for key, expected in data["numbers"].items():
        assert result[RESULT[key]] == pytest.approx(expected), f"{case_id} turn {turn + 1}: {key}"


def test_order_franchise_then_co_payment_then_cap():
    r = cost_share(PARAMS, bill=20000, franchise=300)
    assert (r.franchise_part, r.co_payment, r.customer, r.insurer) == (300, 700, 1000, 19000)
    assert r.co_payment_cap_remaining_after == 0


def test_the_hospital_rate_applied_is_reported():
    """The calculator states every rate it applied (co-payment rate and cap, hospital contribution per day), so an
    answer may say "CHF 15 per day" from the calculator instead of failing the number check."""
    assert cost_share(PARAMS, bill=2500, franchise=1000, hospital_days=4).as_dict()["hospital_contribution_per_day"] \
        == PARAMS.hospital_contribution_per_day
    assert cost_share(PARAMS, bill=2500, franchise=1000).as_dict()["hospital_contribution_per_day"] == 0
    assert cost_share(PARAMS, bill=2500, franchise=0, age_group="child", hospital_days=4).as_dict()[
        "hospital_contribution_per_day"] == 0  # exempt: no rate applied


def test_child_cap_and_no_hospital_contribution():
    r = cost_share(PARAMS, bill=10000, franchise=0, age_group="child", hospital_days=4)
    assert (r.co_payment, r.hospital_contribution, r.customer) == (350, 0, 350)


def test_assumptions_and_warnings_are_reported():
    r = cost_share(PARAMS, bill=1000, franchise=400)
    assert "nothing_paid_yet_this_year" in r.assumptions and "outpatient_no_hospital_days" in r.assumptions
    assert "franchise_not_a_standard_level" in r.warnings


def test_rejects_negative_amounts():
    with pytest.raises(ValueError):
        cost_share(PARAMS, bill=-1, franchise=300)


def test_multimed_cap_from_the_insurance_model_slot():
    assert from_slots(PARAMS, {"bill": 8000, "franchise": 300, "insurance_model": "Multimed"}).customer == 700
    assert cost_share(PARAMS, bill=8000, franchise=0, age_group="child", multimed=True).co_payment == 350


def test_from_slots_and_missing():
    assert missing_slots({"bill": 1000}) == ["franchise"]
    assert from_slots(PARAMS, {"bill": 1000, "franchise": 300, "canton": "BS"}).customer == 370


def test_unknown_year_fails_loudly():
    with pytest.raises(ValueError):
        load_params(ROOT / "config" / "cost_sharing.yaml", 1999)


def test_model_view_states_the_cap_explicitly():
    from answer_engine.calculator import for_model

    result = cost_share(PARAMS, bill=1000, franchise=300).as_dict()
    view = for_model(result)
    assert view["customer_pays"] == 370 and view["co_payment_yearly_cap"] == 700
    status = view["co_payment_cap_status"]
    assert "is NOT reached" in status and "do not say there is no cap" in status
    big = for_model(cost_share(PARAMS, bill=20000, franchise=300).as_dict())
    assert "IS reached" in big["co_payment_cap_status"]


def test_year_timeline_walks_franchise_then_co_payment_then_cap():
    from answer_engine.calculator import year_timeline
    bills = [{"amount": 3000, "date": "2026-06-01", "label": "hospital"},
             {"amount": 180, "date": "2026-02-10", "label": "GP"},
             {"amount": 500, "date": "2026-03-15"},
             {"amount": 9000, "date": "2026-09-01"},
             {"amount": 400, "date": "2026-11-20"}]
    t = year_timeline(PARAMS, bills, franchise=300)
    rows = t["rows"]
    assert [r["bill"] for r in rows] == [180, 500, 3000, 9000, 400]  # date order
    assert rows[0]["franchise_part"] == 180 and rows[0]["phase_after"] == "franchise"
    assert rows[1]["franchise_part"] == 120 and rows[1]["co_payment"] == 38 and rows[1]["phase_after"] == "co_payment"
    assert rows[3]["phase_after"] == "cap_reached" and rows[3]["co_payment_used"] == 700
    assert rows[4]["customer"] == 0 and rows[4]["insurer"] == 400  # after the cap the insurer pays everything
    assert t["totals"]["customer"] == 1000 == t["max_out_of_pocket"]
    assert t["totals"]["customer"] + t["totals"]["insurer"] == t["totals"]["bills"]
