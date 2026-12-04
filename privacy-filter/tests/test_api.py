"""The HTTP interface and the hand-over from speech-to-text (detection-transcription)."""

import logging

import pytest
from fastapi.testclient import TestClient

from privacy_filter import anonymize, api, filter_request
from privacy_filter.api import app

# What detection-transcription's SpeechInResult.to_response() sends (abridged), as the orchestrator receives it.
SPEECH_IN_RESPONSE = {
    "trace_id": "a1b2",
    "text": "Meine AHV-Nummer ist 756.9217.0769.85 und die Rechnung ist 1000 Franken.",
    "language": "de",
    "dialect": {"tag": "BS", "label": "Basel", "confidence": 0.82, "source": "classifier", "use_for_voice": True},
    "stt": {"model": "whisper-large-v3", "confidence": 0.91, "language_confidence": 0.99, "duration_s": 6.2},
    "needs_confirmation": False,
    "words": [{"w": "Meine", "p": 0.99}],
    "read_back": {"amounts": ["1000 Franken"], "uncertain": False},
}


@pytest.fixture(autouse=True)
def regex_only(monkeypatch):
    """No Apertus in these tests: they check the plumbing, not the detection."""
    monkeypatch.setattr(anonymize, "default_detector", lambda: None)
    monkeypatch.setattr(api, "default_detector", lambda: None)


def test_speech_in_response_can_be_sent_as_is():
    response = TestClient(app).post("/anonymize", json=SPEECH_IN_RESPONSE)
    assert response.status_code == 200
    body = response.json()
    assert body["clean_text"] == "Meine AHV-Nummer ist [AHV_1] und die Rechnung ist 1000 Franken."
    assert body["language"] == "de" and body["trace_id"] == "a1b2"
    assert body["pii_found"] and body["categories"] == ["AHV"]


@pytest.mark.parametrize("field", ["lang", "language"])
def test_language_under_either_name(field):
    body = TestClient(app).post("/anonymize", json={"text": "Bonjour", field: "fr"}).json()
    assert body["language"] == "fr" and body["trace_id"] is None


def test_language_defaults_to_german():
    assert TestClient(app).post("/anonymize", json={"text": "Hallo"}).json()["language"] == "de"


def test_missing_text_is_rejected():
    assert TestClient(app).post("/anonymize", json={"language": "de"}).status_code == 422


def test_filter_request_from_python_takes_a_dict():
    result = filter_request(SPEECH_IN_RESPONSE)
    assert result.trace_id == "a1b2" and "[AHV_1]" in result.clean_text


def test_one_log_line_per_request_without_text(caplog):
    caplog.set_level(logging.INFO, logger="privacy_filter")
    filter_request(SPEECH_IN_RESPONSE)
    assert "trace_id=a1b2" in caplog.text and "categories=AHV" in caplog.text
    assert "756" not in caplog.text and "Franken" not in caplog.text


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok", "llm_configured": False}
