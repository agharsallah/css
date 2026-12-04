"""Offline tests: no OCR model, no Apertus, no network, no Speech-in/out.

Two documents: the synthetic sample bill (research/input-data/data/synthetic_leistungsabrechnung.pdf), as docTR
reads it, and the CSS benefit-statement example ("You receive / You pay", fictitious data), as the reader
returns it. Steps follow archi-pt2: read (1-5) -> confirm (6-11)."""

from __future__ import annotations

from typing import Any

import pytest
from answer_engine.memory import InMemoryStore
from answer_engine.models import AnswerResult, GuardInfo
from privacy_filter.models import FilterResult

from bill_scan import bill, extract, orchestrator, privacy, readback, safety_in, safety_out, steps
from bill_scan.amounts import dates_in, numbers_in, protect
from bill_scan.brain import Brain, question
from bill_scan.extract import BillFields, Invoice
from bill_scan.ocr import OcrResult, Word, rows

OCR_TEXT = """SYNTHETISCHES BEISPIEL FUR DIE HACKATHON-CHALLENGE KEIN ECHTES DOKUMENT
Anna Beispiel Versicherte Person: Anna Beispiel
Musterweg 12 Versicherten-Nr: 000 000 001
4000 Musterstadt Leistungsabrechnung Nr.: 0000 0001
Datum: 15.11.2026
Behandlung: 10.11.2026
Leistungsabrechnung Grundversicherung (ambulant)
Leistung Betrag CHF Franchise CHF Selbstbehali CHF Vergutung CHF
Konsultation 180.00 180.00 0.00 0.00
Laboruntersuchung 420.00 320.00 10.00 90.00
Rôntgenaufnahme 600.00 0.00 60.00 540.00
Total 1'200.00 500.00 70.00 630.00
Ihr Anteil in dieser Abrechnung: CHF 570.00 (Franchise CHF 500.00 + Selbstbehalt CHF 70.00)
Vergutung durch Ihre Krankenversicherung: CHF 630.00
Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00 ausgeschopft
Selbstbehalt im Kalenderjahr 2026: CHF 70.00 von max. CHF 700.00"""

GOOD = {"document_type": "statement", "insurance": "basic", "care_type": "outpatient", "invoice_date": "15.11.2026",
        "treatment_date": "10.11.2026", "total_amount": 1200, "franchise_this_bill": 500, "co_payment_this_bill": 70,
        "customer_share_this_bill": 570, "insurer_pays_this_bill": 630, "franchise_level": 500,
        "franchise_used_year": 500, "co_payment_used_year": 70, "co_payment_cap": 700, "calendar_year": 2026,
        "line_items": [{"service": "Konsultation", "amount": 180}, {"service": "Erfunden", "amount": 999}]}

CSS_TEXT = """BENEFIT STATEMENT
Billing date: 01.01.2022
1 Invoice amount 2 You receive 3 You pay
01.01.2022 CHF 500.00 CHF 180.00 CHF 0.00
02.01.2022 CHF 200.00 CHF 0.00 CHF 20.00
Total CHF 700.00 CHF 180.00 CHF 20.00
You receive CHF 160.00
You receive: CHF 180.00 You pay: -CHF 20.00 CHF 160.00"""


def css_statement(**kw: Any) -> BillFields:
    data = dict(document_type="statement", insurance="basic", invoice_date="01.01.2022", total_amount=700,
                total_you_receive=180, total_you_pay=20, net_you_receive=160,
                invoices=[Invoice(date="01.01.2022", amount=500, you_receive=180, you_pay=0),
                          Invoice(date="02.01.2022", amount=200, you_receive=0, you_pay=20)])
    return BillFields(**{**data, **kw})


# ---------- Image-in: amounts, privacy, reading ----------

def test_protect_keeps_table_rows_as_amounts():
    out = protect("Total 1'200.00 500.00 70.00 630.00\nDatum: 15.11.2026\nCHF 570.00")
    assert out.splitlines() == ["Total CHF 1'200.00 CHF 500.00 CHF 70.00 CHF 630.00", "Datum: 15.11.2026", "CHF 570.00"]


def test_numbers_and_dates_in_text():
    assert {1200.0, 570.0, 0.0, 700.0, 2026.0} <= numbers_in(OCR_TEXT)
    assert 15.11 not in numbers_in(OCR_TEXT)  # a date is not an amount
    assert dates_in(OCR_TEXT) == {"15.11.2026", "10.11.2026"}


def test_mask_labels_masks_the_name_everywhere():
    text, found = privacy.mask_labels(OCR_TEXT)
    assert "Anna" not in text
    assert "000 000 001" not in text and "0000 0001" not in text
    assert "Total 1'200.00" in text
    assert found == ["ID_NUMBER", "NAME"]


def test_mask_payout_account_and_holder():
    text, found = privacy.mask_labels("CREDIT SUISSE, CHF1234567891234567891234, in the name of Muster Petra\n"
                                      "Dear Muster Petra\nTotal CHF 700.00")
    assert "1234567891234" not in text and "Petra" not in text and "CHF 700.00" in text
    assert found == ["IBAN", "NAME"]


def test_ground_drops_values_not_in_the_document():
    raw = {**GOOD, "franchise_level": 2500, "treatment_date": "11.11.2026"}
    fields, rejected = extract.ground(raw, OCR_TEXT)
    assert set(rejected) == {"franchise_level", "treatment_date"}
    assert fields.franchise_level is None and fields.treatment_date is None
    assert [i.service for i in fields.line_items] == ["Konsultation"]  # 999 is not on the bill
    assert fields.total_amount == 1200


def test_overview_column_totals_are_not_the_split():
    raw = {"total_amount": 700, "total_you_receive": 180, "total_you_pay": 20, "net_you_receive": 160,
           "net_you_pay": 0, "co_payment_this_bill": 20, "customer_share_this_bill": 20,
           "insurer_pays_this_bill": 160,
           "invoices": [{"date": "01.01.2022", "amount": 500, "you_receive": 180, "you_pay": 0},
                        {"date": "02.01.2022", "amount": 200, "you_receive": 0, "you_pay": 20}]}
    fields, rejected = extract.ground(raw, CSS_TEXT)
    assert fields.co_payment_this_bill is None and fields.customer_share_this_bill is None
    assert fields.insurer_pays_this_bill is None and fields.net_you_pay is None  # 0 next to a printed payout
    assert {"co_payment_this_bill", "customer_share_this_bill", "insurer_pays_this_bill"} <= set(rejected)
    assert len(fields.invoices) == 2 and fields.net_you_receive == 160


# ---------- the calculator tool ----------

def test_sample_bill_matches_the_calculator():
    fields, _ = extract.ground(GOOD, OCR_TEXT)
    assert bill.to_slots(fields)["franchise_already_paid"] == 0  # 500 used this year, all of it on this bill
    tool = bill.calculate(fields)
    assert tool["ok"] and tool["result"]["customer"] == 570 and tool["result"]["insurer"] == 630
    assert tool["check"]["matches"]


def test_sample_bill_v2_high_franchise():
    f = BillFields(total_amount=1200, franchise_level=2500, franchise_this_bill=1200, franchise_used_year=1200,
                   co_payment_this_bill=0, co_payment_used_year=0, customer_share_this_bill=1200,
                   insurer_pays_this_bill=0, treatment_date="10.11.2026", insurance="basic")
    tool = bill.calculate(f)
    assert tool["result"]["customer"] == 1200 and tool["result"]["franchise_remaining_after"] == 1300
    assert tool["check"]["matches"]


def test_a_wrong_statement_is_flagged():
    f = BillFields(total_amount=1200, franchise_level=500, customer_share_this_bill=600, treatment_date="10.11.2026")
    check = bill.calculate(f)["check"]
    assert not check["matches"] and check["rows"][0] == {"item": "customer", "statement": 600, "calculator": 570,
                                                         "match": False}


def test_css_statement_suggests_the_only_franchise_that_fits():
    tool = bill.calculate(css_statement())
    assert tool["missing"] == ["franchise"]
    assert tool["suggestion"]["franchise"] == 300  # 500 -> 180 back and 200 -> 20 to pay only work with 300


def test_css_statement_checks_every_invoice():
    tool = bill.calculate(css_statement(franchise_level=300))
    assert tool["result"]["customer"] == 340 and tool["check"]["matches"]
    assert [(r["calculator"], r["match"]) for r in tool["check"]["rows"][:2]] == [(320, True), (20, True)]
    tool = bill.calculate(css_statement(franchise_level=500))
    assert not tool["check"]["matches"]


def test_missing_franchise_goes_to_the_brain():
    tool = bill.calculate(BillFields(document_type="invoice", total_amount=350))
    assert not tool["ok"] and tool["missing"] == ["franchise"] and tool["suggestion"] is None


def test_supplementary_insurance_is_not_split():
    tool = bill.calculate(BillFields(total_amount=350, franchise_level=300, insurance="supplementary"))
    assert not tool["ok"] and "supplementary_insurance_no_kvg_split" in tool["warnings"]


def test_cap_tells_child_and_multimed():
    assert bill.to_slots(BillFields(co_payment_cap=350))["age_group"] == "child"
    assert bill.to_slots(BillFields(co_payment_cap=400))["insurance_model"] == "Multimed"


def test_card_explains_the_payout_step_by_step():
    f = css_statement(franchise_level=300)
    lines = steps.card(f, bill.calculate(f), "de")["lines"]
    assert lines[0].startswith("Rechnung 1 (01.01.2022) über CHF 500: Franchise CHF 300 + Selbstbehalt 10 %")
    assert "Ihr Anteil CHF 320" in lines[0] and "Sie erhalten CHF 180 zurück" in lines[0]
    assert "Sie bezahlen der CSS CHF 20" in lines[1]
    assert lines[2] == "Auszahlung: CHF 180 − CHF 20 = CHF 160"


# ---------- step 5: read-back ----------

def test_readback_shows_a_suggestion_as_a_question():
    f = css_statement()
    s = readback.sentence(f, "de", {"franchise": 300}, "Warum nur 160?", None)
    assert "Franchise vermutlich CHF 300" in s and "Auszahlung an Sie CHF 160" in s and s.endswith("Stimmt das so?")
    keys = {x["key"]: x for x in readback.editable_fields(f, "de", {"franchise": 300})}
    assert keys["franchise_level"]["source"] == "suggested" and keys["total_amount"]["value"] == 700


def test_confirmed_edits_win_and_a_suggestion_needs_consent():
    f = css_statement()
    assert readback.apply_edits(f, {}, {"franchise": 300}, True).franchise_level == 300
    assert readback.apply_edits(f, {}, {"franchise": 300}, False).franchise_level is None
    assert readback.apply_edits(f, {"franchise_level": 500}, {"franchise": 300}, True).franchise_level == 500
    with pytest.raises(ValueError):
        readback.apply_edits(f, {"invoices": []}, None, True)


# ---------- step 10: Safety-out ----------

def answer(text: str, behaviour: str = "CALCULATE", citations: int = 1, fallback: bool = False) -> AnswerResult:
    return AnswerResult.model_validate({
        "behaviour": behaviour, "label": behaviour, "speech_text": text, "display_text": text,
        "citations": [{"n": 1, "title": "BAG", "url": "https://www.bag.admin.ch"}][:citations],
        "language": "de", "locale": "de-CH", "speech_locale_used": "de-CH", "fallback": fallback})


ALLOWED = {700.0, 300.0, 340.0, 360.0, 180.0, 20.0, 160.0, 320.0, 40.0, 400.0}
CALC = {"customer": 340}


def test_safety_out_passes_a_grounded_answer():
    v = safety_out.check(answer("Sie erhalten CHF 180 − CHF 20 = CHF 160. Die Abrechnung stimmt. [1]"),
                         allowed=ALLOWED, calculation=CALC, statement_totals=[160], statement_matches=True)
    assert v.ok, v.detail


@pytest.mark.parametrize(("text", "kw", "failed"), [
    ("Sie zahlen CHF 322, die Kasse CHF 378. [1]", {}, ["amounts", "result"]),
    ("Sie erhalten CHF 160. Die Abrechnung ist falsch. [1]", {"statement_matches": True}, ["verdict"]),
    ("Sie erhalten CHF 160. Die Abrechnung ist korrekt. [1]", {"statement_matches": False}, ["verdict"]),
    ("Hallo [NAME_BILL], Sie erhalten CHF 160. [1]", {}, ["privacy"]),
])
def test_safety_out_failures(text, kw, failed):
    v = safety_out.check(answer(text), allowed=ALLOWED, calculation=CALC, statement_totals=[160], **kw)
    assert v.failed == failed


def test_safety_out_needs_a_source():
    v = safety_out.check(answer("Sie erhalten CHF 160.", citations=0), allowed=ALLOWED, calculation=CALC,
                         statement_totals=[160])
    assert v.failed == ["sources"]


def test_safety_out_lets_templates_through():
    v = safety_out.check(answer("Bitte wählen Sie 144.", "HANDOVER", 0, True), allowed=set(), calculation=None,
                         statement_totals=[])
    assert v.ok


# ---------- the Brain ----------

class FakePrompts:
    def fallback(self, key, language):
        return {"display": f"[{key}] keine verlässliche Antwort", "speech": "keine verlässliche Antwort",
                "next_step": {"type": "advisor", "label": "CSS Beratung"}}


class FakeEngine:
    """Stands in for answer_engine.AnswerEngine: real memory store, scripted drafts, records the requests."""

    def __init__(self, drafts: list[str] | None = None, behaviour: str = "CALCULATE"):
        self.store = InMemoryStore()
        self.prompts = FakePrompts()
        self.requests: list[Any] = []
        self.drafts = drafts or ["Sie zahlen CHF 570, die Kasse CHF 630. [1]"]
        self.behaviour = behaviour

    def answer(self, request) -> AnswerResult:
        self.requests.append(request)
        if request.guard and request.guard.verdict != "PASS":
            return answer(f"template {request.guard.verdict}", "HANDOVER", 0, True)
        state = self.store.load(request.session_id)
        if self.behaviour == "CLARIFY" and "franchise" not in state.slots:
            return answer("Welche Franchise haben Sie?", "CLARIFY", 0)
        text = self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]
        return answer(text)


def test_question_states_only_known_facts():
    f = BillFields(document_type="invoice", total_amount=350, treatment_date="02.03.2026")
    q = question(f, bill.to_slots(f), "de", None)
    assert "CHF 350" in q and "Franchise ist" not in q and q.startswith("Ich habe meine Rechnung")


def test_question_carries_instruction_invoices_and_calculator():
    f = css_statement(franchise_level=300)
    lines = steps.card(f, bill.calculate(f), "de")["lines"]
    q = question(f, bill.to_slots(f), "de", None, "Warum nur 160?", lines)
    assert "Rechnung 1 (01.01.2022): CHF 500, davon erhalte ich CHF 180" in q
    assert "Der Rechner ergibt:" in q and q.endswith("Warum nur 160?")


def test_brain_seeds_slots_then_follow_up_clarifies():
    engine = FakeEngine(behaviour="CLARIFY")
    brain = Brain(engine)
    f = BillFields(document_type="invoice", total_amount=350)
    _, first = brain.explain(f, bill.to_slots(f), locale="gsw-BE", session_id="s1", check=None)
    assert first.behaviour == "CLARIFY" and engine.store.load("s1").slots == {"bill": 350}


# ---------- the orchestrator, steps 1-11, offline ----------

class FakeClient:
    def __init__(self, raw: dict):
        self.raw, self.seen = raw, ""

    def chat_json(self, messages, **kwargs):
        self.seen = messages[-1]["content"]
        return self.raw


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(orchestrator.ocr, "read_document", lambda *a, **k: OcrResult(OCR_TEXT, "fake", 1, 0.97))

    def fake_filter(req):
        return FilterResult(clean_text=req["text"], pii_found=False, categories=[], entities=[], llm_checked=False)

    monkeypatch.setattr(privacy, "filter_request", fake_filter)

    def fake_safety_in(text, language, **kw):
        verdict = "EMERGENCY" if "Brust" in text else "PASS"
        return safety_in.SafetyIn(text, [], GuardInfo(verdict=verdict), "fake", False)

    monkeypatch.setattr(safety_in, "check_instruction", fake_safety_in)


def run(raw: dict, drafts: list[str] | None = None, instruction: str | None = None):
    client, engine = FakeClient(raw), FakeEngine(drafts)
    orch = orchestrator.Orchestrator(client, Brain(engine))
    read = orch.read(b"%PDF", "bill.pdf", instruction=instruction)
    return orch, engine, client, read


def test_read_then_confirm(offline):
    orch, engine, client, read = run(GOOD, instruction="Wie viel muss ich zahlen?")
    assert "Anna" not in client.seen  # Apertus never sees the name
    assert read.readback.startswith("Zur Kontrolle: Behandlung 10.11.2026, Rechnungsbetrag CHF 1'200")
    assert not read.needs_confirmation and read.check["matches"]
    t = orch.confirm(read.scan_id)
    assert t.safety_in["verdict"] == "PASS" and t.safety_out == [{"ok": True, "failed": [], "detail": {}}]
    assert t.answer["behaviour"] == "CALCULATE" and t.steps["lines"][0].startswith("Rechnung CHF 1'200")
    assert engine.requests[0].text.endswith("Wie viel muss ich zahlen?")
    assert t.speech == {"text": t.answer["speech_text"], "locale": "de-CH"}


def test_a_corrected_field_is_used(offline):
    orch, engine, _, read = run({**GOOD, "franchise_level": None})
    assert read.needs_confirmation  # franchise missing
    t = orch.confirm(read.scan_id, edits={"franchise_level": 500})
    assert t.calculation["result"]["customer"] == 570


def test_safety_out_fails_twice_then_hands_over(offline):
    orch, _, _, read = run(GOOD, drafts=["Sie zahlen CHF 999. [1]", "Sie zahlen CHF 998. [1]"])
    t = orch.confirm(read.scan_id)
    assert [v["failed"] for v in t.safety_out] == [["amounts", "result"], ["amounts", "result"]]
    assert t.answer["behaviour"] == "HANDOVER" and t.answer["fallback"] and t.steps is None


def test_safety_out_second_draft_passes(offline):
    orch, _, _, read = run(GOOD, drafts=["Sie zahlen CHF 999. [1]", "Sie zahlen CHF 570. [1]"])
    t = orch.confirm(read.scan_id)
    assert [v["ok"] for v in t.safety_out] == [False, True] and t.answer["behaviour"] == "CALCULATE"


def test_guardrails_verdict_reaches_the_brain(offline):
    orch, engine, _, read = run(GOOD, instruction="Ich habe Schmerzen in der Brust")
    t = orch.confirm(read.scan_id)
    assert t.safety_in["verdict"] == "EMERGENCY" and engine.requests[0].guard.verdict == "EMERGENCY"
    assert t.answer["behaviour"] == "HANDOVER"


def test_invented_value_is_flagged_on_the_readback(offline):
    _, _, _, read = run({**GOOD, "total_amount": 1300})
    assert read.rejected_fields == ["total_amount"] and read.needs_confirmation


def test_unknown_scan_is_refused(offline):
    orch, _, _, _ = run(GOOD)
    with pytest.raises(KeyError):
        orch.confirm("nope")


# ---------- OCR layout ----------

def test_rows_keeps_table_rows_together():
    words = [Word("180.00", 0.9, 0.5, 0.401, 0.01), Word("Konsultation", 0.9, 0.1, 0.400, 0.01),
             Word("Total", 0.9, 0.1, 0.45, 0.01)]
    assert rows(words) == ["Konsultation 180.00", "Total"]
