"""What a turn does when a step blocks it or fails. Every rule of Safety-in lives here; pipeline.py only applies it.

    A step "fails" whatever the cause: down, slow (its timeout), a bad answer, its circuit breaker open
    (`circuit_open`), or the turn's deadline passed (`deadline`). The same rules apply to every cause:

    privacy-filter fails (down, slow, bad answer)   raw text never goes on: the turn ends with `service_unavailable`
    privacy-filter ran regex only (llm_checked)     go on: the guardrails' rules still catch emergencies; the trace
                                                    logs no text (pipeline.privacy)
    guardrails fail                                 the verdict is HANDOVER (fail closed)
    a verdict other than PASS                       answer-engine is still called: it answers with the verdict's
                                                    template and remembers the turn
    answer-engine fails on a blocked turn           the same template, built here from css_config.responses
    answer-engine fails on a PASS turn              `service_unavailable`
    every result                                    carries a style (tts, avatar): the template's, else the
                                                    behaviour's, so TTS and the avatar need no verdict table

The texts come from config/responses.yaml through css_config.responses, the same catalogue answer-engine uses:
nothing here is a hard-coded message.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from css_config import locales, responses

from .clients.answer import AnswerResult, AnswerTrace, NextStep, ResponseStyle, TraceStep
from .clients.base import StepError
from .clients.guardrails import GuardResult

if TYPE_CHECKING:
    from .pipeline import TurnLocale

SERVICE_UNAVAILABLE = "service_unavailable"
FAIL_CLOSED = "HANDOVER"  # the guardrails' own verdict when their check could not run


class Policy:
    def __init__(self, catalogue: responses.Responses | None = None):
        self.catalogue = catalogue or responses.load()

    # --- decisions ----------------------------------------------------------------------------------------
    @staticmethod
    def no_verdict() -> GuardResult:
        """privacy-filter failed: the guardrails were never asked (the raw text is not sent anywhere)."""
        return GuardResult(verdict=FAIL_CLOSED, rule="not_checked")

    @staticmethod
    def guard_failed(error: StepError) -> GuardResult:
        """The guardrails could not decide: fail closed, as they do themselves when Apertus is down."""
        return GuardResult(verdict=FAIL_CLOSED, rule=f"guardrails_{error.kind}")

    def privacy_failed(self, locale: TurnLocale, session_id: str, error: StepError) -> AnswerResult:
        return self.template(SERVICE_UNAVAILABLE, locale, session_id, label=FAIL_CLOSED, error=error)

    def answer_failed(self, guard: GuardResult, locale: TurnLocale, session_id: str,
                      error: StepError) -> AnswerResult:
        """answer-engine is down: a blocked turn still gets its verdict's message, a normal question cannot be
        answered."""
        if guard.verdict == "PASS":
            return self.template(SERVICE_UNAVAILABLE, locale, session_id, label=FAIL_CLOSED, error=error)
        return self.template(self.catalogue.key_for(guard.verdict), locale, session_id, label=guard.verdict,
                             emergency_number=guard.emergency_number, error=error)

    def style(self, answer: AnswerResult) -> ResponseStyle:
        """answer-engine's style, or (an answer-engine without the field) the style of the answer's behaviour."""
        return answer.style or ResponseStyle.of(self.catalogue.behaviour_style(answer.behaviour))

    # --- the local template -------------------------------------------------------------------------------
    def template(self, key: str, locale: TurnLocale, session_id: str, *, label: str,
                 emergency_number: str | None = None, error: StepError | None = None) -> AnswerResult:
        """The message answer-engine would give for `key`, built here (same catalogue, same fields): the text in
        the turn's language, spoken in the standard locale (a template is never rendered in dialect)."""
        r = self.catalogue.get(key, locale.language, emergency_number=emergency_number)
        return AnswerResult(
            behaviour=r.behaviour, label=label, speech_text=r.speech, display_text=r.display,
            next_step=NextStep(type=r.next_step.type, label=r.next_step.label),
            follow_up_question=r.speech if r.behaviour == "CLARIFY" else None,
            language=locale.language, locale=locale.code, speech_locale_used=written_locale(locale.code),
            trace=AnswerTrace(fail_reason=f"{error.step}:{error.kind}" if error else None,
                              steps=[TraceStep(name="template", detail={"key": key})]),  # as answer-engine's
            session_id=session_id, fallback=True, style=ResponseStyle.of(r.style))


def written_locale(code: str) -> str:
    """The standard locale a dialect is written and safely spoken in (gsw-BS -> de-CH); a standard one itself."""
    loc = locales.get(code)
    return loc.safe_fallback if loc.is_dialect and loc.safe_fallback else loc.code
