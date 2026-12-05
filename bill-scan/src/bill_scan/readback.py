"""Step 5: "Did I read your bill correctly?" (editable), the image counterpart of Speech-in's read-back.

The screen shows the fields the bot will work with, each editable, plus one sentence that reads the
important ones back. The user confirms or corrects them before anything is calculated or explained. A
franchise the calculator could only infer is shown as a question, never used silently.
"""

from __future__ import annotations

from typing import Any

from .extract import BillFields, consistency

# field -> label per language. Only these are shown for editing; the rest stay as read.
LABELS: dict[str, dict[str, str]] = {
    "total_amount": {"de": "Rechnungsbetrag", "fr": "Montant de la facture", "it": "Importo della fattura",
                     "en": "Invoice amount"},
    "franchise_level": {"de": "Franchise", "fr": "Franchise", "it": "Franchigia", "en": "Deductible"},
    "treatment_date": {"de": "Behandlung", "fr": "Traitement", "it": "Trattamento", "en": "Treatment"},
    "invoice_date": {"de": "Datum", "fr": "Date", "it": "Data", "en": "Date"},
    "customer_share_this_bill": {"de": "Ihr Anteil", "fr": "Votre participation", "it": "La sua partecipazione",
                                 "en": "Your share"},
    "total_you_receive": {"de": "Sie erhalten", "fr": "Vous recevez", "it": "Lei riceve", "en": "You receive"},
    "total_you_pay": {"de": "Sie bezahlen", "fr": "Vous payez", "it": "Lei paga", "en": "You pay"},
    "net_you_receive": {"de": "Auszahlung an Sie", "fr": "Versement à vous", "it": "Versamento a Lei",
                        "en": "Paid out to you"},
    "net_you_pay": {"de": "Von Ihnen zu bezahlen", "fr": "À payer par vous", "it": "Da pagare da Lei",
                    "en": "To be paid by you"},
    "franchise_used_year": {"de": "Franchise dieses Jahr bezahlt", "fr": "Franchise payée cette année",
                            "it": "Franchigia pagata quest'anno", "en": "Deductible paid this year"},
}
EDITABLE = tuple(LABELS)

_T = {
    "de": {"intro": "Zur Kontrolle:", "q": "Stimmt das so?", "guess": "vermutlich {x} (aus den Beträgen berechnet)",
           "missing": "nicht auf dem Dokument", "ask": "Ihre Frage:", "differs": "Achtung: Die Beträge der "
           "Abrechnung passen nicht zu unserer Berechnung."},
    "fr": {"intro": "Pour vérifier:", "q": "Est-ce correct?",
           "guess": "probablement {x} (calculé à partir des montants)",
           "missing": "pas sur le document", "ask": "Votre question:", "differs": "Attention: les montants du "
           "décompte ne correspondent pas à notre calcul."},
    "it": {"intro": "Per controllo:", "q": "È corretto?", "guess": "probabilmente {x} (calcolato dagli importi)",
           "missing": "non sul documento", "ask": "La sua domanda:", "differs": "Attenzione: gli importi del "
           "conteggio non corrispondono al nostro calcolo."},
    "en": {"intro": "To check:", "q": "Is that right?", "guess": "probably {x} (worked out from the amounts)",
           "missing": "not on the document", "ask": "Your question:", "differs": "Note: the statement's amounts "
           "do not match our calculation."},
}


def chf(x: float) -> str:
    s = f"{x:,.2f}".replace(",", "'")
    return "CHF " + (s[:-3] if s.endswith(".00") else s)


def editable_fields(f: BillFields, language: str, suggestion: dict[str, Any] | None) -> list[dict[str, Any]]:
    out = []
    for key in EDITABLE:
        value = f.bill_total() if key == "total_amount" else getattr(f, key)
        source = "document"
        if key == "franchise_level" and value is None and suggestion:
            value, source = suggestion["franchise"], "suggested"
        if value is None and key not in ("total_amount", "franchise_level"):
            continue  # optional fields absent from the document are not shown
        out.append({"key": key, "label": LABELS[key][language], "value": value,
                    "source": source if value is not None else "missing"})
    return out


def sentence(f: BillFields, language: str, suggestion: dict[str, Any] | None, instruction: str | None,
             check: dict[str, Any] | None) -> str:
    t, lab = _T[language], {k: v[language] for k, v in LABELS.items()}
    parts = [t["intro"]]
    if f.treatment_date or f.invoice_date:
        parts.append(f"{lab['treatment_date' if f.treatment_date else 'invoice_date']} "
                     f"{f.treatment_date or f.invoice_date},")
    total = f.bill_total()
    parts.append(f"{lab['total_amount']} {chf(total) if total is not None else t['missing']},")
    if f.franchise_level is not None:
        parts.append(f"{lab['franchise_level']} {chf(f.franchise_level)},")
    elif suggestion:
        parts.append(f"{lab['franchise_level']} {t['guess'].format(x=chf(suggestion['franchise']))},")
    else:
        parts.append(f"{lab['franchise_level']} {t['missing']},")
    for key in ("customer_share_this_bill", "net_you_receive", "net_you_pay"):
        if getattr(f, key) is not None:
            parts.append(f"{lab[key]} {chf(getattr(f, key))},")
    text = " ".join(parts).rstrip(",") + "."
    if instruction:
        text += f" {t['ask']} «{instruction}»."
    if consistency(f):  # our reading does not add up: ask to check it, do not judge the statement
        text += " " + _CHECK_AMOUNTS[language]
    elif check and not check["matches"]:
        text += " " + t["differs"]
    return f"{text} {t['q']}"


_CHECK_AMOUNTS = {
    "de": "Die gelesenen Beträge ergeben zusammen nicht das Total: bitte prüfen Sie sie.",
    "fr": "Les montants lus ne donnent pas le total: veuillez les vérifier.",
    "it": "Gli importi letti non danno il totale: per favore li controlli.",
    "en": "The amounts read do not add up to the total: please check them.",
}


def apply_edits(f: BillFields, edits: dict[str, Any], suggestion: dict[str, Any] | None,
                accept_suggestion: bool) -> BillFields:
    """The confirmed fields: the user's corrections win; a suggestion counts only if confirmed."""
    data = f.model_dump()
    if accept_suggestion and suggestion and f.franchise_level is None:
        data["franchise_level"] = suggestion["franchise"]
    for key, value in edits.items():
        if key not in EDITABLE:
            raise ValueError(f"not an editable field: {key}")
        data[key] = value
    if "total_amount" in edits:
        data["invoices"] = []  # the corrected total replaces the rows it was summed from
    return BillFields.model_validate(data)
