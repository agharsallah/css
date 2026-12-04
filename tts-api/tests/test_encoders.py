import io
import struct
import wave

from conftest import PCM, PCM_CHUNKS
from tts_api.audio.encoders import encode_file, encode_stream, wav_header
from tts_api.core.models import AudioFormat


async def pcm_stream(chunks=PCM_CHUNKS):
    for c in chunks:
        yield c


def parse_header(data: bytes) -> dict:
    riff, riff_size, wave_, fmt = struct.unpack("<4sI4s4s", data[:16])
    _, audio_fmt, channels, rate, byte_rate, align, bits = struct.unpack("<IHHIIHH", data[16:36])
    data_id, data_size = struct.unpack("<4sI", data[36:44])
    return {"ids": (riff, wave_, fmt, data_id), "riff_size": riff_size, "data_size": data_size,
            "pcm": audio_fmt, "channels": channels, "rate": rate, "byte_rate": byte_rate,
            "align": align, "bits": bits}


def test_wav_header_for_a_known_length_has_exact_sizes():
    h = parse_header(wav_header(16000, 1000))

    assert h == {"ids": (b"RIFF", b"WAVE", b"fmt ", b"data"), "riff_size": 1036, "data_size": 1000,
                 "pcm": 1, "channels": 1, "rate": 16000, "byte_rate": 32000, "align": 2, "bits": 16}


def test_wav_header_for_a_stream_uses_unknown_length_marker():
    h = parse_header(wav_header(22050, None))

    assert (h["riff_size"], h["data_size"], h["rate"]) == (0xFFFFFFFF, 0xFFFFFFFF, 22050)


async def test_wav_file_is_readable_and_contains_the_pcm_unchanged():
    data = await encode_file(pcm_stream(), AudioFormat.wav, 22050)

    with wave.open(io.BytesIO(data)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (22050, 1, 2)
        assert w.readframes(w.getnframes()) == PCM


async def test_wav_stream_is_unknown_length_header_followed_by_pcm():
    out = b"".join([c async for c in encode_stream(pcm_stream(), AudioFormat.wav, 22050)])

    assert out == wav_header(22050, None) + PCM


async def test_mp3_file_starts_with_a_frame_sync_or_id3_tag():
    data = await encode_file(pcm_stream(), AudioFormat.mp3, 22050)

    assert len(data) > 100
    assert data.startswith(b"ID3") or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0)


async def test_mp3_stream_and_file_produce_the_same_bytes():
    streamed = b"".join([c async for c in encode_stream(pcm_stream(), AudioFormat.mp3, 22050)])

    assert streamed == await encode_file(pcm_stream(), AudioFormat.mp3, 22050)
