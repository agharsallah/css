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
        "whatif": ("Für die ganze Abrechnung über {b} mit Franchise {f} (dieses Jahr noch nichts bezahlt) ist "
                   "mein Anteil {c}, die Versicherung zahlt {i}."),
        "fix_roles": "Achtung: {x} ist weder was die Versicherung übernimmt noch was ich zurückerhalte.",
        "fix_net": "Sag auch, was ich unter dem Strich {x}.",
        "owe_receive": "zurückerhalte: {x}", "owe_pay": "der CSS bezahle: {x}",
        "fix_result": "Das Ergebnis des Rechners für die ganze Abrechnung über {b}: mein Anteil {c}, "
                      "die Versicherung zahlt {i}.",
        "fix_amounts": "Bitte nur Beträge aus der Abrechnung und dem Rechner verwenden, nicht {x}.",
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
        "match": ("Der Rechner bestätigt die Abrechnung: mit meiner Franchise von {f} ist mein Anteil an allen "
                  "Rechnungen zusammen {c}, genau wie auf der Abrechnung. Die Abrechnung ist korrekt."),
        "mismatch": ("Achtung: Mit meiner Franchise von {f} ergibt der Rechner für mich {c}, die Abrechnung aber "
                     "{s}. Die Abrechnung passt also nicht zu dieser Franchise."),
        "fix_verdict_wrong": "Die Abrechnung passt nicht zur Berechnung des Rechners: nicht als korrekt bezeichnen.",
        "fix_verdict_right": "Der Rechner bestätigt die Abrechnung: nicht als falsch bezeichnen.",
        "fix_known": "Meine Franchise ist {f}, das ist bestätigt: nicht danach fragen.",
        "f_rule": ("Davon sind {x} Franchise: "
                   "die Franchise bezahle ich selbst, bis sie erreicht ist; erst danach zahlt die Versicherung mit."),
        "fix_facts": "Das stimmt nicht mit der Berechnung überein: {x}.",
        "fact_charged": "Die Franchise wird hier sehr wohl belastet: {x} meines Anteils sind Franchise",
        "fact_free": "Auf diesen Rechnungen wird keine Franchise belastet",
        "fix_direct": "Nicht alle Rechnungen hat die CSS direkt bezahlt: wer was bezahlt hat, steht im Rechner.",
    },
    "fr": {
        "intro": "J'ai photographié mon {kind}.",
        "statement": "décompte de prestations",
        "invoice": "facture",
        "calc": "Le calculateur donne:",
        "whatif": ("Pour tout le décompte de {b} avec une franchise de {f} (rien payé cette année) ma part est "
                   "{c}, l'assurance paie {i}."),
        "fix_roles": "Attention: {x} n'est ni ce que l'assurance prend en charge ni ce que je reçois.",
        "fix_net": "Dites aussi ce qu'au final {x}.",
        "owe_receive": "je reçois: {x}", "owe_pay": "je paie à la CSS: {x}",
        "fix_result": "Le résultat du calculateur pour tout le décompte de {b}: ma part {c}, l'assurance paie {i}.",
        "fix_amounts": "Utilisez seulement les montants du décompte et du calculateur, pas {x}.",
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
        "match": ("Le calculateur confirme le décompte: avec ma franchise de {f}, ma part de toutes les factures "
                  "ensemble est de {c}, comme sur le décompte. Le décompte est correct."),
        "mismatch": ("Attention: avec ma franchise de {f}, le calculateur donne {c} pour moi, le décompte "
                     "{s}. Le décompte ne correspond donc pas à cette franchise."),
        "fix_verdict_wrong": "Le décompte ne correspond pas au calcul: ne pas le dire correct.",
        "fix_verdict_right": "Le calculateur confirme le décompte: ne pas le dire faux.",
        "fix_known": "Ma franchise est de {f}, c'est confirmé: ne pas la demander.",
        "f_rule": ("Dont {x} de franchise: "
                   "la franchise, je la paie moi-même jusqu'à ce qu'elle soit atteinte; "
                   "ensuite seulement l'assurance participe."),
        "fix_facts": "Ceci ne correspond pas au calcul: {x}.",
        "fact_charged": "La franchise s'applique bel et bien ici: {x} de ma part sont de la franchise",
        "fact_free": "Aucune franchise n'est déduite sur ces factures",
        "fix_direct": "La CSS n'a pas payé toutes les factures directement: qui a payé quoi est dans le calcul.",
    },
    "it": {
        "intro": "Ho fotografato il mio {kind}.",
        "statement": "conteggio delle prestazioni",
        "invoice": "fattura",
        "calc": "Il calcolatore dà:",
        "whatif": ("Per tutto il conteggio di {b} con una franchigia di {f} (niente pagato quest'anno) la mia "
                   "parte è {c}, l'assicurazione paga {i}."),
        "fix_roles": "Attenzione: {x} non è né ciò che paga l'assicurazione né ciò che ricevo.",
        "fix_net": "Dica anche cosa alla fine {x}.",
        "owe_receive": "ricevo: {x}", "owe_pay": "pago alla CSS: {x}",
        "fix_result": "Il risultato del calcolatore per tutto il conteggio di {b}: la mia parte {c}, "
                      "l'assicurazione paga {i}.",
        "fix_amounts": "Usi solo gli importi del conteggio e del calcolatore, non {x}.",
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
        "match": ("Il calcolatore conferma il conteggio: con la mia franchigia di {f}, la mia parte di tutte le "
                  "fatture insieme è {c}, come sul conteggio. Il conteggio è corretto."),
        "mismatch": ("Attenzione: con la mia franchigia di {f} il calcolatore dà {c} per me, il conteggio "
                     "{s}. Il conteggio non corrisponde quindi a questa franchigia."),
        "fix_verdict_wrong": "Il conteggio non corrisponde al calcolo: non dirlo corretto.",
        "fix_verdict_right": "Il calcolatore conferma il conteggio: non dirlo sbagliato.",
        "fix_known": "La mia franchigia è {f}, è confermata: non chiederla.",
        "f_rule": ("Di cui {x} di franchigia: "
                   "la franchigia la pago io finché non è raggiunta; solo dopo paga anche l'assicurazione."),
        "fix_facts": "Questo non corrisponde al calcolo: {x}.",
        "fact_charged": "La franchigia si applica eccome: {x} della mia parte sono franchigia",
        "fact_free": "Su queste fatture non viene dedotta alcuna franchigia",
        "fix_direct": "La CSS non ha pagato direttamente tutte le fatture: chi ha pagato cosa è nel calcolo.",
    },
    "en": {
        "intro": "I took a photo of my {kind}.",
        "statement": "benefits statement",
        "invoice": "bill",
        "calc": "The calculator gives:",
        "whatif": ("For the whole statement of {b} with a franchise of {f} (nothing paid this year) my share is "
                   "{c}, the insurer pays {i}."),
        "fix_roles": "Careful: {x} is neither what the insurer covers nor what I receive.",
        "fix_net": "Also say what in the end {x}.",
        "owe_receive": "I get back: {x}", "owe_pay": "I pay CSS: {x}",
        "fix_result": "The calculator's result for the whole statement of {b}: my share {c}, the insurer pays {i}.",
        "fix_amounts": "Use only amounts from the statement and the calculator, not {x}.",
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
        "match": ("The calculator confirms the statement: with my franchise of {f}, my share of all the invoices "
                  "together is {c}, as on the statement. The statement is correct."),
        "mismatch": ("Careful: with my franchise of {f} the calculator gives {c} for me, the statement {s}. "
                     "So the statement does not fit this franchise."),
        "fix_verdict_wrong": "The statement does not match the calculation: do not call it correct.",
        "fix_verdict_right": "The calculator confirms the statement: do not call it wrong.",
        "fix_known": "My franchise is {f}, that is confirmed: do not ask for it.",
        "f_rule": ("Of this, {x} is franchise: "
                   "I pay the franchise myself until it is reached; only then does the insurer pay too."),
        "fix_facts": "This does not match the calculation: {x}.",
        "fact_charged": "The franchise IS charged here: {x} of my share is franchise",
        "fact_free": "No franchise is charged on these invoices",
        "fix_direct": "CSS did not pay every invoice directly: who paid what is in the calculation.",
    },
}


# one invoice of a "You receive / You pay" overview that matches the calculator, told in full in the user's
# words: who paid it, the share and its split, what the insurer covers, what comes back or is owed
_INV = {
    "de": {"paid": ("Rechnung {d} über {a} habe ich selbst bezahlt. Mein Anteil daran ist {s} ({split}), "
                    "die Versicherung übernimmt {i}; ich erhalte {r} zurück."),
           "nothing": ("Rechnung {d} über {a} habe ich selbst bezahlt. Mein Anteil daran ist der ganze Betrag "
                       "({split}), die Versicherung übernimmt nichts; ich erhalte nichts zurück."),
           "direct": ("Rechnung {d} über {a} hat die CSS direkt bezahlt. Mein Anteil daran ist {s} ({split}), "
                      "die Versicherung übernimmt {i}; meinen Anteil von {p} bezahle ich der CSS."),
           "f": "Franchise {x}", "f_done": "Franchise schon erreicht", "c": "Selbstbehalt {x}"},
    "fr": {"paid": ("La facture {d} de {a}, je l'ai payée moi-même. Ma part est de {s} ({split}), l'assurance "
                    "prend en charge {i}; je reçois {r}."),
           "nothing": ("La facture {d} de {a}, je l'ai payée moi-même. Ma part est le montant entier ({split}), "
                       "l'assurance ne prend rien en charge; je ne reçois rien."),
           "direct": ("La facture {d} de {a}, la CSS l'a payée directement. Ma part est de {s} ({split}), "
                      "l'assurance prend en charge {i}; je paie ma part de {p} à la CSS."),
           "f": "franchise {x}", "f_done": "franchise déjà atteinte", "c": "quote-part {x}"},
    "it": {"paid": ("La fattura {d} di {a} l'ho pagata io. La mia parte è {s} ({split}), l'assicurazione "
                    "assume {i}; ricevo {r}."),
           "nothing": ("La fattura {d} di {a} l'ho pagata io. La mia parte è l'intero importo ({split}), "
                       "l'assicurazione non assume nulla; non ricevo nulla."),
           "direct": ("La fattura {d} di {a} l'ha pagata direttamente la CSS. La mia parte è {s} ({split}), "
                      "l'assicurazione assume {i}; pago la mia parte di {p} alla CSS."),
           "f": "franchigia {x}", "f_done": "franchigia già raggiunta", "c": "aliquota {x}"},
    "en": {"paid": ("I paid invoice {d} of {a} myself. My share of it is {s} ({split}), the insurer covers {i}; "
                    "I get {r} back."),
           "nothing": ("I paid invoice {d} of {a} myself. My share of it is the whole amount ({split}), the "
                       "insurer covers nothing; I get nothing back."),
           "direct": ("CSS paid invoice {d} of {a} directly. My share of it is {s} ({split}), the insurer covers "
                      "{i}; I pay my share of {p} to CSS."),
           "f": "deductible {x}", "f_done": "deductible already reached", "c": "co-payment {x}"},
}


def invoice_sentence(row: dict[str, Any], language: str) -> str | None:
    """The full story of one invoice row (bill.per_invoice), or None if the statement does not say who paid."""
    t = _INV.get(language, _INV["de"])
    receive, pay = row.get("you_receive"), row.get("you_pay")
    if receive is None and pay is None:
        return None
    parts = [t["f"].format(x=_chf(row["franchise_part"])) if row["franchise_part"] else t["f_done"]]
    if row["co_payment"]:
        parts.append(t["c"].format(x=_chf(row["co_payment"])))
    split = (" + " if row["franchise_part"] else ", ").join(parts)
    kind = "paid" if (receive or 0) > 0 else "direct" if (pay or 0) > 0 else "nothing"
    return t[kind].format(d=row["invoice"], a=_chf(row["amount"]), s=_chf(row["calculator"]), split=split,
                          i=_chf(row["insurer"]), r=_chf(receive or 0), p=_chf(pay or 0))


def language_of(locale: str) -> str:
    code = locales.resolve(locale) or "de-CH"
    lang = locales.get(code).language
    return lang if lang in _T else "de"


def with_calculation(text: str, lines: list[str], language: str, result: dict[str, Any] | None = None,
                     franchise: float | None = None) -> str:
    """A follow-up with the calculator's breakdown for it, so the Brain explains it instead of redoing it.
    The overall result comes first: the model then has nothing left to compute from the lines' amounts."""
    t = _T[language]
    calc = t["calc"] + " " + " ".join(line.rstrip(".") + "." for line in lines)
    total = (t["whatif"].format(b=_chf(result["bill"]), f=_chf(franchise), c=_chf(result["customer"]),
                                i=_chf(result["insurer"]))
             if result and franchise is not None else "")
    return " ".join(x for x in (text.strip(), total, calc) if x)


def correction(failed: list[str], detail: dict[str, Any], language: str,
               result: dict[str, Any] | None, franchise: float | None = None) -> str:
    """What to fix, for the second try after Safety-out rejected a draft (the reason, never the rejected text)."""
    t = _T[language]
    out = []
    if detail.get("roles"):
        out.append(t["fix_roles"].format(x=", ".join(_chf(x) for x in detail["roles"])))
    if detail.get("paid_directly"):
        out.append(t["fix_direct"])
    if "result" in failed and result:
        out.append(t["fix_result"].format(b=_chf(result["bill"]), c=_chf(result["customer"]),
                                          i=_chf(result["insurer"])))
    if "net" in failed:
        out.append(t["fix_net"].format(x="; ".join(t["owe_" + k].format(x=_chf(v)) for k, v in detail["net"].items())))
    if "facts" in failed:  # the calculator's fact in words, not the extractor's label
        said = []
        for claim in detail["facts"]:
            if claim.startswith("franchise_charged") and result:
                said.append(t["fact_charged"].format(x=_chf(result["franchise_part"])) if result["franchise_part"] > 0
                            else t["fact_free"])
            elif claim.startswith("statement_correct"):
                out.append(t["fix_verdict_right" if claim.endswith("yes") else "fix_verdict_wrong"])
        if said:
            out.append(t["fix_facts"].format(x="; ".join(said)))
    if "asks_known" in failed and franchise is not None:
        out.append(t["fix_known"].format(f=_chf(franchise)))
    if "verdict" in failed:
        out.append(t["fix_verdict_right" if detail.get("statement_matches") else "fix_verdict_wrong"])
    if "amounts" in failed:
        out.append(t["fix_amounts"].format(x=", ".join(_chf(x) for x in detail["amounts"])))
    return " ".join(out)


def question(
    f: BillFields,
    slots: dict[str, Any],
    language: str,
    check: dict[str, Any] | None,
    instruction: str | None = None,
    calc_lines: list[str] | None = None,
    rows: list[dict[str, Any]] | None = None,
    result: dict[str, Any] | None = None,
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
    # what was paid before this bill, CHF 0 unless the bill says otherwise (the calculator's assumption). Said
    # explicitly: else the engine's understand step reads a share on the bill ("Franchise CHF 300", "CHF 340")
    # as already paid, and its own calculation of the bill no longer matches ours
    if "franchise" in slots:
        parts.append(t["f_before"].format(x=_chf(slots.get("franchise_already_paid", 0))))
        parts.append(t["c_before"].format(x=_chf(slots.get("co_payment_already_paid", 0))))
    else:
        if "franchise_already_paid" in slots:
            parts.append(t["f_before"].format(x=_chf(slots["franchise_already_paid"])))
        if "co_payment_already_paid" in slots:
            parts.append(t["c_before"].format(x=_chf(slots["co_payment_already_paid"])))
    if "hospital_days" in slots:
        parts.append(t["inpatient"].format(x=slots["hospital_days"]))
    # where the statement matches the calculator, each invoice is told in full in one voice (no card needed)
    told = [invoice_sentence(r, language) for r in rows or []] if check and check["matches"] else []
    if told and all(told):
        parts += told
        calc_lines = [line for line in calc_lines or [] if "→" not in line]  # the card's payout and cap lines
    for n, i in enumerate(f.invoices if not (told and all(told)) else [], 1):  # no names: providers are masked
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
    if result and result.get("franchise_part", 0) > 0:  # Apertus read the franchise as a threshold, in French
        parts.append(t["f_rule"].format(x=_chf(result["franchise_part"])))
    if check and check.get("reliable", True):  # the statement check as a fact, either way, before the question
        row = next((r for r in check["rows"] if r["item"] == "customer"), None)
        if row and "franchise" in slots:
            parts.append(t["match" if check["matches"] else "mismatch"].format(
                f=_chf(slots["franchise"]), c=_chf(row["calculator"]), s=_chf(row["statement"])))
    parts.append(instruction.strip() if instruction and instruction.strip() else t["question"])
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
        rows: list[dict[str, Any]] | None = None,
        result: dict[str, Any] | None = None,
    ) -> tuple[str, AnswerResult]:
        self.seed(session_id, slots)
        text = question(f, slots, language_of(locale), check, instruction, calc_lines, rows, result)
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
