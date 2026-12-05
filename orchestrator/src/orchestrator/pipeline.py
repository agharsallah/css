"""One turn: resolve the locale -> privacy-filter -> guardrails -> answer-engine, traced step by step.

A plain async function per step, no framework. Each step is its own method, so later steps can wrap or replace
one (speech in/out, deadlines) without touching the others. What happens when a step blocks or fails is decided in
policy.py: a failed step never ends the turn without a reviewed message.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from css_config import locales

from .clients import Services
from .clients.answer import AnswerRequest, AnswerResult, DialectInfo, GuardInfo
from .clients.base import StepError
from .clients.guardrails import GuardRequest, GuardResult
from .clients.privacy import FilterResult
from .models import DialectHint, GuardSummary, StepFailure, TurnRequest, TurnResult, VoiceChoice
from .policy import Policy
from .resilience import Clock, Deadline, turn_deadline
from .sessions import SessionHistory
from .settings import Settings
from .trace import Trace, TraceStore
from .visuals import VisualService

# Failed checks whose detail is numbers only ("numbers not found ...: 7'700"): logged, so a turn that failed closed
# says which number broke it. Other checks (facts, schema, ...) may quote answer text: named, never quoted.
NUMERIC_CHECKS = frozenset({"numbers", "parity"})

# Stage events streamed to the UI, in order. Span names in the trace: privacy, guardrails, answer.
STAGES = ("privacy", "guard", "answer")

StageCallback = Callable[[str], Awaitable[None]]


@dataclass(frozen=True)
class TurnLocale:
    code: str  # the locale of the conversation (gsw-BS, fr-CH, ...), sent to answer-engine
    language: str  # written language for privacy-filter and guardrails: de | fr | it | en
    defaulted: bool  # the request had no locale css_config knows: the default was used


def new_id() -> str:
    return uuid.uuid4().hex


class Pipeline:
    def __init__(self, services: Services, store: TraceStore, history: SessionHistory, settings: Settings,
                 policy: Policy | None = None, clock: Clock = time.monotonic, visuals: VisualService | None = None):
        self.services, self.store, self.history, self.settings = services, store, history, settings
        self.policy = policy or Policy()
        self.clock = clock
        self.visuals = visuals or VisualService(services, store, settings, clock)

    # ---------------------------------------------------------------------------------------------------- turn
    async def run_turn(self, request: TurnRequest, on_stage: StageCallback | None = None) -> TurnResult:
        """The answer, or the reviewed message policy.py chooses when a step blocked or failed (`failures` says
        which). The trace is saved either way; only a cancelled turn raises.

        The whole turn has `settings.turn_deadline` seconds: every service call is limited to the time left, the
        call in flight when it passes is cancelled, and that step fails with `deadline` (resilience.py)."""
        with turn_deadline(Deadline(self.settings.turn_deadline, self.clock)):
            return await self._run_turn(request, on_stage)

    async def _run_turn(self, request: TurnRequest, on_stage: StageCallback | None) -> TurnResult:
        trace_id = request.trace_id or new_id()
        session_id = request.session_id or new_id()
        locale = self.resolve_locale(request.locale)
        dialect = self.resolve_dialect(request.dialect)
        trace = Trace(trace_id, session_id, input_mode=request.input_mode, locale=locale.code,
                      locale_defaulted=locale.defaulted, chars=len(request.text),
                      dialect=dialect.model_dump() if dialect else None,
                      **({"client": request.client} if request.client else {}))

        async def stage(name: str) -> None:
            if on_stage is not None:
                await on_stage(name)

        failed: list[StepError] = []
        try:
            await stage("privacy")
            masked = await _attempt(failed, self.privacy(trace, request.text, locale))
            if masked is None:  # never forward the raw text
                guard, answer = self.policy.no_verdict(), self.policy.privacy_failed(locale, session_id, failed[-1])
            else:
                await stage("guard")
                guard = await _attempt(failed, self.guard(trace, masked, locale, session_id))
                if guard is None:
                    guard = self.policy.guard_failed(failed[-1])
                await stage("answer")
                channel = "voice" if request.input_mode == "voice" else "text"
                answer = await _attempt(failed, self.answer(trace, masked, locale, session_id, guard, dialect, channel))
                if answer is None:
                    answer = self.policy.answer_failed(guard, locale, session_id, failed[-1])
        except BaseException as exc:  # cancelled (the client went away) or a bug: the trace is still written
            if isinstance(exc, asyncio.CancelledError):
                trace.cancelled()
            self.store.save(trace.finish(ok=False, result={"error": _error_info(exc)}))
            raise

        voice = None
        if request.input_mode == "voice":
            voice = voice_choice(locale.code, await self.speech_in_detail(trace_id), answer, request.dialect)
            trace.input["voice_source"] = voice.source
        # a chart or slides answer-engine planned: offered now, drawn later (POST /v1/visual), never waited for
        visual, withheld = self.visuals.offer(trace_id, session_id, answer, request.visual)
        result = TurnResult(
            visual=visual,
            voice=voice,
            display_text=answer.display_text, speech_text=answer.speech_text, citations=answer.citations,
            behaviour=answer.behaviour, label=answer.label, next_step=answer.next_step,
            follow_up_question=answer.follow_up_question, uncertainty=answer.uncertainty, language=answer.language,
            locale=answer.locale, speech_locale_used=answer.speech_locale_used, fallback=answer.fallback,
            trace_id=trace_id, session_id=session_id,
            guard=GuardSummary(verdict=guard.verdict, emergency_number=guard.emergency_number),
            pii_found=masked is not None and masked.pii_found, timings_ms=trace.timings(),
            style=self.policy.style(answer), failures=[StepFailure(step=e.step, kind=e.kind) for e in failed],
            speech_text_standard=answer.speech_text_standard if request.input_mode == "voice" else None)
        self.store.save(trace.finish(ok=not failed, result={
            "behaviour": result.behaviour, "label": result.label, "fallback": result.fallback,
            "verdict": guard.verdict, "pii_found": result.pii_found, "citations": len(result.citations),
            "speech_locale_used": result.speech_locale_used, "style": result.style.model_dump(),
            "template": template_key(answer), "failures": [f.model_dump() for f in result.failures],
            "visual": visual.model_dump() if visual else None, **({"visual_withheld": withheld} if withheld else {}),
            **({"voice": voice.model_dump()} if voice else {})}))
        return result

    async def speech_in_detail(self, trace_id: str) -> dict[str, object] | None:
        """The `speech_in` span of this turn's /v1/transcribe (same trace_id), or None (typed, or not traced)."""
        record = await self.store.get(trace_id)
        span = next((s for s in record.spans if s.name == "speech_in" and not s.parent), None) if record else None
        return span.detail if span else None

    # --------------------------------------------------------------------------------------------------- steps
    async def privacy(self, trace: Trace, text: str, locale: TurnLocale) -> FilterResult:
        with trace.span("privacy") as span:
            masked = await self.services.privacy.anonymize(text, locale.language, trace.trace_id)
            span.detail.update(pii_found=masked.pii_found, categories=masked.categories,
                               llm_checked=masked.llm_checked, chars=len(masked.clean_text))
            if masked.llm_checked:  # fully masked: the text may be logged; regex-only: lengths and labels only
                span.detail["text"] = masked.clean_text
                trace.apertus_calls += 1
        return masked

    async def guard(self, trace: Trace, masked: FilterResult, locale: TurnLocale, session_id: str) -> GuardResult:
        history = self.history.get(session_id)
        self.history.push(session_id, masked.clean_text)  # masked text only, never the raw message
        with trace.span("guardrails", history=len(history)) as span:
            guard = await self.services.guardrails.check(GuardRequest(
                text=masked.clean_text, lang=locale.language, pii_categories=masked.categories, history=history,
                trace_id=trace.trace_id))
            span.detail.update(verdict=guard.verdict, rule=guard.rule, llm_checked=guard.llm_checked,
                               injection_suspected=guard.injection_suspected, emergency_kind=guard.emergency_kind)
            if guard.rule == "apertus":
                trace.apertus_calls += 1
        return guard

    async def answer(self, trace: Trace, masked: FilterResult, locale: TurnLocale, session_id: str,
                     guard: GuardResult, dialect: DialectInfo | None, channel: str) -> AnswerResult:
        with trace.span("answer", channel=channel) as span:
            answer = await self.services.answer.answer(AnswerRequest(
                text=masked.clean_text, locale=locale.code, session_id=session_id, trace_id=trace.trace_id,
                guard=GuardInfo(verdict=guard.verdict, injection_suspected=guard.injection_suspected,
                                emergency_number=guard.emergency_number, emergency_kind=guard.emergency_kind),
                dialect=dialect, channel=channel))
            span.detail.update(behaviour=answer.behaviour, label=answer.label, fallback=answer.fallback,
                               fail_reason=answer.trace.fail_reason, citations=len(answer.citations),
                               tool_calls=answer.trace.tool_calls, speech_locale_used=answer.speech_locale_used,
                               failed_checks=[c.name for c in answer.checks if not c.ok],
                               check_details={c.name: c.detail[:200] for c in answer.checks
                                              if not c.ok and c.detail and c.name in NUMERIC_CHECKS},
                               service_ms=answer.trace.total_ms, usage=answer.trace.usage,
                               visual_plan=answer.visual.form if answer.visual else None)
        trace.add_children("answer", answer.trace.steps)
        return answer

    # --------------------------------------------------------------------------------------------------- input
    def resolve_locale(self, value: str | None) -> TurnLocale:
        """Any spelling -> a css_config code. Sign languages are input only: the answer is written in the standard
        locale of their language."""
        code = locales.resolve(value)
        defaulted = code is None
        loc = locales.get(code or self.settings.default_locale)
        if loc.kind == "sign":
            written = locales.resolve(locales.for_language(loc.language))
            loc = locales.get(written) if written else locales.get(self.settings.default_locale)
            if loc.is_dialect and loc.safe_fallback:
                loc = locales.get(loc.safe_fallback)
        return TurnLocale(code=loc.code, language=loc.language, defaulted=defaulted)

    @staticmethod
    def resolve_dialect(hint: DialectHint | None) -> DialectInfo | None:
        if hint is None:
            return None
        return DialectInfo(locale=locales.resolve(hint.locale), confidence=hint.confidence)

    async def forget(self, session_id: str) -> bool:
        """Forget a conversation here and in answer-engine. True if answer-engine knew it."""
        self.history.forget(session_id)
        return await self.services.answer.forget(session_id)


async def _attempt[T](failed: list[StepError], step: Awaitable[T]) -> T | None:
    """Run one step; a StepError is recorded in `failed` (its span already says so) and gives None."""
    try:
        return await step
    except StepError as exc:
        failed.append(exc)
        return None


DETECTORS = {"classifier": "Speech-in's dialect classifier heard", "text": "Speech-in read in the transcript's words"}


def voice_choice(locale: str, speech_in: dict[str, object] | None, answer: AnswerResult,
                 hint: DialectHint | None = None) -> VoiceChoice:
    """Which voice speaks a spoken turn and why. Who chose the region: Speech-in's audio classifier or its text dialect
    ID when its span says so for this very locale (each reports a region only when validated and confident), else
    the caller (the picker, or a correction in the UI). Whether it is spoken as dialect: answer-engine's
    speech_locale_used (it falls back to Standard German when the region is unknown or the dialect version fails its
    checks)."""
    loc, spoken = locales.get(locale), answer.speech_locale_used
    if not loc.is_dialect:
        return VoiceChoice(locale=locale, speech_locale=spoken, dialect=False, source="standard",
                           reason=f"standard locale {locale}")
    method = speech_in.get("dialect_source") if speech_in else None
    detected = method in DETECTORS and bool(speech_in) and speech_in.get("locale") == locale
    if hint is not None and hint.source in ("picker", "user"):
        detected = False  # the caller's own choice for this turn wins over what Speech-in reported
    confidence = speech_in.get("dialect_confidence") if detected and speech_in else None
    confidence = float(confidence) if isinstance(confidence, (int, float)) else None
    if spoken == locale and locale != locales.unknown_dialect():
        if detected:
            return VoiceChoice(locale=locale, speech_locale=spoken, dialect=True, source="detected",
                               confidence=confidence, method=method,  # type: ignore[arg-type]
                               reason=f"detected ({method}, {confidence or 0:.2f}): {DETECTORS[str(method)]} "
                                      f"{locale}, a validated region")
        return VoiceChoice(locale=locale, speech_locale=spoken, dialect=True, source="picked",
                           reason=f"picked by you: {locale} chosen in the UI")
    if locale == locales.unknown_dialect():
        guess = speech_in.get("classifier_locale") if speech_in else None
        suggested = speech_in.get("suggested_locale") if speech_in else None
        if guess and speech_in:
            why = f"the classifier was unsure ({guess}, {speech_in.get('classifier_confidence')})"
        elif suggested and speech_in:
            why = (f"suggested {suggested} ({speech_in.get('suggested_source')}, "
                   f"{speech_in.get('suggested_confidence')}), not confirmed")
        else:
            why = "no picker and no dialect detected"
        reason = f"Swiss German, region unknown ({why}): Standard German"
    elif answer.fallback:
        reason = "a reviewed template answered: Standard German"
    elif any(c.name == "dialect_fallback" for c in answer.checks):
        reason = f"the {locale} version failed its checks twice: Standard German"
    else:
        reason = f"answer-engine spoke {spoken} (dialect off or below its confidence)"
    return VoiceChoice(locale=locale, speech_locale=spoken, dialect=False, source="fallback", reason=reason,
                       confidence=confidence)


def template_key(answer: AnswerResult) -> str | None:
    """The config/responses.yaml key of a templated answer (answer-engine's or policy.py's `template` step), or
    None for a generated one."""
    if not answer.fallback:
        return None
    step = next((s for s in answer.trace.steps if s.name == "template"), None)
    key = step.detail.get("key") if step else None
    return key if isinstance(key, str) else None


def _error_info(exc: BaseException) -> dict[str, object]:
    if isinstance(exc, StepError):
        return {"step": exc.step, "kind": exc.kind, "status": exc.status}
    return {"step": None, "kind": "cancelled" if type(exc).__name__ == "CancelledError" else type(exc).__name__}
