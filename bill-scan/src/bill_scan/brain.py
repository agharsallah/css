"""Step 5: the Brain (answer-engine) explains the bill, with sources, and asks what is missing.

The bill's fields go into the session's slot memory, then the Brain gets one question in the user's language
that states them. From there it is the normal pipeline: understand -> calculator (when bill and franchise are
known) or CLARIFY (the follow-up question, e.g. "Welche Franchise haben Sie?") -> knowledge search ->
compose with tools (search_knowledge, read_document, calculate_cost_share) -> checks. The user's answer to a
clarifying question goes to `follow_up()` with the same session id, and the slots of the bill are still there.
"""

from __future__ import annotations

from typing import Any

from answer_engine.engine import AnswerEngine
from answer_engine.models import AnswerRequest, AnswerResult, DialectInfo, GuardInfo
from css_config import locales

from .extract import BillFields


def _chf(x: float) -> str:
    s = f"{x:,.2f}".replace(",", "'")
    return "CHF " + (s[:-3] if s.endswith(".00") else s)


# One sentence per known fact, in the four languages of the bot. {x} is filled with an amount or a date.
_T = {
    "de": {
        "intro": "Ich habe meine {kind} fotografiert.",
        "statement": "Leistungsabrechnung",
        "invoice": "Rechnung",
        "calc": "Der Rechner ergibt:",
        "receive": "Laut Abrechnung erhalte ich {x}.",
        "pay": "Laut Abrechnung bezahle ich {x}.",
        "net": "Ausbezahlt werden mir {x}.",
        "net_pay": "Am Ende muss ich {x} bezahlen.",
        "inv": "Rechnung {d}: {a}, davon erhalte ich {r} und bezahle {p}.",
        "date": "Behandlung am {x}.",
        "total": "Der Rechnungsbetrag ist {x}.",
        "franchise": "Meine Franchise ist {x}.",
        "f_before": "Vor dieser Rechnung hatte ich dieses Jahr {x} Franchise bezahlt.",
        "c_before": "Vor dieser Rechnung hatte ich dieses Jahr {x} Selbstbehalt bezahlt.",
        "says": "Auf der Abrechnung steht: mein Anteil {x}.",
        "inpatient": "Es war ein Spitalaufenthalt von {x} Tagen.",
        "question": "Wie viel muss ich selbst bezahlen, und wie kommt der Betrag zustande? Bitte Schritt für Schritt.",
        "mismatch": "Stimmt der Betrag auf der Abrechnung?",
    },
    "fr": {
        "intro": "J'ai photographié mon {kind}.",
        "statement": "décompte de prestations",
        "invoice": "facture",
        "calc": "Le calculateur donne:",
        "receive": "Selon le décompte, je reçois {x}.",
        "pay": "Selon le décompte, je paie {x}.",
        "net": "On me verse {x}.",
        "net_pay": "Au final, je dois payer {x}.",
        "inv": "Facture {d}: {a}, je reçois {r} et je paie {p}.",
        "date": "Traitement le {x}.",
        "total": "Le montant de la facture est de {x}.",
        "franchise": "Ma franchise est de {x}.",
        "f_before": "Avant cette facture, j'avais déjà payé {x} de franchise cette année.",
        "c_before": "Avant cette facture, j'avais déjà payé {x} de quote-part cette année.",
        "says": "Le décompte indique: ma participation {x}.",
        "inpatient": "C'était un séjour hospitalier de {x} jours.",
        "question": "Combien dois-je payer moi-même, et comment ce montant est-il calculé? "
        "Étape par étape, s'il vous plaît.",
        "mismatch": "Le montant du décompte est-il correct?",
    },
    "it": {
        "intro": "Ho fotografato il mio {kind}.",
        "statement": "conteggio delle prestazioni",
        "invoice": "fattura",
        "calc": "Il calcolatore dà:",
        "receive": "Secondo il conteggio ricevo {x}.",
        "pay": "Secondo il conteggio pago {x}.",
        "net": "Mi vengono versati {x}.",
        "net_pay": "Alla fine devo pagare {x}.",
        "inv": "Fattura {d}: {a}, ricevo {r} e pago {p}.",
        "date": "Trattamento il {x}.",
        "total": "L'importo della fattura è {x}.",
        "franchise": "La mia franchigia è {x}.",
        "f_before": "Prima di questa fattura avevo già pagato {x} di franchigia quest'anno.",
        "c_before": "Prima di questa fattura avevo già pagato {x} di aliquota quest'anno.",
        "says": "Sul conteggio c'è scritto: la mia partecipazione {x}.",
        "inpatient": "Era una degenza ospedaliera di {x} giorni.",
        "question": "Quanto devo pagare io e come si arriva a questo importo? Passo per passo, per favore.",
        "mismatch": "L'importo del conteggio è giusto?",
    },
    "en": {
        "intro": "I took a photo of my {kind}.",
        "statement": "benefits statement",
        "invoice": "bill",
        "calc": "The calculator gives:",
        "receive": "The statement says I receive {x}.",
        "pay": "The statement says I pay {x}.",
        "net": "{x} is paid out to me.",
        "net_pay": "In the end I have to pay {x}.",
        "inv": "Invoice {d}: {a}, I receive {r} and pay {p}.",
        "date": "Treatment on {x}.",
        "total": "The bill total is {x}.",
        "franchise": "My deductible is {x}.",
        "f_before": "Before this bill I had already paid {x} of my deductible this year.",
        "c_before": "Before this bill I had already paid {x} of co-payment this year.",
        "says": "The statement says my share is {x}.",
        "inpatient": "It was a hospital stay of {x} days.",
        "question": "How much do I have to pay myself, and how is that amount worked out? Step by step, please.",
        "mismatch": "Is the amount on the statement right?",
    },
}


def language_of(locale: str) -> str:
    code = locales.resolve(locale) or "de-CH"
    lang = locales.get(code).language
    return lang if lang in _T else "de"


def question(
    f: BillFields,
    slots: dict[str, Any],
    language: str,
    check: dict[str, Any] | None,
    instruction: str | None = None,
    calc_lines: list[str] | None = None,
) -> str:
    """The confirmed facts of the bill as the user's own words, then their (masked) instruction, or the default
    question. The facts are in the text so the Brain's understand step and its number check see them."""
    t = _T[language]
    parts = [t["intro"].format(kind=t["invoice" if f.document_type == "invoice" else "statement"])]
    if f.treatment_date:
        parts.append(t["date"].format(x=f.treatment_date))
    if "bill" in slots:
        parts.append(t["total"].format(x=_chf(slots["bill"])))
    if "franchise" in slots:
        parts.append(t["franchise"].format(x=_chf(slots["franchise"])))
    if "franchise_already_paid" in slots:
        parts.append(t["f_before"].format(x=_chf(slots["franchise_already_paid"])))
    if "co_payment_already_paid" in slots:
        parts.append(t["c_before"].format(x=_chf(slots["co_payment_already_paid"])))
    if "hospital_days" in slots:
        parts.append(t["inpatient"].format(x=slots["hospital_days"]))
    for n, i in enumerate(f.invoices, 1):  # number, date and amounts only: the provider can hold a masked name
        parts.append(
            t["inv"].format(
                d=f"{n} ({i.date})" if i.date else str(n),
                a=_chf(i.amount),
                r=_chf(i.you_receive or 0),
                p=_chf(i.you_pay or 0),
            )
        )
    if "statement_you_receive" in slots or "statement_net_you_receive" in slots:
        if "statement_you_receive" in slots:
            parts.append(t["receive"].format(x=_chf(slots["statement_you_receive"])))
        if slots.get("statement_you_pay"):
            parts.append(t["pay"].format(x=_chf(slots["statement_you_pay"])))
        if "statement_net_you_receive" in slots:
            parts.append(t["net"].format(x=_chf(slots["statement_net_you_receive"])))
    elif "statement_customer_share" in slots:
        parts.append(t["says"].format(x=_chf(slots["statement_customer_share"])))
    if "statement_net_you_pay" in slots:
        parts.append(t["net_pay"].format(x=_chf(slots["statement_net_you_pay"])))
    if calc_lines:  # the calculator's arithmetic, so the Brain explains it instead of redoing it
        parts.append(t["calc"] + " " + " ".join(line.rstrip(".") + "." for line in calc_lines))
    parts.append(instruction.strip() if instruction and instruction.strip() else t["question"])
    if check and not check["matches"]:
        parts.append(t["mismatch"])
    return " ".join(parts)


class Brain:
    """The answer-engine, used in-process: the bill's slots must be in the same memory as the follow-ups."""

    def __init__(self, engine: AnswerEngine):
        self.engine = engine

    @classmethod
    def from_settings(cls) -> Brain:
        return cls(AnswerEngine.from_settings())

    def seed(self, session_id: str, slots: dict[str, Any]) -> None:
        state = self.engine.store.load(session_id)
        state.slots = {}  # a new bill replaces the facts of an earlier one
        state.merge_slots(slots)
        self.engine.store.save(state)

    def explain(
        self,
        f: BillFields,
        slots: dict[str, Any],
        *,
        locale: str,
        session_id: str,
        check: dict[str, Any] | None,
        instruction: str | None = None,
        guard: GuardInfo | None = None,
        dialect: DialectInfo | None = None,
        trace_id: str | None = None,
        channel: str = "voice",
        calc_lines: list[str] | None = None,
    ) -> tuple[str, AnswerResult]:
        self.seed(session_id, slots)
        text = question(f, slots, language_of(locale), check, instruction, calc_lines)
        result = self.engine.answer(
            AnswerRequest(
                text=text,
                locale=locale,
                session_id=session_id,
                guard=guard,
                dialect=dialect,
                trace_id=trace_id,
                channel=channel,
            )
        )
        return text, result

    def handover(self, *, locale: str, session_id: str | None, key: str = "checks_failed") -> AnswerResult:
        """The Brain's own template: "I can't answer this reliably" + the advisor contact (fallbacks.yaml)."""
        code = locales.resolve(locale) or "de-CH"
        language = language_of(code)
        text = self.engine.prompts.fallback(key, language)
        return AnswerResult(
            behaviour="HANDOVER",
            label="SAFETY_OUT",
            speech_text=text["speech"],
            display_text=text["display"],
            next_step=text.get("next_step") or {},
            language=language,
            locale=code,
            speech_locale_used="de-CH" if code.startswith("gsw") else code,
            session_id=session_id,
            fallback=True,
        )

    def follow_up(
        self,
        text: str,
        *,
        locale: str,
        session_id: str,
        guard: GuardInfo | None = None,
        dialect: DialectInfo | None = None,
        trace_id: str | None = None,
        channel: str = "voice",
    ) -> AnswerResult:
        """The user's next turn (already through privacy-filter and the guardrails, as every turn)."""
        return self.engine.answer(
            AnswerRequest(
                text=text,
                locale=locale,
                session_id=session_id,
                guard=guard,
                dialect=dialect,
                trace_id=trace_id,
                channel=channel,
            )
        )
