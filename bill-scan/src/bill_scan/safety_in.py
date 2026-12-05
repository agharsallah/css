"""Safety-in (steps 6-7): the same two modules as for a spoken question, on the user's instruction.

1. privacy-filter masks personal data in the instruction ("ich bin Lea Brunner, meine AHV ist ...").
2. guardrails gives the verdict (PASS, EMERGENCY, PII_HANDOVER, MEDICAL_REFER, REFUSE, ...): rules in code,
   then Apertus, fail closed. A non-PASS verdict is passed to the Brain, which answers with its safe template.

The bill itself is not sent to the guardrails: it always holds identifiers (its rules would hand over every
bill) and medical words that are not a question. It has its own privacy step in Image-in. It is only checked
for instructions hidden in the document (prompt injection): those are reported, and the document stays data.
"""

from __future__ import annotations

from dataclasses import dataclass

from answer_engine.models import GuardInfo
from guardrails.rules import injection_suspected
from guardrails.service import check
from privacy_filter.anonymize import filter_request


@dataclass
class SafetyIn:
    clean_text: str
    pii_categories: list[str]
    guard: GuardInfo
    rule: str | None
    llm_checked: bool


def check_instruction(text: str, language: str, *, history: list[str] | None = None,
                      trace_id: str | None = None, bill_shown: bool = True) -> SafetyIn:
    """bill_shown: the user showed and confirmed a bill, so questions about it are in scope for the guardrails
    (their context "bill_shown"); a request for their file or contract is still handed over."""
    masked = filter_request({"text": text, "language": language, "trace_id": trace_id})
    verdict = check({"clean_text": masked.clean_text, "categories": masked.categories, "language": language,
                     "history": history or [], "trace_id": trace_id,
                     "context": "bill_shown" if bill_shown else None})
    guard = GuardInfo(verdict=verdict.verdict, injection_suspected=verdict.injection_suspected,
                      emergency_number=verdict.emergency_number, emergency_kind=verdict.emergency_kind)
    return SafetyIn(masked.clean_text, list(masked.categories), guard, verdict.rule,
                    masked.llm_checked and verdict.llm_checked)


def document_injection(clean_text: str) -> bool:
    return injection_suspected(clean_text)
