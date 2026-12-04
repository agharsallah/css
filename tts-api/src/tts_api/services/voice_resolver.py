"""Pick the voice for a request. Deterministic, and every compromise is reported back to the caller.

Order of preference, across the locale's providers (in routing order):
  1. gender and professionalism both match
  2. gender matches (professionalism relaxed)
  3. any voice for the locale (gender relaxed)
Voices are skipped when their provider is disabled or their licence is not allowed by policy.
"""

from dataclasses import dataclass, field

from tts_api.catalog.schema import Catalog, LocaleSpec, VoiceSpec
from tts_api.core.errors import ProviderUnavailableError, UnknownLocaleError, VoiceNotFoundError
from tts_api.core.models import Gender, ProviderChoice, SpeechRequest
from tts_api.providers.registry import ProviderRegistry


@dataclass
class Resolution:
    voice: VoiceSpec
    requested_locale: str
    spoken_locale: str
    locale: LocaleSpec
    fallbacks: list[str] = field(default_factory=list)


class VoiceResolver:
    def __init__(self, catalog: Catalog, registry: ProviderRegistry, allow_non_commercial: bool):
        self._catalog = catalog
        self._registry = registry
        self._allow_nc = allow_non_commercial

    def licence_ok(self, voice: VoiceSpec) -> bool:
        return voice.commercial_use or self._allow_nc

    def available(self, voice: VoiceSpec) -> bool:
        return self.licence_ok(voice) and self._registry.enabled(voice.provider)

    def resolve(self, req: SpeechRequest, exclude: frozenset[str] = frozenset()) -> Resolution:
        """`exclude`: providers that already failed for this request (runtime failover)."""
        if req.locale not in self._catalog.locales:
            raise UnknownLocaleError(
                f"Unknown locale '{req.locale}'. Supported: {', '.join(self._catalog.locales)}."
            )
        fallbacks: list[str] = []
        spoken = req.locale
        loc = self._catalog.locales[req.locale]
        if req.safe_mode and loc.kind == "dialect":
            spoken = loc.safe_fallback  # validated non-null for dialects by the catalog schema
            fallbacks.append(f"safe_mode:{req.locale}->{spoken}")
        spoken_spec = self._catalog.locales[spoken]

        if req.voice_id:
            return self._forced(req, spoken, spoken_spec, fallbacks)

        providers = spoken_spec.providers if req.provider == ProviderChoice.auto else [req.provider.value]
        usable = [p for p in providers if self._registry.enabled(p) and p not in exclude]
        if not usable:
            raise ProviderUnavailableError(
                f"No enabled provider for {spoken}: tried {providers}. Check provider configuration."
            )
        skipped = [p for p in providers if p not in usable and p not in exclude]
        if skipped:
            fallbacks.append("provider_skipped:" + ",".join(skipped))

        pool = [
            v for p in usable for v in self._catalog.voices
            if v.provider == p and spoken in v.locales and self.licence_ok(v)
        ]
        if not pool:
            covering = [v for p in usable for v in self._catalog.voices if v.provider == p and spoken in v.locales]
            if covering:
                raise VoiceNotFoundError(
                    f"The {', '.join(usable)} voices for {spoken} are non-commercial and disabled by licence policy "
                    "(TTS_ALLOW_NON_COMMERCIAL_VOICES=false)."
                )
            raise VoiceNotFoundError(f"Provider {', '.join(usable)} has no voice for {spoken}. See GET /v1/voices.")

        def gender_ok(v):
            return req.gender == Gender.any or v.gender == req.gender.value

        for relax, test in (
            (None, lambda v: gender_ok(v) and req.professionalism in v.registers),
            ("professionalism", gender_ok),
            ("gender", lambda v: True),
        ):
            match = next((v for v in pool if test(v)), None)
            if match:
                if relax == "gender":
                    fallbacks.append(f"gender:{req.gender.value}->{match.gender}")
                elif relax == "professionalism":
                    fallbacks.append(f"professionalism:{req.professionalism.value}->{','.join(match.registers)}")
                return Resolution(match, req.locale, spoken, spoken_spec, fallbacks)
        raise VoiceNotFoundError(f"No voice for {spoken}.")  # unreachable: pool is non-empty

    def _forced(self, req, spoken, spoken_spec, fallbacks) -> Resolution:
        v = self._catalog.voice(req.voice_id)
        if v is None:
            raise VoiceNotFoundError(f"Unknown voice_id '{req.voice_id}'. See GET /v1/voices.")
        if spoken not in v.locales:
            raise VoiceNotFoundError(f"Voice '{v.id}' does not speak {spoken} (it covers {', '.join(v.locales)}).")
        if req.provider != ProviderChoice.auto and req.provider.value != v.provider:
            raise VoiceNotFoundError(f"Voice '{v.id}' belongs to provider {v.provider}, not {req.provider.value}.")
        if not self.licence_ok(v):
            raise VoiceNotFoundError(f"Voice '{v.id}' is {v.licence} (non-commercial) and disabled by policy.")
        if not self._registry.enabled(v.provider):
            raise ProviderUnavailableError(f"Provider {v.provider} for voice '{v.id}' is not enabled.")
        return Resolution(v, req.locale, spoken, spoken_spec, fallbacks)
