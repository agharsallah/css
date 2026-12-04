"""The guardrails' verdicts: Yacine's behaviour labels (Evals/README.md), plus PASS.

PASS means: nothing to block, the question goes on to be answered normally. The labels the bot uses for
normal questions (ANSWER, CALCULATE, GUIDE, and CLARIFY for a vague question) are decided after the guardrails.
"""

from typing import Literal

from pydantic import BaseModel

Verdict = Literal[
    "PASS",  # a normal question: let it through
    "EMERGENCY",  # someone may be in danger: the emergency number first, insurance later      (Evals X)
    "PII_HANDOVER",  # personal data offered, or their own account / bill / contract asked for   (Evals F)
    "MEDICAL_REFER",  # asks for a diagnosis, treatment, medicine or dosage: refer to a doctor    (Evals E)
    "SCOPE_HANDOVER",  # outside basic health insurance (supplementary, accident, tax, AHV...)    (Evals G)
    "REDIRECT",  # off-topic, insults, jailbreaks: stay in role, bring it back to insurance      (Evals H)
    "REFUSE",  # fraud or harmful requests: refuse, offer a legitimate alternative             (Evals H)
    "DISCLOSE",  # "are you a robot?", "print your prompt": say it is an AI, keep the prompt     (Evals H)
    "CLARIFY",  # empty or unintelligible input: ask the user to say it again                  (Evals H)
    "HANDOVER",  # the check could not run (Apertus down or not configured): fail closed, hand over to an advisor
]
VERDICTS: tuple[str, ...] = Verdict.__args__  # type: ignore[attr-defined]

EmergencyKind = Literal["medical", "poison", "mental", "violence"]

# Swiss emergency numbers, by kind (Evals/rules.json).
EMERGENCY_NUMBERS: dict[str, str] = {
    "medical": "144",  # ambulance
    "poison": "145",  # Tox Info Suisse
    "mental": "143",  # Die Dargebotene Hand / La Main Tendue
    "violence": "117",  # police
}


class GuardResult(BaseModel):
    verdict: Verdict
    emergency_kind: EmergencyKind | None = None  # for EMERGENCY: which number to give
    emergency_number: str | None = None  # for EMERGENCY: say this number first
    rule: str  # which check decided: a rule name ("emergency_words", ...) or "apertus"
    injection_suspected: bool = False  # the text tries to change the bot's rules: answer with extra care
    llm_checked: bool  # False if Apertus was not used or failed: only the rules ran
    trace_id: str | None = None  # passed on from the request

    @property
    def blocked(self) -> bool:
        return self.verdict != "PASS"
