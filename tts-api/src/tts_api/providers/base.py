"""Provider contract. A provider turns text into a stream of 16-bit mono PCM; encoding is done elsewhere."""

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


@runtime_checkable
class TTSProvider(Protocol):
    name: str
    sample_rate: int  # Hz of the PCM stream

    @property
    def enabled(self) -> bool: ...

    def stream_pcm(self, job: SynthesisJob) -> AsyncIterator[bytes]:
        """Yield little-endian int16 mono PCM chunks at `sample_rate`. Raise ProviderError on failure."""
        ...
