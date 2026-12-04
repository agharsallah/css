"""Input guardrails of the voicebot: the hard safety rules on the user's message, before anything is answered.

Verdicts use Yacine's behaviour labels (Evals/README.md): EMERGENCY, PII_HANDOVER, MEDICAL_REFER,
SCOPE_HANDOVER, REDIRECT, REFUSE, DISCLOSE, CLARIFY, or PASS for a normal question.

    from guardrails import check
    result = check(privacy_filter_output)          # or {"text": "...", "language": "de"}
    result.verdict, result.emergency_number

Files: labels.py (verdicts) · rules.py (checks in code) · classifier.py (Apertus) · service.py (entry point: check)
· api.py (HTTP) · config.py (settings).
"""

from .labels import EMERGENCY_NUMBERS, VERDICTS, GuardResult, Verdict
from .service import GuardRequest, check, default_classifier

__all__ = ["check", "default_classifier", "GuardRequest", "GuardResult", "Verdict", "VERDICTS", "EMERGENCY_NUMBERS"]
