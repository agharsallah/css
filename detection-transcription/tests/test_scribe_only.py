"""STT_BACKEND=scribe-only: ElevenLabs Scribe does transcription AND language ID; no local model is loaded.

Offline: Scribe's HTTP answer is faked (ScribeClient._post returns a canned Scribe response), whisper and the
dialect classifier are made to fail if anything touches them. Run: python -m pytest tests -q
"""

import asyncio
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import dialect_id  # noqa: E402
import scribe_client  # noqa: E402
import speech_in  # noqa: E402
from css_config import locales  # noqa: E402

AUDIO = np.zeros(16000, np.float32)


def scribe_answer(text: str, language_code: str = "deu", probability: float = 0.97,
                  logprobs: dict[str, float] | None = None) -> dict:
    """A Scribe /v1/speech-to-text body: words and spacing, a log-probability per word."""
    logprobs = logprobs or {}
    words, t = [], 0.0
    for i, token in enumerate(text.split()):
        if i:
            words.append({"text": " ", "type": "spacing", "start": t, "end": t})
        words.append({"text": token, "type": "word", "start": t, "end": t + 0.3,
                      "logprob": logprobs.get(token, -0.01)})
        t += 0.35
    return {"language_code": language_code, "language_probability": probability, "text": text, "words": words}


class NoLocalModel:
    def __init__(self, *args, **kwargs):
        raise AssertionError("scribe-only must not load a local model")


@pytest.fixture
def scribe_only(monkeypatch):
    """build(answer, key="k", fail=False) -> (SpeechIn in scribe-only mode, list of language codes sent to Scribe)."""
    monkeypatch.setenv("STT_BACKEND", "scribe-only")
    monkeypatch.delenv("STT_DE_BACKEND", raising=False)
    monkeypatch.setattr(speech_in, "WhisperModel", NoLocalModel)
    monkeypatch.setattr(dialect_id.DialectClassifier, "load", classmethod(lambda cls, *a, **k: NoLocalModel()))

    def build(answer: dict | None = None, key: str | None = "k", fail: bool = False):
        sent: list[str | None] = []

        def post(self, data, lang, filename="audio.wav"):
            sent.append(scribe_client.LANGUAGES.get(lang, lang) if lang else None)
            if fail:
                raise RuntimeError("Scribe 503: service unavailable")
            return answer

        monkeypatch.setattr(scribe_client, "api_key", lambda: key)
        monkeypatch.setattr(scribe_client.ScribeClient, "_post", post)
        return speech_in.SpeechIn(), sent

    return build


def test_scribe_only_is_a_backend(monkeypatch):
    monkeypatch.setenv("STT_BACKEND", "scribe-only")
    assert speech_in.stt_backend() == "scribe-only"


def test_no_local_model_is_loaded(scribe_only):
    s, _ = scribe_only(scribe_answer("Was ist die Franchise?"))
    assert s.model is None and s.dialects is None
    assert s.remote is not None and s.remote_name.startswith("elevenlabs/")


def test_language_comes_from_scribe_without_a_hint(scribe_only):
    s, sent = scribe_only(scribe_answer("Was isch d Franchise?", "deu", 0.93))
    body = s.process(AUDIO).to_response()
    assert sent == [None]  # Scribe detects the language itself
    assert body["language"] == "de" and body["stt"]["language_confidence"] == 0.93
    assert body["stt"]["model"] == s.remote_name


def test_swiss_german_without_a_hint_is_region_unknown(scribe_only):
    s, _ = scribe_only(scribe_answer("Was isch d Franchise?", "deu"))
    body = s.process(AUDIO).to_response()
    unknown = locales.unknown_dialect()
    assert body["locale"] == unknown and body["dialect"]["locale"] == unknown
    assert body["dialect"]["source"] == "fallback" and body["dialect"]["use_for_voice"] is False
    assert body["dialect"]["id"] == locales.get(unknown).id


def test_the_dialect_hint_gives_the_region_and_the_language(scribe_only):
    s, sent = scribe_only(scribe_answer("Was isch d Franchise?", "deu"))
    body = s.process(AUDIO, dialect_hint="Bern").to_response()
    assert sent == ["deu"]  # the picker fixes the language: Scribe is told
    assert body["locale"] == "gsw-BE" and body["dialect"]["source"] == "ui"
    assert body["dialect"]["use_for_voice"] is True
    assert body["language"] == "de" and body["stt"]["language_confidence"] == 1.0


def test_french_is_detected_and_mapped_through_the_config(scribe_only):
    s, _ = scribe_only(scribe_answer("Qu'est-ce que la franchise ?", "fra", 0.99))
    body = s.process(AUDIO).to_response()
    assert body["language"] == "fr" and body["locale"] == locales.for_language("fr")
    assert body["dialect"]["source"] == "language"


def test_a_language_hint_is_passed_to_scribe(scribe_only):
    s, sent = scribe_only(scribe_answer("Qu'est-ce que la franchise ?", "fra"))
    body = s.process(AUDIO, lang_hint="fr-CH").to_response()
    assert sent == ["fra"] and body["language"] == "fr" and body["stt"]["language_confidence"] == 1.0


@pytest.mark.parametrize("code", ["gsw", "ltz", "nld", "de"])
def test_swiss_german_look_alikes_fold_into_german(scribe_only, code):
    s, _ = scribe_only(scribe_answer("Mini Franchise isch 300 Franke.", code, 0.8))
    body = s.process(AUDIO).to_response()
    assert body["language"] == "de" and body["locale"] == locales.unknown_dialect()


def test_a_language_the_bot_does_not_serve_asks_for_confirmation(scribe_only):
    s, _ = scribe_only(scribe_answer("Qual é a franquia?", "por", 0.95))
    body = s.process(AUDIO).to_response()
    assert body["language"] in speech_in.SUPPORTED
    assert body["stt"]["language_confidence"] == 0.0 and body["needs_confirmation"] is True


def test_unsure_language_id_asks_for_confirmation(scribe_only):
    s, _ = scribe_only(scribe_answer("Was ist die Franchise?", "deu", 0.4))
    assert s.process(AUDIO).to_response()["needs_confirmation"] is True


def test_word_confidence_and_read_back_come_from_scribe_logprobs(scribe_only):
    text = "Meine Franchise ist 300 Franken, die Rechnung 1.000 Franken."
    s, _ = scribe_only(scribe_answer(text, "deu", 0.99, logprobs={"300": math.log(0.3)}))
    body = s.process(AUDIO, dialect_hint="gsw-BS").to_response()
    words = {w["word"]: w for w in body["words"]}
    assert words["300"]["p"] == 0.3 and words["300"]["flag"] == "low"
    assert words["Meine"]["flag"] is None
    amounts = {it["value"] for it in body["read_back"]["items"] if it["type"] == "amount"}
    assert amounts == {300.0, 1000.0}  # Scribe's "1.000" is a thousand
    assert body["read_back"]["uncertain"] is True and body["needs_confirmation"] is True


def test_sure_transcript_needs_no_confirmation(scribe_only):
    s, _ = scribe_only(scribe_answer("Meine Franchise ist 300 Franken.", "deu", 0.99))
    assert s.process(AUDIO, dialect_hint="gsw-LU").to_response()["needs_confirmation"] is False


def test_scribe_down_is_unavailable_not_whisper(scribe_only):
    s, _ = scribe_only(fail=True)
    with pytest.raises(speech_in.SttUnavailable):
        s.process(AUDIO)


def test_no_key_is_unavailable(scribe_only):
    s, sent = scribe_only(scribe_answer("x"), key=None)
    assert s.remote is None
    with pytest.raises(speech_in.SttUnavailable):
        s.process(AUDIO)
    assert sent == []


def test_runs_without_faster_whisper_installed():
    """A scribe-only deployment needs neither faster-whisper nor ctranslate2 (no whisper download)."""
    code = ("import sys; sys.modules['faster_whisper'] = None; sys.modules['ctranslate2'] = None; "
            f"sys.path.insert(0, {str(SRC)!r}); import speech_in, server; "
            "assert speech_in.WhisperModel is None; print('ok')")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip().endswith("ok")


# ---------- the HTTP service (called through ASGI directly: no httpx needed) ----------


def wav_bytes(seconds: float = 1.0) -> bytes:
    return scribe_client.wav_bytes(np.full(int(16000 * seconds), 0.1, np.float32))


def call(app, method: str, path: str, body: bytes = b"", headers: dict | None = None, query: str = ""):
    """One request through the ASGI app; returns (status, JSON body)."""
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    raw.append((b"content-length", str(len(body)).encode()))
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "path": path,
             "raw_path": path.encode(), "query_string": query.encode(), "headers": raw, "scheme": "http",
             "server": ("test", 80), "client": ("test", 1), "root_path": ""}
    sent = {"body": False}
    out: dict = {"status": None, "body": b""}

    async def receive():
        if not sent["body"]:
            sent["body"] = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    return out["status"], json.loads(out["body"])


@pytest.fixture
def server_with(monkeypatch):
    import server

    def install(speech):
        monkeypatch.setitem(server.state, "speech", speech)
        return server.app

    return install


def test_server_transcribes_with_scribe_only(scribe_only, server_with):
    s, _ = scribe_only(scribe_answer("Was isch d Franchise?", "deu", 0.95))
    status, body = call(server_with(s), "POST", "/v1/speech-in", wav_bytes(), {"content-type": "audio/wav"})
    assert status == 200 and body["language"] == "de" and body["locale"] == locales.unknown_dialect()


def test_server_answers_503_when_scribe_is_down(scribe_only, server_with):
    s, _ = scribe_only(fail=True)
    status, body = call(server_with(s), "POST", "/v1/speech-in", wav_bytes(), {"content-type": "audio/wav"})
    assert status == 503 and "error" in body


def test_health_says_scribe_and_no_local_model(scribe_only, server_with):
    s, _ = scribe_only(scribe_answer("x"))
    status, body = call(server_with(s), "GET", "/health")
    assert status == 200 and body["stt_backend"] == "scribe-only"
    assert body["model"] == s.remote_name and body["language_id"] == s.remote_name
    assert body["transcription"] == {lang: s.remote_name for lang in sorted(speech_in.SUPPORTED)}
    assert body["dialect_classifier"] is False


def test_health_is_503_without_a_key(scribe_only, server_with):
    s, _ = scribe_only(key=None)
    status, body = call(server_with(s), "GET", "/health")
    assert status == 503 and body["status"] == "no_stt"
