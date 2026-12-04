"""The calculation card: the split step by step, written by code from the calculator's numbers.

Shown on screen next to the Brain's answer and its source cards (archi-pt2 step 11). The Brain explains in
words; this card states the arithmetic, so a wrong sentence of the model cannot change a figure the user sees.
"""

from __future__ import annotations

from typing import Any

from .extract import BillFields
from .readback import chf

_T = {
    "de": {"inv": "Rechnung {d} über {a}:", "f": "Franchise {x}", "f_done": "Franchise bereits erreicht",
           "c": "Selbstbehalt {r} % von {b} = {x}", "share": "Ihr Anteil {x}",
           "receive": "Sie erhalten {x} zurück", "pay": "Sie bezahlen der CSS {x}",
           "direct": "die CSS hat die Rechnung direkt bezahlt", "you_paid": "Sie haben die Rechnung bezahlt",
           "net": "Auszahlung: {r} − {p} = {x}", "bill": "Rechnung {a}:", "insurer": "die Versicherung zahlt {x}",
           "cap": "Selbstbehalt-Maximum {x} pro Jahr: noch nicht erreicht",
           "cap_hit": "Selbstbehalt-Maximum {x} erreicht",
           "title": "So setzt sich der Betrag zusammen"},
    "fr": {"inv": "Facture {d} de {a}:", "f": "franchise {x}", "f_done": "franchise déjà atteinte",
           "c": "quote-part {r} % de {b} = {x}", "share": "votre part {x}",
           "receive": "vous recevez {x}", "pay": "vous payez {x} à la CSS",
           "direct": "la CSS a payé la facture directement", "you_paid": "vous avez payé la facture",
           "net": "versement: {r} − {p} = {x}", "bill": "Facture {a}:", "insurer": "l'assurance paie {x}",
           "cap": "quote-part maximale {x} par an: pas encore atteinte", "cap_hit": "quote-part maximale {x} atteinte",
           "title": "Comment le montant se compose"},
    "it": {"inv": "Fattura {d} di {a}:", "f": "franchigia {x}", "f_done": "franchigia già raggiunta",
           "c": "aliquota {r} % di {b} = {x}", "share": "la sua parte {x}",
           "receive": "Lei riceve {x}", "pay": "Lei paga {x} alla CSS",
           "direct": "la CSS ha pagato la fattura direttamente", "you_paid": "Lei ha pagato la fattura",
           "net": "versamento: {r} − {p} = {x}", "bill": "Fattura {a}:", "insurer": "l'assicurazione paga {x}",
           "cap": "aliquota massima {x} all'anno: non ancora raggiunta", "cap_hit": "aliquota massima {x} raggiunta",
           "title": "Come si compone l'importo"},
    "en": {"inv": "Invoice {d} of {a}:", "f": "deductible {x}", "f_done": "deductible already reached",
           "c": "co-payment {r} % of {b} = {x}", "share": "your share {x}",
           "receive": "you receive {x}", "pay": "you pay CSS {x}",
           "direct": "CSS paid the invoice directly", "you_paid": "you paid the invoice",
           "net": "payout: {r} − {p} = {x}", "bill": "Bill {a}:", "insurer": "the insurer pays {x}",
           "cap": "co-payment maximum {x} a year: not reached yet", "cap_hit": "co-payment maximum {x} reached",
           "title": "How the amount is made up"},
}


def _split(t: dict[str, str], amount: float, franchise_part: float, co_payment: float, rate: float) -> list[str]:
    parts = [t["f"].format(x=chf(franchise_part)) if franchise_part else t["f_done"]]
    rest = round(amount - franchise_part, 2)
    if rest > 0:
        parts.append(t["c"].format(r=round(rate * 100), b=chf(rest), x=chf(co_payment)))
    return parts


def card(f: BillFields, tool: dict[str, Any], language: str) -> dict[str, Any] | None:
    result = tool.get("result")
    if not tool.get("ok") or not result:
        return None
    t = _T.get(language, _T["de"])
    lines: list[str] = []
    rows = tool.get("invoices") or []
    if rows:
        for r in rows:
            parts = _split(t, r["amount"], r["franchise_part"], r["co_payment"], result["co_payment_rate"])
            parts.append(t["share"].format(x=chf(r["calculator"])))
            if r.get("you_receive"):
                parts.append(f"{t['you_paid']}, {t['receive'].format(x=chf(r['you_receive']))}")
            elif r.get("you_pay"):
                parts.append(f"{t['direct']}, {t['pay'].format(x=chf(r['you_pay']))}")
            lines.append(f"{t['inv'].format(d=r['invoice'], a=chf(r['amount']))} " + " + ".join(parts[:2])
                         + " → " + "; ".join(parts[2:]))
        receive, pay = f.total_you_receive or 0, f.total_you_pay or 0
        net = f.net_you_receive if f.net_you_receive is not None else round(receive - pay, 2)
        if receive or pay:
            lines.append(t["net"].format(r=chf(receive), p=chf(pay), x=chf(net)))
    else:
        parts = _split(t, result["bill"], result["franchise_part"], result["co_payment"], result["co_payment_rate"])
        lines.append(f"{t['bill'].format(a=chf(result['bill']))} " + " + ".join(parts)
                     + f" → {t['share'].format(x=chf(result['customer']))}; "
                     + t["insurer"].format(x=chf(result["insurer"])))
    cap = result["co_payment_cap"]
    lines.append((t["cap_hit"] if result.get("co_payment_cap_reached") else t["cap"]).format(x=chf(cap)))
    return {"title": t["title"], "lines": lines, "source": "calculator (answer-engine/config/cost_sharing.yaml)"}
