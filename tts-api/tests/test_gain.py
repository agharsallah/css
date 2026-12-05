"""Per-voice loudness correction on the PCM stream."""

import struct

import pytest

from tts_api.audio.gain import apply_gain, with_gain


def pcm(*samples: int) -> bytes:
    return struct.pack(f"<{len(samples)}h", *samples)


def samples(data: bytes) -> list[int]:
    return list(struct.unpack(f"<{len(data) // 2}h", data))


async def stream(*chunks: bytes):
    for c in chunks:
        yield c


async def collect(it) -> bytes:
    return b"".join([c async for c in it])


def test_gain_scales_samples_and_rounds():
    assert samples(apply_gain(pcm(1000, -1000, 3, 0), 2.0)) == [2000, -2000, 6, 0]
    assert samples(apply_gain(pcm(1000, -1001), 0.5)) == [500, -500]


def test_gain_clips_at_full_scale_instead_of_wrapping():
    assert samples(apply_gain(pcm(20000, -20000, 32767), 4.0)) == [32767, -32768, 32767]


async def test_zero_db_passes_chunks_through_untouched():
    chunks = [pcm(1, 2), b"\x03", b"\x00"]

    assert [c async for c in with_gain(stream(*chunks), 0)] == chunks


async def test_stream_gain_keeps_samples_whole_across_odd_chunk_boundaries():
    data = pcm(100, -200, 300, 4000)
    odd_chunks = [data[:3], data[3:4], data[4:7], data[7:]]

    out = await collect(with_gain(stream(*odd_chunks), 6.0206))  # +6.02 dB = x2

    assert samples(out) == [200, -400, 600, 8000]


@pytest.mark.parametrize(("gain_db", "factor"), [(-6.0206, 0.5), (17.2, 10 ** (17.2 / 20))])
async def test_stream_gain_matches_the_db_factor(gain_db, factor):
    out = await collect(with_gain(stream(pcm(1000)), gain_db))

    assert samples(out) == [round(1000 * factor)]
