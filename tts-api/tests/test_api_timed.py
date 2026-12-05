"""POST /v1/speech/timed: PCM + word timings, with fake providers (no network)."""

import base64
import json

from conftest import PCM, FailingProvider, FakeProvider
from tts_api.audio.gain import apply_gain
from tts_api.core.errors import ProviderError
from tts_api.providers.base import TimedAudio

PROBLEM = "application/problem+json"
ALIGNMENT = {"characters": list("Si zahle 370 Franke."),
             "character_start_times_seconds": [i * 0.1 for i in range(20)],
             "character_end_times_seconds": [(i + 1) * 0.1 for i in range(20)]}


class TimedProvider(FakeProvider):
    """A provider with character timings (like ElevenLabs with-timestamps)."""

    def __init__(self, name: str, *, pcm: bytes = PCM, alignment: dict | None = ALIGNMENT, fail: bool = False):
        super().__init__(name)
        self.pcm, self.alignment, self.fail = pcm, alignment, fail

    async def synthesize_timed(self, job):
        self.jobs.append(job)
        if self.fail:
            raise ProviderError.upstream(self.name, internal="upstream exploded")
        return TimedAudio(self.pcm, self.alignment)


def providers(elevenlabs=None, piper=None) -> dict:
    return {"elevenlabs": elevenlabs or TimedProvider("elevenlabs"),
            "piper": piper or FakeProvider("piper", enabled=False)}


def audit_lines(settings) -> list[dict]:
    return [json.loads(line) for line in settings.audit_log_path.read_text(encoding="utf-8").splitlines()]


def test_timed_returns_pcm_word_timings_and_tts_headers(make_settings, make_client):
    client = make_client(make_settings(loudness_normalization=False), providers())

    r = client.post("/v1/speech/timed", json={"text": "Si zahle 370 Franke.", "locale": "gsw-BS"})

    assert r.status_code == 200 and r.headers["content-type"] == "application/json"
    body = r.json()
    assert base64.b64decode(body["audio_b64"]) == PCM
    assert (body["encoding"], body["sample_rate"], body["duration_ms"]) == ("pcm_s16le", 22050, 300)
    assert body["words"] == ["Si", "zahle", "370", "Franke."]
    assert body["wtimes"] == [0, 300, 900, 1300] and body["wdurations"] == [200, 500, 300, 700]
    assert len(body["wchars"]) == 4
    assert (r.headers["x-tts-provider"], r.headers["x-tts-locale-spoken"]) == ("elevenlabs", "gsw-BS")
    assert "content-disposition" not in r.headers


def test_provider_without_timings_gives_words_null(make_settings, make_client):
    plain = FakeProvider("elevenlabs")  # stream only, like Piper
    client = make_client(make_settings(loudness_normalization=False), providers(elevenlabs=plain))

    body = client.post("/v1/speech/timed", json={"text": "Grüezi"}).json()

    assert base64.b64decode(body["audio_b64"]) == PCM
    assert (body["words"], body["wtimes"], body["wdurations"], body["wchars"]) == (None, None, None, None)
    assert len(plain.jobs) == 1


def test_voice_gain_is_applied_to_the_timed_audio(make_settings, make_client):
    client = make_client(make_settings(), providers())

    r = client.post("/v1/speech/timed", json={"text": "Grüezi", "locale": "gsw-BS", "gender": "female",
                                              "professionalism": "casual"})

    assert r.headers["x-tts-voice"] == "el-lea-ch"  # catalog gain_db 17.2
    assert base64.b64decode(r.json()["audio_b64"]) == apply_gain(PCM, 10 ** (17.2 / 20))


def test_timed_fails_over_to_the_next_provider(make_settings, make_client):
    settings = make_settings(allow_non_commercial_voices=True, loudness_normalization=False)
    client = make_client(settings, providers(elevenlabs=TimedProvider("elevenlabs", fail=True),
                                             piper=FakeProvider("piper")))

    r = client.post("/v1/speech/timed", json={"text": "Grüezi", "locale": "gsw-ZH"})

    assert (r.status_code, r.headers["x-tts-provider"]) == (200, "piper")
    assert "provider_failed:elevenlabs" in r.headers["x-tts-fallbacks"]
    assert r.json()["words"] is None


def test_failed_timed_synthesis_is_a_502_problem_and_audited(make_settings, make_client):
    settings = make_settings()
    client = make_client(settings, providers(elevenlabs=FailingProvider("elevenlabs")))

    r = client.post("/v1/speech/timed", json={"text": "Hallo", "locale": "de-CH"})

    assert (r.status_code, r.headers["content-type"]) == (502, PROBLEM)
    [line] = audit_lines(settings)
    assert (line["mode"], line["status"], line["bytes"]) == ("timed", "error", 0)
    assert "upstream exploded" in line["error"]


def test_provider_returning_no_audio_is_a_502_problem(make_client):
    client = make_client(providers=providers(elevenlabs=TimedProvider("elevenlabs", pcm=b"")))

    r = client.post("/v1/speech/timed", json={"text": "Hallo"})

    assert (r.status_code, r.json()["type"]) == (502, "https://docs.tts-api.local/problems/provider-error")


def test_timed_is_audited_like_the_other_speech_endpoints_without_text(make_settings, make_client):
    settings = make_settings(loudness_normalization=False)
    client = make_client(settings, providers())

    r = client.post("/v1/speech/timed", json={"text": "Meine Nummer ist 756", "locale": "de-CH"})

    [line] = audit_lines(settings)
    assert "text" not in line
    assert {k: line[k] for k in ("request_id", "mode", "status", "provider", "locale_spoken", "chars", "bytes")} == {
        "request_id": r.headers["x-request-id"], "mode": "timed", "status": "ok", "provider": "elevenlabs",
        "locale_spoken": "de-CH", "chars": 20, "bytes": len(PCM)}


def test_rejected_timed_request_is_a_problem_and_audited(make_settings, make_client):
    settings = make_settings()

    r = make_client(settings, providers()).post("/v1/speech/timed", json={"text": "Hi", "locale": "de-AT"})

    assert (r.status_code, r.json()["type"]) == (422, "https://docs.tts-api.local/problems/unknown-locale")
    assert audit_lines(settings)[-1]["mode"] == "timed" and audit_lines(settings)[-1]["status"] == "rejected"


def test_timed_is_documented_under_the_speech_tag_with_problem_responses(make_client):
    spec = make_client().get("/openapi.json").json()

    op = spec["paths"]["/v1/speech/timed"]["post"]
    assert op["tags"] == ["Speech"]
    assert op["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/TimedSpeechOut"}
    assert {"401", "422", "429", "502", "503"} <= set(op["responses"])
