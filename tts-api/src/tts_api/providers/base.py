"""Provider contract. A provider turns text into a stream of 16-bit mono PCM; encoding is done elsewhere.

Optional capability: `synthesize_timed(job) -> TimedAudio`, the whole PCM plus the provider's character timings
(ElevenLabs with-timestamps). A provider without it is used through `stream_pcm` and has no timings (Piper).
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class SynthesisJob:
    """Everything a provider needs. Built by the synthesis service, never by the API layer."""

    text: str
    provider_voice_id: str
    language: str  # ISO 639-1 of the locale actually spoken (de, fr, it, en)
    params: dict = field(default_factory=dict)  # provider-specific style parameters
    dialect: bool = False  # the text is Swiss German dialect (a gsw-* locale), not the standard language


@dataclass(frozen=True)
class TimedAudio:
    """Complete little-endian int16 mono PCM, and the character timings when the provider has them."""

    pcm: bytes
    alignment: dict | None = None  # {characters, character_start_times_seconds, character_end_times_seconds}


@runtime_checkable
class TTSProvider(Protocol):
    name: str
    sample_rate: int  # Hz of the PCM stream

    @property
    def enabled(self) -> bool: ...

    def stream_pcm(self, job: SynthesisJob) -> AsyncIterator[bytes]:
        """Yield little-endian int16 mono PCM chunks at `sample_rate`. Raise ProviderError on failure."""
        ...
