"""Safety-out (step 10): check the Brain's draft against the sources, the calculator and the rules.

Deterministic checks first, then one model check. The answer-engine has already run its own checks (numbers
against its sources,
forbidden phrases, facts) and one repair round; these are the bill-specific ones on top:

- amounts:  every CHF amount in the answer is on the confirmed bill, in the calculator's result, a KVG
            parameter (cost_sharing.yaml) or the user's own words. A made-up amount fails.
- result:   a calculation states the calculator's result (what the person bears, or the payout), and the
            engine's own calculation, which its first sentence states, is the same as ours.
- sources:  an explanation or calculation cites at least one source.
- asks_known: the answer does not ask for the franchise the user confirmed on the read-back.
- facts:    only for a bill (or what-if) with a calculation, and only once the checks above pass:
            Apertus writes down two things the answer says in words, from the answer alone: whether the
            franchise is charged on the bill, and whether the statement is called correct. Code compares them
            with the calculator ("the franchise of CHF 2'500 is higher than the bill, so none is charged"
            fails). Figures and who paid whom are not extracted: in tests the model misread them more often
            than the Brain got them wrong; the checks above cover them in code. The figures
            are already guaranteed by the checks above, so if this check cannot run, the answer stands and
            the verdict says "facts unchecked".
- roles:    where the answer says the insurer covers an amount ("die CSS übernimmt CHF 180"), that amount is
            the insurer's (the calculator's) or an invoice's; where it says the person receives an amount, it is
            a payout figure of the statement. The person's share in either role fails. "Both invoices
            were paid directly" fails when the person paid one of them.
- privacy:  no masked placeholder ([NAME_1], [ID_NUMBER_BILL]) is read out or shown.

The orchestrator asks the Brain once more if a check fails. If it fails twice, the answer is replaced by
"I can't answer this reliably" and the advisor contact (archi-pt2, steps 10-11).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from answer_engine.models import AnswerResult
from answer_engine.textutil import numbers, values_in
from apertus_client import ApertusClient, ApertusError

_PLACEHOLDER = re.compile(r"\[[A-Z]+(?:_[A-Z]+)*_(?:\d+|BILL)\]")
NEEDS_SOURCE = ("ANSWER", "CALCULATE", "GUIDE")
# the answer judges the statement: "ist falsch / stimmt nicht" vs "ist korrekt / stimmt"
_WRONG = re.compile(r"\b(falsch|fehlerhaft|stimmt\s+nicht|nicht\s+korrekt|nicht\s+richtig|incorrecte?s?|erron[ée]e?s?|"
                    r"faux|fausse|errat[oa]|sbagliat[oa]|non\s+[èe]\s+corrett[oa]|wrong|incorrect|not\s+correct)\b",
                    re.IGNORECASE)
_RIGHT = re.compile(r"\b(korrekt|richtig|stimmt|correcte?s?|exacte?s?|corrett[oa]|giust[oa]|correct|right)\b",
                    re.IGNORECASE)


# a clause in which the insurer covers something: "die CSS hat CHF 180 übernommen", "la CSS prend en charge"
_INSURER = re.compile(r"\b(CSS|Kasse|Krankenkasse|Versicherung|Versicherer|caisse|assurance|assureur|cassa|"
                      r"assicurazione|assicuratore|insurer|insurance)\b", re.IGNORECASE)
# (reimbursing is the person receiving: "la caisse vous rembourse CHF 160" is checked as a payout)
_COVERS = re.compile(r"\b(übernimmt|übernommen|übernehmen|prend\s+en\s+charge|pris\s+en\s+charge|si\s+fa\s+carico|"
                     r"copre|coperto|covers|covered)\b", re.IGNORECASE)
# a clause in which the person receives money: "Sie erhalten CHF 180 zurück", "le total reçu"
_RECEIVES = re.compile(r"\b(erhalten|erhalte|erhält|zurückerhalten|zurückbekommen|bekommen|ausbezahlt|ausgezahlt|"
                       r"überwiesen|erstattet|zurückerstattet|vergütet|Auszahlung|Rückerstattung|reçois|recevez|"
                       r"reçoit|reçue?s?|recevoir|versée?s?|verse|versement|rembourse|remboursée?s?|remboursement|"
                       r"ricevo|riceve|ricevuto|ricevere|rimborsa|rimborsato|rimborso|versato|versamento|"
                       r"receive[sd]?|get\s+back|paid\s+out|payout|refund(?:ed)?|reimburse[sd]?)\b", re.IGNORECASE)
_CLAUSE = re.compile(r"[.;:,!?–—→]\s|\n|\s(?:und|aber|et|mais|e|ma|and|but)\s")
_PARENS = re.compile(r"\([^)]*\)")


def wrong_roles(text: str, roles: dict[str, set[float]]) -> list[float]:
    """Amounts in the wrong role: what the answer says the insurer covers that is not the insurer's (nor an
    invoice's), and what it says the person receives that is not a payout figure (the person's share is not)."""
    wrong: set[float] = set()
    for clause in _CLAUSE.split(_PARENS.sub(" ", text)):
        amounts = {n.value for n in numbers(clause) if n.kind == "amount" and n.value}
        if roles.get("insurer") and _INSURER.search(clause) and _COVERS.search(clause):
            wrong |= amounts - roles["insurer"]
        elif roles.get("receive") and _RECEIVES.search(clause):
            wrong |= amounts - roles["receive"]
    return sorted(wrong)


# the answer asks for the franchise level ("Welche Franchise haben Sie?", "nennen Sie mir Ihre Franchise")
_ASKS_FRANCHISE = re.compile(
    r"(welche|wie\s+hoch\s+ist|nennen\s+Sie|sagen\s+Sie|quelle|indiquez|quale|indichi|which|what\s+is\s+your|"
    r"tell\s+me)[^.?!]{0,60}\b(franchise|franchigia|deductible)\b[^.!]*?(\?|gewählt|choisie|scelto|chose)",
    re.IGNORECASE)


def asks_franchise(text: str) -> bool:
    """The answer asks the person which franchise they have."""
    return bool(_ASKS_FRANCHISE.search(text))


@dataclass
class Verdict:
    ok: bool
    failed: list[str] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "failed": self.failed, "detail": self.detail}


def allowed_amounts(*, fields: dict[str, Any], calculation: dict[str, Any] | None, slots: dict[str, Any],
                    params: dict[str, Any], user_texts: list[str]) -> set[float]:
    allowed = values_in(fields) | values_in(calculation or {}) | values_in(slots) | values_in(params)
    for text in user_texts:
        allowed |= {n.value for n in numbers(text)}
    return allowed


def role_amounts(tool: dict[str, Any]) -> dict[str, set[float]]:
    """Which amounts may stand in which role. insurer: the calculator's insurer amounts and the invoices' own
    amounts ("of the CHF 500 bill ..."). receive (statements with "You receive / You pay"): each invoice's refund
    and payment, their totals and the net, and the invoice amounts. Empty (no check) without a calculation."""
    result = tool.get("result")
    if not result:
        return {}
    rows = tool.get("invoices") or []
    bills = {round(result["bill"], 2)} | {round(r["amount"], 2) for r in rows}
    roles = {"insurer": bills | {round(result["insurer"], 2)} | {round(r["insurer"], 2) for r in rows}}
    if any(r.get("you_receive") is not None or r.get("you_pay") is not None for r in rows):
        receive = round(sum(r.get("you_receive") or 0 for r in rows), 2)
        pay = round(sum(r.get("you_pay") or 0 for r in rows), 2)
        roles["receive"] = (bills | {receive, pay, abs(round(receive - pay, 2))}
                            | {round(r[k] or 0, 2) for r in rows for k in ("you_receive", "you_pay")})
    return roles


CLAIMS_PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "claims.md"
log = logging.getLogger("bill_scan")
# only what is plain in words and no figure check covers: the figures are checked deterministically above
_WORD_CLAIMS = ("franchise_charged", "statement_correct")


def extract_claims(client: ApertusClient, answer_text: str, *, model: str | None = None) -> dict[str, Any] | None:
    """What the answer says about the bill, read by Apertus from the answer alone (it never sees the facts).
    None if it could not be read."""
    try:
        raw = client.chat_json(
            [{"role": "user", "content": f"Answer:\n<<<\n{answer_text}\n>>>\nAnswer with the JSON object only."}],
            system=CLAIMS_PROMPT.read_text(encoding="utf-8"), model=model, temperature=0.0, max_tokens=300)
    except ApertusError as exc:
        log.warning("facts check unavailable (%s): the answer stands on the deterministic checks", type(exc).__name__)
        return None
    return raw if isinstance(raw, dict) else None


def truth_for(tool: dict[str, Any], basis: Any = None, what_if: bool = False) -> dict[str, str]:
    """What is true in words, from the calculator: is the franchise charged on this bill, does the statement
    match (not for a what-if, nor for a reading that does not add up)."""
    result = tool["result"]
    truth = {"franchise_charged": "yes" if result["franchise_part"] > 0 else "no"}
    check = tool.get("check")
    if check is not None and check.get("reliable", True) and not what_if:
        truth["statement_correct"] = "yes" if check["matches"] else "no"
    return truth


def wrong_claims(claims: dict[str, Any], truth: dict[str, str]) -> list[str]:
    """Each claim of the answer that differs from the truth, as "<claim>: the answer says X, right is Y"."""
    wrong = []
    for key in _WORD_CLAIMS:
        said, right = str(claims.get(key) or "").lower(), truth.get(key)
        if right and said in ("yes", "no") and said != right:
            wrong.append(f"{key}: the answer says {said}, right is {right}")
    return wrong


# "die CSS hat beide Rechnungen direkt bezahlt": every invoice paid directly by the insurer
_ALL_DIRECT = re.compile(
    r"\b(beide|alle|die\s+beiden|both|all|les\s+deux|toutes\s+les|entrambe|tutte\s+le)\s+(?:\w+\s+)?"
    r"(Rechnungen|invoices|bills|factures|fatture)\b[^.;]{0,60}\b(direkt|directly|directement|direttamente)\b",
    re.IGNORECASE)


def paid_by_person(tool: dict[str, Any]) -> list[bool]:
    """Per invoice of an overview: did the person pay the provider (refund) rather than the insurer?"""
    return [(r.get("you_receive") or 0) > 0 or not (r.get("you_pay") or 0) > 0
            for r in tool.get("invoices") or [] if r.get("you_receive") is not None or r.get("you_pay") is not None]


def says_all_paid_directly(text: str) -> bool:
    return bool(_ALL_DIRECT.search(text))


def check(answer: AnswerResult, *, allowed: set[float], calculation: dict[str, Any] | None,
          statement_totals: list[float], statement_matches: bool | None = None,
          roles: dict[str, set[float]] | None = None, engine_calculation: dict[str, Any] | None = None,
          require_result: bool = False, known_franchise: float | None = None,
          paid_by: list[bool] | None = None, net: dict[str, float] | None = None) -> Verdict:
    text = f"{answer.display_text}\n{answer.speech_text}"
    failed: list[str] = []
    detail: dict[str, Any] = {}

    leaked = sorted(set(_PLACEHOLDER.findall(text)))
    if leaked:
        failed.append("privacy")
        detail["privacy"] = leaked
    if answer.fallback or answer.behaviour == "HANDOVER":
        return Verdict(not failed, failed, detail)  # a safe template: no figures to check

    found = numbers(text)
    unknown = sorted({n.value for n in found if n.kind == "amount" and n.value not in allowed})
    if unknown:
        failed.append("amounts")
        detail["amounts"] = unknown
    # a clarifying question has no result to state; but a "CLARIFY" that calculates (it happens) is checked
    calculates = require_result or answer.behaviour == "CALCULATE" or (answer.behaviour == "CLARIFY"
                                                                       and any(n.kind == "amount" for n in found))
    if calculates and calculation:
        said = {n.value for n in numbers(answer.display_text)}
        expected = {round(calculation["customer"], 2), *statement_totals}
        if not said & expected:
            failed.append("result")
            detail["result"] = sorted(expected)
        # the engine's headline ("Sie zahlen X") is its own calculation: it must be ours (not one invoice's)
        elif engine_calculation and abs(engine_calculation["customer"] - calculation["customer"]) > 0.05:
            failed.append("result")
            detail["result"] = sorted(expected)
            detail["engine_calculation"] = {k: engine_calculation[k] for k in ("bill", "customer", "insurer")}
    # the bill's own answer gives the bottom line of a statement that is right ("why only 160?"), not only the share
    if net and calculates and not any(abs(n.value - v) < 0.01 for n in found for v in net.values()):
        failed.append("net")
        detail["net"] = net
    if roles:
        swapped = wrong_roles(answer.display_text, roles)
        if swapped:
            failed.append("roles")
            detail["roles"] = swapped
    if paid_by and any(paid_by) and says_all_paid_directly(text):
        failed.append("roles")
        detail["paid_directly"] = "the person paid invoice " + ", ".join(str(n) for n, p in enumerate(paid_by, 1) if p)
    if known_franchise is not None and asks_franchise(text):
        failed.append("asks_known")
        detail["asks_known"] = {"franchise": known_franchise}
    if answer.behaviour in NEEDS_SOURCE and not answer.citations:
        failed.append("sources")
    if statement_matches is not None:
        says_wrong = bool(_WRONG.search(text))
        says_right = bool(_RIGHT.search(text)) and not says_wrong
        if (statement_matches and says_wrong) or (not statement_matches and says_right):
            failed.append("verdict")
            detail["verdict"] = "the answer contradicts the calculator's check of the statement"
            detail["statement_matches"] = statement_matches
    return Verdict(not failed, failed, detail)
