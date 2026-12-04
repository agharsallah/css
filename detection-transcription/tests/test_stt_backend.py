"""Which engine transcribes (STT_BACKEND), and the fallback to whisper. Offline: whisper and Scribe are faked,
so no model download and no API call. Run: python -m pytest tests -q (pytest is not in requirements.txt)."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import speech_in  # noqa: E402


class FakeWhisper:
    def __init__(self, *args, **kwargs):
        pass


class FakeScribe:
    def __init__(self, key, fail=False):
        self.fail, self.calls = fail, []

    def transcribe(self, audio, lang="de"):
        self.calls.append(lang)
        if self.fail:
            raise RuntimeError("Scribe 503")
        return f"scribe text ({lang})", 0.9, [{"word": "scribe", "p": 0.9, "start": 0.0, "end": 0.5}]


@pytest.fixture
def make_speech(monkeypatch, tmp_path):
    """A SpeechIn with whisper faked out: analyze() says German, transcribe() says whisper."""
    monkeypatch.setattr(speech_in, "WhisperModel", FakeWhisper)
    for var in ("STT_BACKEND", "STT_DE_BACKEND", "ELEVENLABS_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    def build(backend=None, key="k", fail=False, lang="de"):
        if backend:
            monkeypatch.setenv("STT_BACKEND", backend)
        import scribe_client

        monkeypatch.setattr(scribe_client, "api_key", lambda: key)
        monkeypatch.setattr(scribe_client, "ScribeClient", lambda k: FakeScribe(k, fail))
        s = speech_in.SpeechIn(device="cpu", dialect_classifier=False)
        s.analyze = lambda audio: (lang, 0.99, np.zeros(4, np.float32))
        s.transcribe = lambda audio, l: (f"whisper text ({l})", 0.8, [])
        return s

    return build


AUDIO = np.zeros(16000, np.float32)


def test_scribe_is_the_default(make_speech):
    s = make_speech()
    assert s.backend == "scribe" and s.remote_name.startswith("elevenlabs/")
    result = s.process(AUDIO)
    assert (result.transcript, result.model) == ("scribe text (de)", s.remote_name)


def test_scribe_transcribes_french_too(make_speech):
    s = make_speech(lang="fr")
    assert s.process(AUDIO).transcript == "scribe text (fr)"


def test_whisper_backend(make_speech):
    s = make_speech("whisper")
    result = s.process(AUDIO)
    assert s.remote is None and (result.transcript, result.model) == ("whisper text (de)", speech_in.MODEL_NAME)


def test_scribe_failure_falls_back_to_whisper(make_speech):
    s = make_speech(fail=True)
    result = s.process(AUDIO)
    assert result.transcript == "whisper text (de)"
    assert result.model == f"{speech_in.MODEL_NAME} ({s.remote_name} unavailable)"


def test_no_key_means_whisper(make_speech):
    s = make_speech(key=None)
    assert s.remote is None and s.process(AUDIO).transcript == "whisper text (de)"


def test_old_variable_name_still_works(monkeypatch):
    monkeypatch.delenv("STT_BACKEND", raising=False)
    monkeypatch.setenv("STT_DE_BACKEND", "whisper")
    assert speech_in.stt_backend() == "whisper"


def test_unknown_value_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("STT_BACKEND", "deepgram")
    assert speech_in.stt_backend() == speech_in.DEFAULT_STT_BACKEND


def test_new_name_wins_over_old(monkeypatch):
    monkeypatch.setenv("STT_BACKEND", "scribe")
    monkeypatch.setenv("STT_DE_BACKEND", "whisper")
    assert speech_in.stt_backend() == "scribe"


# ---------- amounts as Scribe writes them (read-back to the user) ----------


@pytest.mark.parametrize(
    ("token", "value"),
    [("2.500", 2500.0), ("1.200", 1200.0), ("1.000.000", 1000000.0), ("1'000", 1000.0), ("1’000", 1000.0),
     ("12.50", 12.5), ("12,50", 12.5), ("300", 300.0), ("10%", 10.0)],
)
def test_parse_amount(token, value):
    from confirm import parse_amount

    assert parse_amount(token) == value
