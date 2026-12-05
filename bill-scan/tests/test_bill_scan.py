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
from bill_scan.brain import Brain, correction, question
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
    assert "Musterweg" not in text and "4000 Musterstadt" not in text
    assert "Total 1'200.00" in text and "Behandlung: 10.11.2026" in text
    assert found == ["ADDRESS", "ID_NUMBER", "NAME"]


def test_mask_payout_account_and_holder():
    text, found = privacy.mask_labels("CREDIT SUISSE, CHF1234567891234567891234, in the name of Muster Petra\n"
                                      "Dear Muster Petra\nTotal CHF 700.00")
    assert "1234567891234" not in text and "Petra" not in text and "CHF 700.00" in text
    assert found == ["IBAN", "NAME"]


PHOTO_OCR = """CSS Your direct contact
6002 Luzern Monday to Friday, 8 - 18 Uhr
144-44-123/001.50
Ms
Petra Muster-Meier
Musterstrasse 12
BENEFIT STATEMENT 1000 Lausanne
Client number of beneficiary: 144-44-123
Statement number: 1 234567 899
Billing date: 01.01.2022 Example
1 Petra Muster-Meier
Dr. med. Paul Musculus, Berne
01.01.2022 500.00 180.00 0.00
Total CHF 700.00 180.00 20.00
CREDIT SUISSE, 8001 ZUERICH, CH1234567891234567891234, in the name of Muster Petra"""


def test_mask_the_css_statement_without_labels():
    """docTR's text of samples/css_example_statement_photo.jpg: the recipient block has no label."""
    text, found = privacy.mask_labels(protect(PHOTO_OCR))
    for value in ("Petra", "Muster", "Musterstrasse", "Lausanne", "144-44-123", "234567", "Musculus",
                  "1234567891234567891234"):
        assert value not in text, value
    assert "01.01.2022 CHF 500.00 CHF 180.00 CHF 0.00" in text and "Billing date: 01.01.2022" in text
    assert found == ["ADDRESS", "IBAN", "ID_NUMBER", "NAME"]


def test_a_number_must_sit_next_to_its_label():
    text = "Konsultation CHF 500.00\nTotal CHF 500.00"
    fields, rejected = extract.ground({"total_amount": 500, "franchise_level": 500}, text)
    assert fields.total_amount == 500 and fields.franchise_level is None and rejected == ["franchise_level"]
    fields, _ = extract.ground({"franchise_level": 500}, text + "\nFranchise 2026: CHF 500.00 von CHF 500.00")
    assert fields.franchise_level == 500


def test_a_reading_that_does_not_add_up_is_not_used_to_judge_the_statement():
    f = css_statement(invoices=[Invoice(date="01.01.2022", amount=180, you_receive=0, you_pay=0),
                                Invoice(date="02.01.2022", amount=200, you_receive=0, you_pay=20)],
                      total_you_pay=160, net_you_pay=160)
    issues = extract.consistency(f)
    assert "invoice_rows_do_not_add_up_to_the_total" in issues and "you_pay_rows_do_not_add_up" in issues
    tool = bill.calculate(f)
    assert tool["suggestion"] is None and any(w.startswith("amounts_inconsistent") for w in tool["warnings"])
    assert "bitte prüfen Sie sie" in readback.sentence(f, "de", None, None, None)
    tool = bill.calculate(f.model_copy(update={"franchise_level": 300}))
    assert tool["check"]["reliable"] is False
    assert extract.consistency(css_statement()) == []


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


def test_a_classic_statement_is_not_an_overview():
    # live (synthetic v2): Apertus also put "your share" into "you pay"; that made the statement an overview and
    # dropped its printed split
    text = ("Leistung Betrag CHF Franchise CHF Selbstbehalt CHF Vergütung CHF\n"
            "Total 1'200.00 1'200.00 0.00 0.00\n"
            "Ihr Anteil in dieser Abrechnung: CHF 1'200.00 (vollständig Franchise)\n"
            "Vergütung durch Ihre Krankenversicherung: CHF 0.00")
    raw = {"total_amount": 1200, "customer_share_this_bill": 1200, "franchise_this_bill": 1200,
           "co_payment_this_bill": 0, "insurer_pays_this_bill": 0, "total_you_pay": 1200}
    fields, rejected = extract.ground(raw, protect(text))
    assert fields.customer_share_this_bill == 1200 and fields.insurer_pays_this_bill == 0
    assert fields.total_you_pay is None and rejected == ["total_you_pay"]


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
    assert "Ihr Anteil CHF 20, die Versicherung zahlt CHF 180" in lines[1]  # the insurer still pays most of it
    assert lines[2] == "Auszahlung: CHF 180 − CHF 20 = CHF 160"


# ---------- follow-up: "what if my franchise were ...?" ----------

def test_asked_franchise_needs_the_word_and_a_real_level():
    assert bill.asked_franchise("Und wenn meine Franchise 500 wäre?", 2022) == 500
    assert bill.asked_franchise("Et avec une franchise de 2500 ?", 2022) == 2500
    assert bill.asked_franchise("Warum bekomme ich nur 160?", 2022) is None  # no franchise word
    assert bill.asked_franchise("Franchise 180?", 2022) is None  # not a franchise level


def test_what_if_recomputes_the_confirmed_bill():
    g = bill.what_if(css_statement(franchise_level=300), 500)
    assert g.franchise_level == 500 and g.customer_share_this_bill is None
    # invoice 1 (you paid the doctor): all CHF 500 is franchise, nothing back; invoice 2: 10 % of 200 to pay
    assert [(i.you_receive, i.you_pay) for i in g.invoices] == [(0, 0), (0, 20)]
    assert (g.total_you_receive, g.total_you_pay, g.net_you_receive, g.net_you_pay) == (0, 20, None, 20)
    tool = bill.calculate(g)
    assert tool["result"]["customer"] == 520 and tool["check"]["matches"]
    lines = steps.card(g, tool, "de")["lines"]
    assert lines[0].endswith("Sie haben die Rechnung bezahlt, nichts zurück")
    assert lines[2] == "Sie bezahlen der CSS: CHF 20 − CHF 0 = CHF 20"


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


def test_safety_out_checks_a_clarify_that_calculates():
    wrong = answer("Mit Franchise 500 erhalten Sie CHF 180 zurück. [1]", behaviour="CLARIFY")
    v = safety_out.check(wrong, allowed=ALLOWED | {500.0, 520.0}, calculation={"customer": 520},
                         statement_totals=[20])
    assert v.failed == ["result"]
    ask = answer("Welche Franchise haben Sie?", behaviour="CLARIFY", citations=0)
    assert safety_out.check(ask, allowed=ALLOWED, calculation=CALC, statement_totals=[160]).ok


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
    # said, so the Brain's understand step does not read a share on the bill as already paid
    assert "Vor dieser Rechnung hatte ich dieses Jahr CHF 0 Franchise bezahlt." in q
    assert "Vor dieser Rechnung hatte ich dieses Jahr CHF 0 Selbstbehalt bezahlt." in q


def test_brain_seeds_slots_then_follow_up_clarifies():
    engine = FakeEngine(behaviour="CLARIFY")
    brain = Brain(engine)
    f = BillFields(document_type="invoice", total_amount=350)
    _, first = brain.explain(f, bill.to_slots(f), locale="gsw-BE", session_id="s1", check=None)
    assert first.behaviour == "CLARIFY" and engine.store.load("s1").slots == {"bill": 350}


# ---------- the orchestrator, steps 1-11, offline ----------

class FakeClient:
    """Apertus for Image-in (the scripted fields) and for Safety-out's facts check (scripted contradictions)."""

    def __init__(self, raw: dict, claims: list[dict] | None = None):
        self.raw, self.seen, self.facts_seen = raw, "", []
        self.claims = claims or []

    def chat_json(self, messages, **kwargs):
        if str(kwargs.get("system", "")).startswith("You read one answer"):
            self.facts_seen.append(messages[-1]["content"])
            return self.claims.pop(0) if self.claims else {}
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


def test_what_if_question_leads_with_the_result():
    from bill_scan.brain import with_calculation
    result = {"bill": 700, "customer": 520, "insurer": 180}
    q = with_calculation("Und mit Franchise 500?", ["Rechnung 1 ..."], "de", result, 500)
    assert q.startswith("Und mit Franchise 500? Für die ganze Abrechnung über CHF 700 mit Franchise CHF 500 (dieses "
                        "Jahr noch nichts bezahlt) ist mein Anteil CHF 520, die Versicherung zahlt CHF 180. "
                        "Der Rechner ergibt: Rechnung 1")


def test_a_second_try_is_told_what_to_fix():
    result = {"bill": 700, "customer": 520, "insurer": 180}
    text = correction(["roles", "result"], {"roles": [320.0]}, "de", result)
    assert text == ("Achtung: CHF 320 ist weder was die Versicherung übernimmt noch was ich zurückerhalte. "
                    "Das Ergebnis des Rechners für die ganze Abrechnung über CHF 700: mein Anteil CHF 520, "
                    "die Versicherung zahlt CHF 180.")


def test_safety_out_engine_headline_must_be_our_calculation():
    # live: the engine calculated invoice 1 alone (bill 500) and headlined it as the total
    text = "Sie zahlen CHF 500, die Krankenkasse übernimmt CHF 0. Sie zahlen CHF 20. [1]"
    kw = dict(allowed={500.0, 0.0, 20.0, 520.0, 180.0}, calculation={"customer": 520}, statement_totals=[20])
    one_invoice = {"bill": 500, "customer": 500, "insurer": 0}
    assert safety_out.check(answer(text), engine_calculation=one_invoice, **kw).failed == ["result"]
    assert safety_out.check(answer(text), **kw).ok  # without the engine's calculation, CHF 20 satisfied it


@pytest.mark.parametrize(("text", "swapped"), [
    # live Apertus drafts on the CSS example: CHF 320 is the person's share of invoice 1, not the insurer's
    ("Bei der ersten Rechnung über CHF 500 hat die CSS CHF 320 übernommen (Franchise CHF 300 + 10 % "
     "Selbstbehalt von CHF 200 = CHF 20).", [320]),
    ("Sie zahlen CHF 340, die Krankenkasse übernimmt CHF 360.", []),
    ("Bei der zweiten Rechnung von CHF 200 hat die CSS CHF 180 übernommen und Sie bezahlen der CSS CHF 20.", []),
    ("La CSS prend en charge CHF 20 de la facture.", [20]),
    # live French draft: CHF 340 is the person's share, not something they receive
    ("Le total reçu (CHF 180 + CHF 160) = CHF 340, ce qui correspond à ce qui est indiqué.", [340]),
    ("Die Auszahlung von CHF 160 ist also CHF 180 minus CHF 20.", []),
    ("- Vous avez payé CHF 0 → vous recevez CHF 180.", []),
    ("Sie erhalten CHF 320 zurück.", [320]),
    ("La caisse vous rembourse CHF 160 au total.", []),  # reimbursing is a payout, not what the insurer covers
])
def test_safety_out_roles(text, swapped):
    tool = bill.calculate(css_statement(franchise_level=300))
    assert safety_out.wrong_roles(text, safety_out.role_amounts(tool)) == swapped


def test_safety_out_roles_fail_the_answer():
    tool = bill.calculate(css_statement(franchise_level=300))
    v = safety_out.check(answer("Sie erhalten CHF 160. Die CSS hat CHF 320 übernommen. [1]"), allowed=ALLOWED,
                         calculation=CALC, statement_totals=[160], roles=safety_out.role_amounts(tool))
    assert v.failed == ["roles"] and v.detail["roles"] == [320]


# ---------- follow-ups on the confirmed bill, offline ----------

def test_the_franchise_answer_completes_the_bill(offline):
    orch, engine, _, read = run({**GOOD, "franchise_level": None}, instruction="Warum zahle ich so viel?",
                                drafts=["Welche Franchise haben Sie? [1]",
                                        "Sie zahlen CHF 570, die Kasse CHF 630. [1]"])
    first = orch.confirm(read.scan_id)
    assert not first.calculation.get("ok")
    t = orch.turn(read.session_id, "Meine Franchise ist 500 Franken.")
    assert not t.calculation["what_if"] and t.calculation["result"]["customer"] == 570
    assert t.calculation["check"]["matches"] and t.safety_out[-1]["ok"]
    # the Brain explains the completed bill for the user's first question
    assert "Meine Franchise ist CHF 500" in engine.requests[-1].text
    assert engine.requests[-1].text.endswith("Warum zahle ich so viel?")


def test_a_what_if_does_not_change_the_confirmed_bill(offline):
    orch, engine, _, read = run(GOOD, drafts=["Sie zahlen CHF 570, die Kasse CHF 630. [1]",
                                              "Sie zahlen CHF 390, die Kasse CHF 810. [1]"])
    orch.confirm(read.scan_id)
    t = orch.turn(read.session_id, "Und mit einer Franchise von 300?")
    assert t.calculation["what_if"] and t.calculation["result"]["customer"] == 390 and t.safety_out[-1]["ok"]
    assert engine.store.load(read.session_id).slots["franchise"] == 500  # back to the confirmed bill


@pytest.mark.parametrize(("text", "asks"), [
    ("Welche Franchise haben Sie gewählt?", True),
    ("Wie hoch ist Ihre Franchise genau (CHF 300, CHF 500 …)?", True),
    ("Nennen Sie mir bitte die Franchise, die Sie gewählt haben.", True),
    ("Quelle est votre franchise ?", True),
    ("Haben Sie dieses Jahr bereits etwas an die Franchise bezahlt?", False),
    ("Die Franchise ist der Betrag, den Sie zuerst selbst zahlen.", False),
])
def test_safety_out_sees_a_question_for_the_franchise(text, asks):
    assert safety_out.asks_franchise(text) is asks


def test_the_bill_turn_must_state_its_result():
    kw = dict(allowed=ALLOWED | {0.0}, calculation=CALC, statement_totals=[160])
    off_topic = answer("Sie haben dieses Jahr CHF 0 an Franchise bezahlt. [1]", behaviour="ANSWER")
    assert safety_out.check(off_topic, **kw).ok  # a general follow-up need not
    assert safety_out.check(off_topic, require_result=True, **kw).failed == ["result"]
    ask = answer("Welche Franchise haben Sie? Sie erhalten CHF 160. [1]", behaviour="CLARIFY")
    assert safety_out.check(ask, known_franchise=300, **kw).failed == ["asks_known"]



def test_safety_out_facts_check_asks_again_then_passes(offline):
    orch, engine, client, read = run(GOOD, drafts=["Sie zahlen CHF 570, die Kasse CHF 630. Die Kasse hat nichts "
                                                   "bezahlt. [1]", "Sie zahlen CHF 570, die Kasse CHF 630. [1]"])
    client.claims = [{"franchise_charged": "no"}]
    t = orch.confirm(read.scan_id)
    assert [v["failed"] for v in t.safety_out] == [["facts"], []] and t.answer["behaviour"] == "CALCULATE"
    assert "Die Kasse hat nichts bezahlt" in client.facts_seen[0]  # the extractor sees the answer only
    assert ("Das stimmt nicht mit der Berechnung überein: Die Franchise wird hier sehr wohl belastet: CHF 500 "
            "meines Anteils sind Franchise"
            in engine.requests[-1].text)


def test_safety_out_facts_check_unavailable_keeps_the_checked_answer(offline, monkeypatch):
    orch, _, _, read = run(GOOD)
    monkeypatch.setattr(safety_out, "extract_claims", lambda *a, **k: None)
    t = orch.confirm(read.scan_id)
    assert t.safety_out == [{"ok": True, "failed": [], "detail": {"facts": "unchecked"}}]



def _css_truth(franchise: float = 300, what_if: float | None = None):
    f = css_statement(franchise_level=franchise)
    g = bill.what_if(f, what_if) if what_if else f
    return safety_out.truth_for(bill.calculate(g), g, bool(what_if))


@pytest.mark.parametrize(("claims", "wrong"), [
    ({"franchise_charged": "yes", "statement_correct": "yes"}, []),
    ({"franchise_charged": "unsaid", "statement_correct": "no"},
     ["statement_correct: the answer says no, right is yes"]),
    ({"franchise_charged": "no"}, ["franchise_charged: the answer says no, right is yes"]),
    ({}, []),
])
def test_claims_are_compared_with_the_calculator(claims, wrong):
    assert safety_out.wrong_claims(claims, _css_truth()) == wrong


def test_claims_of_a_what_if():
    # live: "CHF 2'500 Franchise sind höher als die Rechnung, also fällt keine Franchise-Anrechnung an"
    truth = _css_truth(what_if=2500)
    assert safety_out.wrong_claims({"franchise_charged": "no"}, truth) == [
        "franchise_charged: the answer says no, right is yes"]
    assert "statement_correct" not in truth  # a what-if does not judge the statement


def test_safety_out_both_invoices_paid_directly():
    # live: "Die CSS hat beide Rechnungen direkt beglichen" -- the person paid invoice 1
    tool = bill.calculate(css_statement(franchise_level=300))
    assert safety_out.paid_by_person(tool) == [True, False]
    text = "Die CSS hat beide Rechnungen direkt beglichen. Sie erhalten CHF 160. [1]"
    v = safety_out.check(answer(text), allowed=ALLOWED, calculation=CALC, statement_totals=[160],
                         paid_by=safety_out.paid_by_person(tool))
    assert v.failed == ["roles"] and v.detail["paid_directly"] == "the person paid invoice 1"
    ok = "Die CSS hat die zweite Rechnung direkt bezahlt. Sie erhalten CHF 160. [1]"
    assert safety_out.check(answer(ok), allowed=ALLOWED, calculation=CALC, statement_totals=[160],
                            paid_by=safety_out.paid_by_person(tool)).ok


def test_the_retry_hint_for_invoices_paid_directly():
    from bill_scan.brain import correction
    assert correction(["roles"], {"paid_directly": "the person paid invoice 1"}, "de", None).startswith(
        "Nicht alle Rechnungen hat die CSS direkt bezahlt")


def test_a_matching_overview_is_told_invoice_by_invoice_in_one_voice():
    f = css_statement(franchise_level=300)
    tool = bill.calculate(f)
    q = question(f, bill.to_slots(f), "de", tool["check"], "Warum nur 160?", steps.card(f, tool, "de")["lines"],
                 tool["invoices"])
    assert ("Rechnung 1 (01.01.2022) über CHF 500 habe ich selbst bezahlt. Mein Anteil daran ist CHF 320 (Franchise "
            "CHF 300 + Selbstbehalt CHF 20), die Versicherung übernimmt CHF 180; ich erhalte CHF 180 zurück.") in q
    assert "Rechnung 2 (02.01.2022) über CHF 200 hat die CSS direkt bezahlt." in q
    assert "→" not in q and "Auszahlung: CHF 180 − CHF 20 = CHF 160" in q  # the card's invoice lines are not repeated
    f = css_statement(franchise_level=1000)  # differs: the statement's own figures and the difference instead
    tool = bill.calculate(f)
    q = question(f, bill.to_slots(f), "de", tool["check"], None, steps.card(f, tool, "de")["lines"], tool["invoices"])
    assert "davon erhalte ich CHF 180" in q and "passt also nicht zu dieser Franchise" in q


# ---------- the API ----------

def test_api_speak_is_per_request_and_text_is_required(offline, monkeypatch):
    from fastapi.testclient import TestClient

    from bill_scan import api

    orch, _, _, read = run(GOOD)
    spoken = []
    monkeypatch.setattr(orchestrator.services, "speak", lambda text, locale: spoken.append(text) or b"mp3")
    monkeypatch.setattr(api, "orchestrator", lambda: orch)
    client = TestClient(api.app)
    r = client.post("/v1/bill-scan/confirm", json={"scan_id": read.scan_id, "speak": True})
    assert r.status_code == 200 and r.json()["speech"]["audio_mp3_base64"] and len(spoken) == 1
    assert orch.speak is False  # a request does not switch speech on for the next one
    r = client.post("/v1/bill-scan/turn", json={"session_id": read.session_id, "text": "Danke!"})
    assert r.status_code == 200 and "audio_mp3_base64" not in r.json()["speech"] and len(spoken) == 1
    assert client.post("/v1/bill-scan/turn", json={"session_id": read.session_id, "text": "   "}).status_code == 422
    assert client.post("/v1/bill-scan/confirm", json={"scan_id": "nope"}).status_code == 404
    bad = client.post("/v1/bill-scan/confirm", json={"scan_id": read.scan_id, "edits": {"invoices": []}})
    assert bad.status_code == 422


def test_the_bill_turn_must_state_the_net_of_a_right_statement():
    kw = dict(allowed=ALLOWED | {0.0}, calculation=CALC, statement_totals=[160], require_result=True)
    share_only = answer("Ihr Anteil ist CHF 340, die Versicherung zahlt CHF 360. [1]")
    assert safety_out.check(share_only, **kw).ok  # without a net (a what-if, a statement that is wrong)
    v = safety_out.check(share_only, net={"receive": 160}, **kw)
    assert v.failed == ["net"] and v.detail["net"] == {"receive": 160}
    assert safety_out.check(answer("Ihr Anteil ist CHF 340, Sie erhalten CHF 160. [1]"), net={"receive": 160}, **kw).ok
    hint = correction(["net"], {"net": {"receive": 160}}, "de", None)
    assert hint == "Sag auch, was ich unter dem Strich zurückerhalte: CHF 160."


def test_a_bill_left_unexplained_is_explained_on_the_next_question(offline):
    orch, engine, _, read = run(GOOD, instruction="Ich habe Schmerzen in der Brust")
    first = orch.confirm(read.scan_id)
    assert first.answer["behaviour"] == "HANDOVER"
    t = orch.turn(read.session_id, "Danke. Wie viel muss ich zahlen?")
    assert not t.calculation["what_if"] and t.calculation["result"]["customer"] == 570 and t.safety_out[-1]["ok"]
    assert engine.requests[-1].text.startswith("Ich habe meine Leistungsabrechnung")  # the bill's facts, in full
    assert engine.requests[-1].text.endswith("Danke. Wie viel muss ich zahlen?")
    later = orch.turn(read.session_id, "Was ist eine Franchise?")
    assert later.calculation == {}  # explained once: now a plain follow-up
    assert engine.requests[-1].text == "Was ist eine Franchise?"


def test_question_states_the_franchise_rule_when_it_is_charged():
    f = css_statement(franchise_level=300)
    q = question(f, bill.to_slots(f), "fr", None, result=bill.calculate(f)["result"])
    assert "Dont CHF 300 de franchise: la franchise, je la paie moi-même jusqu'à ce qu'elle soit atteinte" in q
