"""ElevenLabs streaming TTS. Requests raw PCM so every provider produces the same format.

Two calls: `/stream` (PCM chunks as they are synthesized) and `/with-timestamps` (the whole PCM, base64, plus one
start/end time per character, for lip sync).
"""

import base64
import binascii
from collections.abc import AsyncIterator

import httpx

from tts_api.core.errors import ProviderError, ProviderUnavailableError
from tts_api.core.settings import Settings
from tts_api.providers.base import SynthesisJob, TimedAudio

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
        # language_code "de" makes the model read the text as Standard German (normalisation and pronunciation), so a
        # dialect text sounds like Hochdeutsch read aloud: dialect text goes without it, as in the voice research.
        if self._settings.elevenlabs_send_language_code and (not job.dialect
                                                             or self._settings.elevenlabs_language_code_for_dialects):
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

    async def synthesize_timed(self, job: SynthesisJob) -> TimedAudio:
        """The whole PCM and the character timings (`normalized_alignment`: the text as spoken, e.g. numbers
        written out, which is what the mouth has to follow; `alignment` if that is missing)."""
        if not self.enabled:
            raise ProviderUnavailableError("ElevenLabs is not configured (set ELEVENLABS_API_KEY).")
        url = f"/v1/text-to-speech/{job.provider_voice_id}/with-timestamps"
        try:
            resp = await self._client.post(url, params={"output_format": f"pcm_{SAMPLE_RATE}"},
                                           headers={"xi-api-key": self._settings.elevenlabs_key()},
                                           json=self._body(job))
        except httpx.HTTPError as e:
            raise ProviderError.upstream("elevenlabs", f"{type(e).__name__}: {e}") from e
        if resp.status_code >= 400:
            raise ProviderError.upstream("elevenlabs", f"HTTP {resp.status_code}: {resp.text[:300]}",
                                         resp.status_code)
        try:
            data = resp.json()
            pcm = base64.b64decode(data["audio_base64"], validate=True)
            alignment = data.get("normalized_alignment") or data.get("alignment")
        except (ValueError, KeyError, TypeError, binascii.Error) as e:
            raise ProviderError.upstream("elevenlabs", f"bad with-timestamps body: {type(e).__name__}") from e
        return TimedAudio(pcm=pcm[: len(pcm) - len(pcm) % 2], alignment=alignment)

    async def aclose(self) -> None:
        await self._client.aclose()
