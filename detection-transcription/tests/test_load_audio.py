"""load_audio decodes what browsers record: webm/opus (Chrome, Firefox) and fragmented mp4/aac (Safari's
MediaRecorder), from bytes as the HTTP service receives them. The clips are encoded here with PyAV (no files, no
model). Run: python -m pytest tests -q"""

import io
import sys
from pathlib import Path

import av
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import speech_in  # noqa: E402

SECONDS = 1.5


def encode(container: str, codec: str, rate: int, options: dict | None = None) -> bytes:
    """A 440 Hz tone, mono, in the given container and codec, as a browser would upload it."""
    out = io.BytesIO()
    with av.open(out, mode="w", format=container, options=options or {}) as c:
        stream = c.add_stream(codec, rate=rate, layout="mono")
        t = np.arange(int(rate * SECONDS)) / rate
        pcm = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        frame_size = stream.codec_context.frame_size or 1024
        for start in range(0, len(pcm), frame_size):
            chunk = pcm[start:start + frame_size]
            frame = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="flt", layout="mono")
            frame.sample_rate = rate
            for packet in stream.encode(frame):
                c.mux(packet)
        for packet in stream.encode(None):
            c.mux(packet)
    return out.getvalue()


@pytest.mark.parametrize(("name", "container", "codec", "rate", "options"), [
    ("chrome webm/opus", "webm", "libopus", 48000, None),
    ("safari mp4/aac", "mp4", "aac", 44100, {"movflags": "frag_keyframe+empty_moov+default_base_moof"}),
    ("wav", "wav", "pcm_s16le", 16000, None),
])
def test_browser_recordings_decode_to_16k_mono(name, container, codec, rate, options):
    data = encode(container, codec, rate, options)

    audio = speech_in.load_audio(data)

    assert audio.dtype == np.float32 and audio.ndim == 1
    assert abs(len(audio) / speech_in.SAMPLE_RATE - SECONDS) < 0.1, name  # whole clip, resampled to 16 kHz
    assert 0.1 < float(np.abs(audio).max()) <= 1.0, name  # the tone, not silence


def test_bytes_that_are_not_audio_raise():
    with pytest.raises(Exception):  # noqa: B017 - PyAV raises several types; the server maps any to 400
        speech_in.load_audio(b"not audio at all")
