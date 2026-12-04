"""PCM -> container encoders. Streaming-safe: each encoder consumes PCM chunks and yields encoded bytes."""

import struct
from collections.abc import AsyncIterator

import lameenc

from tts_api.core.models import AudioFormat

MEDIA_TYPES = {AudioFormat.mp3: "audio/mpeg", AudioFormat.wav: "audio/wav"}


def wav_header(sample_rate: int, data_len: int | None) -> bytes:
    """16-bit mono WAV header. data_len=None writes the 'unknown length' value used for streams."""
    size = 0xFFFFFFFF if data_len is None else data_len
    riff = 0xFFFFFFFF if data_len is None else 36 + data_len
    return (
        b"RIFF" + struct.pack("<I", riff) + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16)
        + b"data" + struct.pack("<I", size)
    )


async def encode_stream(pcm: AsyncIterator[bytes], fmt: AudioFormat, sample_rate: int) -> AsyncIterator[bytes]:
    """Encode while streaming. WAV uses an unknown-length header; players handle it."""
    if fmt == AudioFormat.wav:
        yield wav_header(sample_rate, None)
        async for chunk in pcm:
            yield chunk
        return
    enc = _mp3_encoder(sample_rate)
    async for chunk in pcm:
        out = enc.encode(chunk)
        if out:
            yield bytes(out)
    tail = enc.flush()
    if tail:
        yield bytes(tail)


async def encode_file(pcm: AsyncIterator[bytes], fmt: AudioFormat, sample_rate: int) -> bytes:
    """Encode a complete file (exact WAV header, for downloads)."""
    if fmt == AudioFormat.wav:
        data = b"".join([c async for c in pcm])
        return wav_header(sample_rate, len(data)) + data
    return b"".join([c async for c in encode_stream(pcm, fmt, sample_rate)])


def _mp3_encoder(sample_rate: int) -> lameenc.Encoder:
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)  # mono speech: 64 kbps is transparent
    enc.set_in_sample_rate(sample_rate)
    enc.set_channels(1)
    enc.set_quality(2)
    return enc
