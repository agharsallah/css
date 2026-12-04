"""Provider registry: the only place that knows which provider classes exist."""

from tts_api.core.settings import Settings
from tts_api.providers.base import TTSProvider
from tts_api.providers.elevenlabs import ElevenLabsProvider
from tts_api.providers.piper import PiperProvider


class ProviderRegistry:
    def __init__(self, providers: dict[str, TTSProvider]):
        self._providers = providers

    @classmethod
    def from_settings(cls, settings: Settings) -> "ProviderRegistry":
        return cls({"elevenlabs": ElevenLabsProvider(settings), "piper": PiperProvider(settings)})

    def get(self, name: str) -> TTSProvider | None:
        return self._providers.get(name)

    def enabled(self, name: str) -> bool:
        p = self._providers.get(name)
        return bool(p and p.enabled)

    def status(self) -> dict[str, bool]:
        return {name: p.enabled for name, p in self._providers.items()}

    async def aclose(self) -> None:
        for p in self._providers.values():
            close = getattr(p, "aclose", None)
            if close:
                await close()
