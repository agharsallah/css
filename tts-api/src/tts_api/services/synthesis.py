"""Orchestration: request -> plan (voice, provider, parameters) -> PCM stream. No HTTP here."""

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import TypeVar

from tts_api.audio.gain import apply_gain, with_gain
from tts_api.catalog.schema import Catalog
from tts_api.core.errors import ProviderError, ProviderUnavailableError, TTSError, VoiceNotFoundError
from tts_api.core.models import ProviderChoice, SpeechRequest
from tts_api.core.settings import Settings
from tts_api.providers.base import SynthesisJob, TimedAudio, TTSProvider
from tts_api.providers.registry import ProviderRegistry
from tts_api.services.alignment import WordTimings, words_from_alignment
from tts_api.services.style import style_params
from tts_api.services.text import prepare_text, warnings_for
from tts_api.services.voice_resolver import Resolution, VoiceResolver

T = TypeVar("T")


@dataclass(frozen=True)
class TimedSpeech:
    pcm: bytes  # little-endian int16 mono, loudness-corrected
    sample_rate: int
    timings: WordTimings | None  # None: the provider has no timings (Piper)


@dataclass
class SynthesisPlan:
    request: SpeechRequest
    resolution: Resolution
    provider: TTSProvider
    job: SynthesisJob
    warnings: list[str] = field(default_factory=list)
    gain_db: float = 0.0  # loudness correction applied to the PCM (catalog gain_db of the voice)

    @property
    def headers(self) -> dict[str, str]:
        r = self.resolution
        h = {
            "X-TTS-Provider": self.provider.name,
            "X-TTS-Voice": r.voice.id,
            "X-TTS-Locale-Requested": r.requested_locale,
            "X-TTS-Locale-Spoken": r.spoken_locale,
        }
        if r.fallbacks:
            h["X-TTS-Fallbacks"] = "; ".join(r.fallbacks)
        if self.warnings:
            h["X-TTS-Warnings"] = " | ".join(self.warnings)
        return h


class SynthesisService:
    def __init__(self, settings: Settings, catalog: Catalog, registry: ProviderRegistry):
        self.settings = settings
        self.catalog = catalog
        self.registry = registry
        self.resolver = VoiceResolver(catalog, registry, settings.allow_non_commercial_voices)

    def plan(self, req: SpeechRequest, exclude: frozenset[str] = frozenset()) -> SynthesisPlan:
        text = prepare_text(req.text, self.settings.max_text_chars)
        res = self.resolver.resolve(req, exclude)
        provider = self.registry.get(res.voice.provider)
        job = SynthesisJob(
            text=text,
            provider_voice_id=res.voice.provider_voice_id,
            language=res.locale.language,
            params=style_params(self.catalog, res.voice.provider, req),
            dialect=res.locale.kind == "dialect",
        )
        warnings = warnings_for(text, res.locale, req.input_variety, req.safe_mode)
        gain = res.voice.gain_db if self.settings.loudness_normalization else 0.0
        return SynthesisPlan(req, res, provider, job, warnings, gain)

    async def open_stream(self, plan: SynthesisPlan) -> tuple[SynthesisPlan, AsyncIterator[bytes]]:
        """Start synthesis and wait for the first chunk, so errors surface before HTTP headers go out.

        The returned plan is the one that actually produced audio (see `_with_failover`). The stream carries the
        voice's loudness correction (plan.gain_db), so every voice plays at one level.
        """

        async def first_chunk(p: SynthesisPlan) -> tuple[AsyncIterator[bytes], bytes]:
            stream = p.provider.stream_pcm(p.job)
            try:
                return stream, await anext(stream)
            except StopAsyncIteration:
                await stream.aclose()
                raise ProviderError.upstream(p.provider.name, "provider returned no audio") from None
            except BaseException:
                await stream.aclose()
                raise

        plan, (stream, first) = await self._with_failover(plan, first_chunk)

        async def rest() -> AsyncIterator[bytes]:
            try:
                yield first
                async for chunk in stream:
                    yield chunk
            finally:
                await stream.aclose()  # close the provider (HTTP stream / worker) even on client disconnect

        return plan, with_gain(rest(), plan.gain_db)

    async def synthesize_timed(self, plan: SynthesisPlan) -> tuple[SynthesisPlan, TimedSpeech]:
        """The whole PCM (loudness-corrected) and, when the provider gives character timings, the word timings.
        Providers without timings (Piper) are read through their stream: `timings` is then None."""

        async def timed(p: SynthesisPlan) -> TimedAudio:
            synthesize = getattr(p.provider, "synthesize_timed", None)
            if synthesize is not None:
                audio = await synthesize(p.job)
            else:
                stream = p.provider.stream_pcm(p.job)
                try:
                    audio = TimedAudio(pcm=b"".join([chunk async for chunk in stream]))
                finally:
                    await stream.aclose()
            if not audio.pcm:
                raise ProviderError.upstream(p.provider.name, "provider returned no audio")
            return audio

        plan, audio = await self._with_failover(plan, timed)
        pcm = apply_gain(audio.pcm, 10 ** (plan.gain_db / 20)) if plan.gain_db else audio.pcm
        timings = words_from_alignment(audio.alignment) if audio.alignment else None
        return plan, TimedSpeech(pcm=pcm, sample_rate=plan.provider.sample_rate, timings=timings)

    async def _with_failover(self, plan: SynthesisPlan, attempt: Callable[[SynthesisPlan], Awaitable[T]]
                             ) -> tuple[SynthesisPlan, T]:
        """Run `attempt` (which must fail before producing audio) with runtime failover: if the provider fails and
        the caller did not force a provider or voice, the next eligible provider for the locale is tried (licence
        policy still applies). Failed providers appear in the returned plan's fallbacks."""
        failed: list[str] = []
        first_error: ProviderError | None = None
        while True:
            try:
                return plan, await attempt(plan)
            except ProviderError as e:
                err = e
            first_error = first_error or err
            failed.append(plan.provider.name)
            if plan.request.provider != ProviderChoice.auto or plan.request.voice_id:
                raise err
            try:
                retry = self.plan(plan.request, exclude=frozenset(failed))
            except (ProviderUnavailableError, VoiceNotFoundError):
                raise first_error from None  # nothing left to try: report the original failure
            notes = [f"provider_failed:{p}" for p in failed]
            plan = replace(retry, resolution=replace(retry.resolution, fallbacks=notes + retry.resolution.fallbacks))


def describe(exc: BaseException) -> str:
    """Audit-safe error description: internal detail if present, else type and message."""
    if isinstance(exc, TTSError):
        return (exc.internal or exc.detail)[:300]
    return f"{type(exc).__name__}: {exc}"[:300]


class Timer:
    def __init__(self):
        self.start = time.perf_counter()

    @property
    def ms(self) -> int:
        return int((time.perf_counter() - self.start) * 1000)
