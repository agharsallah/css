"""ElevenLabs streaming TTS. Requests raw PCM so every provider produces the same format."""

from collections.abc import AsyncIterator

import httpx

from tts_api.core.errors import ProviderError, ProviderUnavailableError
from tts_api.core.settings import Settings
from tts_api.providers.base import SynthesisJob

SAMPLE_RATE = 22050  # pcm_22050 is available on every ElevenLabs plan


class ElevenLabsProvider:
    name = "elevenlabs"
    sample_rate = SAMPLE_RATE

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self._settings = settings
        # connect/read/write/pool timeouts; a stalled upstream cannot hold a request forever.
        self._client = client or httpx.AsyncClient(
            base_url=settings.elevenlabs_base_url, timeout=httpx.Timeout(settings.elevenlabs_timeout_s, connect=10.0)
        )

    @property
    def enabled(self) -> bool:
        return self._settings.elevenlabs_enabled

    def _body(self, job: SynthesisJob) -> dict:
        p = job.params
        body = {
            "text": job.text,
            "model_id": self._settings.elevenlabs_model,
            "voice_settings": {
                "stability": p.get("stability", 0.5),
                "similarity_boost": p.get("similarity_boost", 0.75),
                "style": p.get("style", 0.0),
                "use_speaker_boost": True,
                "speed": p.get("speed", 1.0),
            },
        }
        if self._settings.elevenlabs_seed is not None:
            body["seed"] = self._settings.elevenlabs_seed
        if self._settings.elevenlabs_send_language_code:
            body["language_code"] = job.language
        return body

    async def stream_pcm(self, job: SynthesisJob) -> AsyncIterator[bytes]:
        if not self.enabled:
            raise ProviderUnavailableError("ElevenLabs is not configured (set ELEVENLABS_API_KEY).")
        key = self._settings.elevenlabs_key()
        url = f"/v1/text-to-speech/{job.provider_voice_id}/stream"
        try:
            async with self._client.stream(
                "POST", url, params={"output_format": f"pcm_{SAMPLE_RATE}"},
                headers={"xi-api-key": key}, json=self._body(job),
            ) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode(errors="replace")[:300]
                    # Body may contain account/quota details: audit log only, generic message to the client.
                    raise ProviderError.upstream("elevenlabs", f"HTTP {resp.status_code}: {body}", resp.status_code)
                carry = b""
                async for chunk in resp.aiter_bytes():
                    data = carry + chunk
                    cut = len(data) - (len(data) % 2)  # keep int16 samples whole across chunks
                    carry = data[cut:]
                    if cut:
                        yield data[:cut]
        except httpx.HTTPError as e:
            raise ProviderError.upstream("elevenlabs", f"{type(e).__name__}: {e}") from e

    async def aclose(self) -> None:
        await self._client.aclose()
