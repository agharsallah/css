"""Per-voice loudness correction on the int16 PCM stream.

ElevenLabs voices come out at very different speech levels: in research/synthetic-dialects (200 eleven_v4
clips) "Lea" needed +17 dB to reach -20 dBFS and "Thomas" -3 dB. Without a correction the caller hears a
20 dB jump when the voice changes. Each catalog voice carries the gain measured for it (`gain_db`); it is a
constant, so it can be applied chunk by chunk while streaming. Samples are clamped to int16, so a peak that
the gain pushes past full scale is clipped, not wrapped.
"""

import sys
from array import array
from collections.abc import AsyncIterator

INT16_MIN, INT16_MAX = -32768, 32767


def apply_gain(pcm: bytes, factor: float) -> bytes:
    """Scale little-endian int16 mono PCM by `factor`. `pcm` must hold whole samples."""
    samples = array("h", pcm)
    if sys.byteorder == "big":
        samples.byteswap()
    out = array("h", (max(INT16_MIN, min(INT16_MAX, round(s * factor))) for s in samples))
    if sys.byteorder == "big":
        out.byteswap()
    return out.tobytes()


async def with_gain(pcm: AsyncIterator[bytes], gain_db: float) -> AsyncIterator[bytes]:
    """Apply `gain_db` to a PCM stream. Keeps samples whole across chunks; 0 dB passes chunks through."""
    if gain_db == 0:
        async for chunk in pcm:
            yield chunk
        return
    factor = 10 ** (gain_db / 20)
    carry = b""
    async for chunk in pcm:
        data = carry + chunk
        cut = len(data) - (len(data) % 2)
        carry = data[cut:]
        if cut:
            yield apply_gain(data[:cut], factor)
