"""Voice in and voice out: Speech-in and tts-api behind the orchestrator, traced, with stable error codes.

    transcribe()   recording -> Speech-in -> transcript + locale    (trace phase `speech_in`, span `speech_in`)
    open_speech()  answer text -> tts-api stream, relayed chunk by chunk, never buffered   (phase `tts`, span `tts`)
    speak_timed()  answer text -> tts-api PCM + word timings, for the avatar               (phase `tts`, span `tts`)
    respeak()      an answer's Standard German speech -> the same in the dialect the caller chose afterwards
                   (answer-engine /v1/dialect; phase `respeak`, span `dialect`; then /v1/speech with its trace_id)

The same trace_id runs through /v1/transcribe, /v1/turn and /v1/speech, so one trace shows
speech_in -> privacy -> guardrails -> answer -> tts. Logged: durations, locales, confidences, sizes, voices.
Never the audio, never the transcript, never the spoken text.

Which locale is spoken (E2E_PLAN step 4): the answer's `speech_locale_used`. A Swiss German dialect is spoken as
dialect only when this turn's trace shows that answer-engine really rendered that dialect (its
`speech_locale_used`); otherwise the dialect's safe fallback (de-CH) is spoken, as Standard German.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx
from css_config import locales

from ..clients import Services
from ..clients.answer import DialectRequest
from ..clients.base import Content, StepError
from ..clients.speech_in import SpeechInResult
from ..clients.tts import TtsRequest, tts_headers
from ..models import VoiceChoice
from ..pipeline import Pipeline, new_id
from ..settings import Settings
from ..trace import Span, Trace, TraceStore
from .models import (
    HTTP_STATUS,
    RespeakRequest,
    RespeakResult,
    SpeechRequest,
    TimedSpeechResult,
    TranscribeHints,
    TranscribeResult,
    VoiceCode,
)


class VoiceError(Exception):
    """A voice step failed. `code` is what the UI shows (localized); `kind` and `status` say how it failed."""

    def __init__(self, code: VoiceCode, step: str, kind: str, status: int | None = None):
        self.code, self.step, self.kind, self.status = code, step, kind, status
        super().__init__(f"{code} ({step}: {kind}" + (f", {status})" if status else ")"))

    @property
    def http_status(self) -> int:
        return HTTP_STATUS[self.code]


def speech_in_code(exc: StepError) -> VoiceCode:
    """Speech-in said the audio is unusable (400: none, undecodable, shorter than 0.3 s; 413: longer than 60 s):
    the user is asked again. Anything else (down, loading 503, slow, a bug) means voice is unavailable: the UI
    keeps the keyboard."""
    return "not_understood" if exc.kind == "http_4xx" and exc.status in (400, 413) else "speech_in_unavailable"


@dataclass(frozen=True)
class SpeechPlan:
    request: TtsRequest  # what tts-api gets
    requested: str  # the locale code asked for (resolved)
    dialect_rendered: bool  # the turn's trace shows answer-engine rendered this dialect
    voice_source: str | None = None  # the turn's VoiceChoice.source: detected | picked | fallback | standard

    def detail(self) -> dict[str, object]:
        r = self.request
        return {"locale_requested": self.requested, "locale": r.locale, "input_variety": r.input_variety,
                "dialect_rendered": self.dialect_rendered, "voice_source": self.voice_source,
                "tone": r.tone, "professionalism": r.professionalism,
                "safe_mode": r.safe_mode, "format": r.format, "chars": len(r.text)}


class VoiceService:
    def __init__(self, services: Services, store: TraceStore, settings: Settings, pipeline: Pipeline):
        self.services, self.store, self.settings, self.pipeline = services, store, settings, pipeline

    # --------------------------------------------------------------------------------------------- voice in
    async def transcribe(self, audio: Content, content_type: str, hints: TranscribeHints,
                         size: int | None = None) -> TranscribeResult:
        """The transcript and its locale, or a VoiceError (`not_understood`, `speech_in_unavailable`)."""
        trace_id, session_id = hints.trace_id or new_id(), hints.session_id
        trace = Trace(trace_id, session_id, phase="speech_in", input_mode="voice", bytes=size,
                      content_type=content_type, hint_lang=hints.lang, hint_dialect=hints.dialect)
        if size == 0:
            raise self._failed(trace, VoiceError("not_understood", "speech_in", "empty_audio"))
        try:
            with trace.span("speech_in") as span:
                result = await self.services.speech_in.transcribe(audio, content_type, lang=hints.lang,
                                                                  dialect=hints.dialect, trace_id=trace_id)
                span.detail.update(_speech_in_detail(result))
        except StepError as exc:
            raise self._failed(trace, VoiceError(speech_in_code(exc), exc.step, exc.kind, exc.status)) from exc
        except BaseException as exc:  # cancelled (client gone) or a bug: still traced
            self.store.save(trace.finish(ok=False, result={"error": {"kind": type(exc).__name__}}))
            raise
        if not result.text.strip():
            raise self._failed(trace, VoiceError("not_understood", "speech_in", "empty_transcript"))
        self.store.save(trace.finish(ok=True, result={
            "locale": result.locale, "language": result.language, "needs_confirmation": result.needs_confirmation,
            "dialect_source": result.dialect.source, "chars": len(result.text)}))
        return TranscribeResult(**result.model_dump(exclude={"trace_id"}), trace_id=trace_id, session_id=session_id)

    # -------------------------------------------------------------------------------------------- voice out
    async def plan_speech(self, request: SpeechRequest) -> SpeechPlan:
        """Locale rules: the answer's speech locale; a dialect only if this turn's answer was rendered in it."""
        code = self.pipeline.resolve_locale(request.locale).code  # unknown: default; a sign language: written one
        loc = locales.get(code)
        style = request.style.tts if request.style else None
        turn = await self._turn_result(request.trace_id) if loc.is_dialect else {}
        rendered = loc.is_dialect and turn.get("speech_locale_used") == code
        if loc.is_dialect and not rendered:
            speak, variety = loc.safe_fallback or self.settings.default_locale, "standard"
        else:
            speak, variety = code, "dialect" if loc.is_dialect else "standard"
        tts = TtsRequest(text=request.text, locale=speak, gender=request.gender, input_variety=variety,
                         format=request.format, tone=style.tone if style else "neutral",
                         professionalism=style.professionalism if style else "standard",
                         safe_mode=style.safe_mode if style else False)
        return SpeechPlan(tts, code, rendered, (turn.get("voice") or {}).get("source"))

    async def open_speech(self, request: SpeechRequest) -> SpeechStream:
        """tts-api's stream, opened (headers received, so a failure is still a clean `tts_unavailable`), not read:
        iterate the returned SpeechStream to relay it."""
        plan = await self.plan_speech(request)
        trace = Trace(request.trace_id or new_id(), request.session_id, phase="tts", timed=False)
        span = trace.begin("tts", **plan.detail())
        started = time.perf_counter()
        try:
            response = await self.services.tts.open_stream(plan.request)
        except BaseException as exc:
            trace.end(span, exc)
            if isinstance(exc, StepError):
                raise self._failed(trace, VoiceError("tts_unavailable", exc.step, exc.kind, exc.status)) from exc
            self.store.save(trace.finish(ok=False, result={"error": {"kind": type(exc).__name__}}))
            raise
        span.detail["first_byte_ms"] = int((time.perf_counter() - started) * 1000)
        span.detail.update(_voice_detail(response.headers))
        return SpeechStream(response, trace, span, self.store)

    async def speak_timed(self, request: SpeechRequest) -> TimedSpeechResult:
        plan = await self.plan_speech(request)
        trace = Trace(request.trace_id or new_id(), request.session_id, phase="tts", timed=True)
        try:
            with trace.span("tts", **plan.detail()) as span:
                timed, headers = await self.services.tts.timed(plan.request)
                span.detail.update(_voice_detail(headers), duration_ms=timed.duration_ms,
                                   words=len(timed.words) if timed.words is not None else None)
        except StepError as exc:
            raise self._failed(trace, VoiceError("tts_unavailable", exc.step, exc.kind, exc.status)) from exc
        except BaseException as exc:
            self.store.save(trace.finish(ok=False, result={"error": {"kind": type(exc).__name__}}))
            raise
        spoken = headers.get("x-tts-locale-spoken", plan.request.locale)
        self.store.save(trace.finish(ok=True, result={"locale_spoken": spoken, "duration_ms": timed.duration_ms}))
        return TimedSpeechResult(**timed.model_dump(), locale=spoken, input_variety=plan.request.input_variety,
                                 provider=headers.get("x-tts-provider"), voice=headers.get("x-tts-voice"),
                                 trace_id=trace.trace_id, session_id=trace.session_id)

    async def respeak(self, request: RespeakRequest) -> RespeakResult:
        """The caller corrected the dialect after the answer: answer-engine renders the same answer's Standard German
        speech in that dialect (same checks, same fallback). Its own trace (phase `respeak`) records the locale it
        is in, so /v1/speech with this trace_id may speak the dialect. Logged: locales, checks, lengths; no text."""
        code = self.pipeline.resolve_locale(request.locale).code
        loc = locales.get(code)
        trace = Trace(request.trace_id or new_id(), request.session_id, phase="respeak", input_mode="voice",
                      locale=code, chars=len(request.text))
        try:
            with trace.span("dialect", locale=code) as span:
                rendered = await self.services.answer.dialect(DialectRequest(text=request.text, locale=code,
                                                                             trace_id=trace.trace_id))
                span.detail.update(speech_locale_used=rendered.speech_locale_used,
                                   failed_checks=[c.name for c in rendered.checks if not c.ok],
                                   service_ms=rendered.trace.total_ms)
            trace.add_children("dialect", rendered.trace.steps)
        except StepError as exc:
            raise self._failed(trace, VoiceError("service_unavailable", exc.step, exc.kind, exc.status)) from exc
        except BaseException as exc:
            self.store.save(trace.finish(ok=False, result={"error": {"kind": type(exc).__name__}}))
            raise
        spoken = rendered.speech_locale_used
        if not loc.is_dialect:
            voice = VoiceChoice(locale=code, speech_locale=spoken, dialect=False, source="standard",
                                reason=f"standard locale {code}")
        elif spoken == code and code != locales.unknown_dialect():
            voice = VoiceChoice(locale=code, speech_locale=spoken, dialect=True, source="picked",
                                reason=f"picked by you: {code} chosen in the UI after the answer")
        else:
            voice = VoiceChoice(locale=code, speech_locale=spoken, dialect=False, source="fallback",
                                reason=f"the {code} version failed its checks: Standard German")
        self.store.save(trace.finish(ok=True, result={"speech_locale_used": spoken, "voice": voice.model_dump()}))
        return RespeakResult(speech_text=rendered.speech_text, locale=code, speech_locale_used=spoken, voice=voice,
                             trace_id=trace.trace_id, session_id=request.session_id)

    # -------------------------------------------------------------------------------------------- internals
    async def _turn_result(self, trace_id: str | None) -> dict[str, Any]:
        """The result this turn recorded in its trace (speech_locale_used, voice, ...), or {} without a turn."""
        if not trace_id:
            return {}
        record = await self.store.get(trace_id)
        return record.result if record else {}

    def _failed(self, trace: Trace, error: VoiceError) -> VoiceError:
        self.store.save(trace.finish(ok=False, result={"error": {"code": error.code, "kind": error.kind,
                                                                 "status": error.status}}))
        return error


class SpeechStream:
    """One tts-api stream relayed to the client. The span and the trace are closed when the stream ends, breaks
    or the client goes away (then the upstream request is closed too, so tts-api stops synthesizing)."""

    def __init__(self, response: httpx.Response, trace: Trace, span: Span, store: TraceStore):
        self.response, self.trace, self.span, self.store = response, trace, span, store
        self.bytes = 0

    @property
    def media_type(self) -> str:
        return self.response.headers.get("content-type", "application/octet-stream")

    @property
    def headers(self) -> dict[str, str]:
        return {**_relayed(self.response.headers), "X-Trace-Id": self.trace.trace_id, "Cache-Control": "no-store"}

    async def __aiter__(self) -> AsyncIterator[bytes]:
        error: BaseException | None = None
        try:
            async for chunk in self.response.aiter_raw():
                self.bytes += len(chunk)
                yield chunk
        except httpx.HTTPError as exc:  # tts-api broke off mid-stream: the status is sent, the body ends early
            error = StepError("tts", "unreachable", detail=type(exc).__name__)
            raise error from exc
        except BaseException as exc:  # the client went away (cancelled) or a bug
            error = exc
            raise
        finally:
            await self.response.aclose()
            self.span.detail["bytes"] = self.bytes
            self.trace.end(self.span, error)
            self.store.save(self.trace.finish(ok=error is None, result={
                "locale_spoken": self.span.detail.get("locale_spoken"), "bytes": self.bytes}))


def _speech_in_detail(result: SpeechInResult) -> dict[str, object]:
    """What of Speech-in's answer goes into the trace: no text, no words."""
    guess, read, suggested = result.dialect.classifier or {}, result.dialect.text or {}, result.dialect.suggested or {}
    return {"language": result.language, "locale": result.locale, "dialect_confidence": result.dialect.confidence,
            "dialect_source": result.dialect.source, "use_for_voice": result.dialect.use_for_voice,
            "dialect_confirm": result.dialect.confirm, "classifier_locale": guess.get("locale"),
            "classifier_confidence": guess.get("confidence"), "classifier_region_validated": guess.get(
                "region_validated"), "text_locale": read.get("locale"), "text_confidence": read.get("confidence"),
            "text_region_validated": read.get("region_validated"), "text_standard": read.get("standard"),
            "suggested_locale": suggested.get("locale"), "suggested_confidence": suggested.get("confidence"),
            "suggested_source": suggested.get("source"), "stt_ms": result.timings_ms.get("stt"),
            "dialect_ms": result.timings_ms.get("dialect"), "dialect_text_ms": result.timings_ms.get("dialect_text"),
            "stt_confidence": result.stt.confidence, "language_confidence": result.stt.language_confidence,
            "duration_s": result.stt.duration_s, "model": result.stt.model,
            "needs_confirmation": result.needs_confirmation, "words": len(result.words),
            "low_words": sum(1 for w in result.words if w.get("flag") == "low"), "chars": len(result.text)}


def _voice_detail(headers: httpx.Headers | dict[str, str]) -> dict[str, object]:
    """Which voice spoke and the compromises (codes only; warnings are counted, they may quote the text)."""
    h = tts_headers(headers)
    warnings = h.get("x-tts-warnings")
    return {"provider": h.get("x-tts-provider"), "voice": h.get("x-tts-voice"),
            "locale_spoken": h.get("x-tts-locale-spoken"), "fallbacks": h.get("x-tts-fallbacks"),
            "warnings": len(warnings.split(" | ")) if warnings else 0, "tts_request_id": h.get("x-request-id")}


def _relayed(headers: httpx.Headers) -> dict[str, str]:
    """tts-api's X-TTS-* headers, under their usual names, for the UI."""
    names = {"x-tts-provider": "X-TTS-Provider", "x-tts-voice": "X-TTS-Voice",
             "x-tts-locale-requested": "X-TTS-Locale-Requested", "x-tts-locale-spoken": "X-TTS-Locale-Spoken",
             "x-tts-fallbacks": "X-TTS-Fallbacks", "x-tts-warnings": "X-TTS-Warnings"}
    return {names[k]: v for k, v in tts_headers(headers).items() if k in names}
