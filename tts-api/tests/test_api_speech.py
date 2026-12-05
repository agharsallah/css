"""Speech endpoints end to end through the FastAPI app, with fake providers."""

import asyncio
import json
import re

import pytest

from conftest import PCM, PCM_CHUNKS, FailingProvider, FakeProvider
from tts_api.audio.encoders import wav_header
from tts_api.audio.gain import apply_gain
from tts_api.main import create_app
from tts_api.providers.registry import ProviderRegistry

PROBLEM = "application/problem+json"


def providers(elevenlabs=None, piper=None) -> dict:
    return {
        "elevenlabs": elevenlabs or FakeProvider("elevenlabs"),
        "piper": piper or FakeProvider("piper", enabled=False),
    }


def audit_lines(settings) -> list[dict]:
    return [json.loads(line) for line in settings.audit_log_path.read_text(encoding="utf-8").splitlines()]


def test_download_returns_wav_attachment_with_exact_header_and_tts_headers(make_settings, make_client):
    client = make_client(make_settings(loudness_normalization=False))

    r = client.post("/v1/speech", json={"text": "Grüezi", "locale": "de-CH", "gender": "male",
                                        "professionalism": "professional", "format": "wav"})

    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert r.content == wav_header(22050, len(PCM)) + PCM
    rid = r.headers["x-request-id"]
    assert r.headers["content-disposition"] == f'attachment; filename="tts-de-CH-{rid[:8]}.wav"'
    assert {k: r.headers[k] for k in ("x-tts-provider", "x-tts-voice", "x-tts-locale-requested",
                                      "x-tts-locale-spoken")} == {
        "x-tts-provider": "elevenlabs", "x-tts-voice": "el-thomas-ch",
        "x-tts-locale-requested": "de-CH", "x-tts-locale-spoken": "de-CH",
    }
    assert "x-tts-fallbacks" not in r.headers



def test_voice_gain_is_applied_to_the_audio_and_audited(make_settings, make_client):
    settings = make_settings()
    client = make_client(settings)

    r = client.post("/v1/speech", json={"text": "Grüezi", "locale": "gsw-BS", "gender": "female",
                                        "professionalism": "casual", "format": "wav"})

    assert r.headers["x-tts-voice"] == "el-lea-ch"  # catalog gain_db 17.2
    assert r.content == wav_header(22050, len(PCM)) + apply_gain(PCM, 10 ** (17.2 / 20))
    assert audit_lines(settings)[-1]["gain_db"] == 17.2


def test_loudness_normalization_can_be_switched_off(make_settings, make_client):
    settings = make_settings(loudness_normalization=False)

    r = make_client(settings).post("/v1/speech", json={"text": "Grüezi", "locale": "gsw-BS", "gender": "female",
                                                       "professionalism": "casual", "format": "wav"})

    assert r.content == wav_header(22050, len(PCM)) + PCM
    assert audit_lines(settings)[-1]["gain_db"] is None

def test_download_defaults_to_mp3(make_client):
    r = make_client().post("/v1/speech", json={"text": "Grüezi"})

    assert r.headers["content-type"] == "audio/mpeg"
    assert r.content[0] == 0xFF and r.content[1] & 0xE0 == 0xE0


def test_provider_receives_normalised_text_voice_language_and_style(make_client):
    el = FakeProvider("elevenlabs")
    client = make_client(providers=providers(elevenlabs=el))

    client.post("/v1/speech", json={"text": "  Bonjour \n  à tous ", "locale": "fr-CH", "gender": "male",
                                    "tone": "calm", "professionalism": "professional"})

    [job] = el.jobs
    assert (job.text, job.provider_voice_id, job.language) == ("Bonjour à tous", "UrmXiS7SMCsG30833AQb", "fr")
    assert job.params == {"stability": 0.9, "style": 0.0, "similarity_boost": 0.75, "speed": 0.892}
    assert job.dialect is False


def test_dialect_locale_marks_the_job_as_dialect_text(make_client):
    el = FakeProvider("elevenlabs")
    client = make_client(providers=providers(elevenlabs=el))

    client.post("/v1/speech", json={"text": "Dir zahlet zersch d Franchise.", "locale": "gsw-BE",
                                    "input_variety": "dialect"})

    [job] = el.jobs
    assert (job.language, job.dialect) == ("de", True)


def test_dialect_fallbacks_and_warnings_are_reported_in_headers(make_settings, make_client):
    client = make_client(make_settings(allow_non_commercial_voices=True),
                         providers(elevenlabs=FakeProvider("elevenlabs", enabled=False),
                                   piper=FakeProvider("piper")))

    r = client.post("/v1/speech", json={"text": "Ich cha nöd cho", "locale": "gsw-LU", "gender": "female"})

    assert r.status_code == 200
    assert r.headers["x-tts-provider"] == "piper"
    assert r.headers["x-tts-fallbacks"] == "provider_skipped:elevenlabs; gender:female->male"
    assert r.headers["x-tts-warnings"].startswith("negation-in-dialect:")


def test_stream_returns_wav_header_then_pcm_with_tts_headers(make_settings, make_client):
    client = make_client(make_settings(loudness_normalization=False))

    with client.stream("POST", "/v1/speech/stream",
                       json={"text": "Grüezi", "locale": "gsw-BE", "safe_mode": True, "format": "wav"}) as r:
        body = b"".join(r.iter_bytes())

    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert "content-disposition" not in r.headers
    assert body == wav_header(22050, None) + PCM
    assert (r.headers["x-tts-locale-requested"], r.headers["x-tts-locale-spoken"]) == ("gsw-BE", "de-CH")
    assert r.headers["x-tts-fallbacks"] == "safe_mode:gsw-BE->de-CH"


@pytest.mark.parametrize("path", ["/v1/speech", "/v1/speech/stream"])
def test_provider_failing_before_first_chunk_is_a_502_problem(make_client, path):
    client = make_client(providers=providers(elevenlabs=FailingProvider("elevenlabs")))

    r = client.post(path, json={"text": "Grüezi"}, headers={"X-Request-ID": "req-42"})

    assert r.status_code == 502
    assert r.headers["content-type"] == PROBLEM
    body = r.json()
    assert (body["type"], body["status"], body["request_id"]) == (
        "https://docs.tts-api.local/problems/provider-error", 502, "req-42")
    assert body["detail"] == "Upstream TTS provider failed (elevenlabs)."
    assert "upstream exploded" not in r.text


def test_provider_returning_no_audio_is_a_502_problem(make_client):
    client = make_client(providers=providers(elevenlabs=FakeProvider("elevenlabs", chunks=[])))

    r = client.post("/v1/speech", json={"text": "Grüezi"})

    assert (r.status_code, r.json()["type"]) == (502, "https://docs.tts-api.local/problems/provider-error")


@pytest.mark.parametrize(
    ("payload", "loc"),
    [
        ({"text": "Hi", "speed": 1.31}, ["body", "speed"]),
        ({"text": ""}, ["body", "text"]),
        ({"text": "a" * 10001}, ["body", "text"]),
        ({"text": "Hi", "format": "ogg"}, ["body", "format"]),
    ],
    ids=["speed-out-of-range", "empty-text", "text-over-schema-max", "unknown-format"],
)
def test_invalid_request_is_a_422_validation_problem(make_client, payload, loc):
    r = make_client().post("/v1/speech", json=payload)

    assert r.status_code == 422
    assert r.headers["content-type"] == PROBLEM
    body = r.json()
    assert body["type"] == "https://docs.tts-api.local/problems/validation-error"
    assert body["detail"] == "Request validation failed."
    assert [e["loc"] for e in body["errors"]] == [loc]
    assert body["request_id"] == r.headers["x-request-id"]


def test_unknown_locale_is_a_422_problem(make_client):
    r = make_client().post("/v1/speech", json={"text": "Hi", "locale": "de-AT"})

    assert (r.status_code, r.json()["type"]) == (422, "https://docs.tts-api.local/problems/unknown-locale")


def test_whitespace_only_text_is_a_422_empty_text_problem(make_client):
    r = make_client().post("/v1/speech", json={"text": " \n\t "})

    assert (r.status_code, r.json()["type"]) == (422, "https://docs.tts-api.local/problems/empty-text")


def test_unknown_route_and_wrong_method_are_problems(make_client):
    client = make_client()

    missing = client.get("/v1/nope")
    wrong_method = client.get("/v1/speech")

    assert (missing.status_code, missing.headers["content-type"]) == (404, PROBLEM)
    assert (wrong_method.status_code, wrong_method.headers["content-type"]) == (405, PROBLEM)
    assert missing.json()["request_id"] == missing.headers["x-request-id"]


def test_unexpected_exception_is_a_500_internal_error_problem(make_client):
    class Broken(FakeProvider):
        async def stream_pcm(self, job):
            raise RuntimeError("secret internals")
            yield b""

    client = make_client(providers=providers(elevenlabs=Broken("elevenlabs")), raise_server_exceptions=False)

    r = client.post("/v1/speech", json={"text": "Hi"})

    assert (r.status_code, r.headers["content-type"]) == (500, PROBLEM)
    assert r.json()["type"] == "https://docs.tts-api.local/problems/internal-error"
    assert "secret internals" not in r.text


def test_text_over_the_configured_limit_is_a_422_problem(make_settings, make_client):
    client = make_client(make_settings(max_text_chars=5))

    r = client.post("/v1/speech", json={"text": "abcdef"})

    assert (r.status_code, r.json()["type"]) == (422, "https://docs.tts-api.local/problems/text-too-long")


def test_no_enabled_provider_is_a_503_problem(make_client):
    client = make_client(providers=providers(elevenlabs=FakeProvider("elevenlabs", enabled=False)))

    r = client.post("/v1/speech", json={"text": "Hi", "locale": "de-CH"})

    assert (r.status_code, r.json()["type"]) == (503, "https://docs.tts-api.local/problems/provider-unavailable")


def test_dialect_with_only_non_commercial_voices_disabled_by_policy_is_a_422(make_client):
    client = make_client(providers=providers(elevenlabs=FakeProvider("elevenlabs", enabled=False),
                                             piper=FakeProvider("piper")))

    r = client.post("/v1/speech", json={"text": "Grüessech", "locale": "gsw-BE"})

    assert (r.status_code, r.json()["type"]) == (422, "https://docs.tts-api.local/problems/voice-not-found")


# --- runtime failover --------------------------------------------------------------------------------------


def failover_client(make_settings, make_client, *, allow_nc=True, piper=None):
    return make_client(make_settings(allow_non_commercial_voices=allow_nc),
                       providers(elevenlabs=FailingProvider("elevenlabs"), piper=piper or FakeProvider("piper")))


def test_auto_routing_fails_over_to_the_next_provider_before_audio_starts(make_settings, make_client):
    piper = FakeProvider("piper")
    client = failover_client(make_settings, make_client, piper=piper)

    r = client.post("/v1/speech", json={"text": "Grüezi", "locale": "gsw-ZH", "gender": "female",
                                        "format": "wav"})

    assert r.status_code == 200
    assert (r.headers["x-tts-provider"], r.headers["x-tts-voice"]) == ("piper", "piper-zh")
    assert "provider_failed:elevenlabs" in r.headers["x-tts-fallbacks"].split("; ")
    assert r.content == wav_header(22050, len(PCM)) + PCM
    [job] = piper.jobs
    assert (job.provider_voice_id, set(job.params)) == ("swissdial_zh", {"length_scale", "noise_scale",
                                                                         "noise_w_scale"})


def test_stream_fails_over_too(make_settings, make_client):
    client = failover_client(make_settings, make_client)

    with client.stream("POST", "/v1/speech/stream", json={"text": "Grüezi", "locale": "gsw-ZH"}) as r:
        b"".join(r.iter_bytes())

    assert (r.status_code, r.headers["x-tts-provider"]) == (200, "piper")


def test_forced_provider_does_not_fail_over(make_settings, make_client):
    piper = FakeProvider("piper")
    client = failover_client(make_settings, make_client, piper=piper)

    r = client.post("/v1/speech", json={"text": "Grüezi", "locale": "gsw-ZH", "provider": "elevenlabs"})

    assert (r.status_code, piper.jobs) == (502, [])


def test_failover_respects_the_licence_policy(make_settings, make_client):
    piper = FakeProvider("piper")
    client = failover_client(make_settings, make_client, allow_nc=False, piper=piper)

    r = client.post("/v1/speech", json={"text": "Grüezi", "locale": "gsw-ZH"})

    assert (r.status_code, piper.jobs) == (502, [])


def test_locale_with_a_single_provider_has_nothing_to_fail_over_to(make_settings, make_client):
    r = failover_client(make_settings, make_client).post("/v1/speech", json={"text": "Hallo", "locale": "de-CH"})

    assert r.status_code == 502


# --- audit -----------------------------------------------------------------------------------------------


def test_each_download_writes_one_audit_line_without_the_text(make_settings, make_client):
    settings = make_settings()
    client = make_client(settings)

    r = client.post("/v1/speech", json={"text": "Meine Nummer ist 756", "locale": "de-CH", "format": "wav"})

    [line] = audit_lines(settings)
    assert "text" not in line
    assert {k: line[k] for k in ("request_id", "mode", "status", "provider", "voice", "locale_spoken",
                                 "chars", "bytes", "error")} == {
        "request_id": r.headers["x-request-id"], "mode": "download", "status": "ok", "provider": "elevenlabs",
        "voice": r.headers["x-tts-voice"], "locale_spoken": "de-CH", "chars": 20, "bytes": len(r.content),
        "error": None,
    }


def test_audit_line_includes_text_when_explicitly_enabled(make_settings, make_client):
    settings = make_settings(audit_log_text=True)

    make_client(settings).post("/v1/speech", json={"text": "  Grüezi   mitenand "})

    assert [line["text"] for line in audit_lines(settings)] == ["Grüezi mitenand"]


def test_completed_stream_is_audited_with_bytes_sent(make_settings, make_client):
    settings = make_settings()
    client = make_client(settings)

    with client.stream("POST", "/v1/speech/stream", json={"text": "Hi", "format": "wav"}) as r:
        body = b"".join(r.iter_bytes())

    [line] = audit_lines(settings)
    assert (line["mode"], line["status"], line["bytes"]) == ("stream", "ok", len(body))


def test_failed_synthesis_is_audited_as_error(make_settings, make_client):
    settings = make_settings()
    client = make_client(settings, providers(elevenlabs=FailingProvider("elevenlabs")))

    client.post("/v1/speech/stream", json={"text": "Hi"})

    [line] = audit_lines(settings)
    assert (line["status"], line["bytes"]) == ("error", 0)
    assert "upstream exploded" in line["error"]


def test_stream_failing_after_first_chunk_is_audited_as_error(make_settings, make_client):
    settings = make_settings()
    client = make_client(settings, providers(elevenlabs=FailingProvider("elevenlabs", fail_after=1)),
                         raise_server_exceptions=False)

    with client.stream("POST", "/v1/speech/stream", json={"text": "Hi", "format": "wav"}) as r:
        status = r.status_code
        received = b""
        try:
            for chunk in r.iter_bytes():
                received += chunk
        except Exception:  # the transport may surface the aborted stream; the audit line is what matters
            pass

    [line] = audit_lines(settings)
    assert status == 200
    assert line["status"] == "error"
    assert "upstream exploded" in line["error"]
    assert line["bytes"] > 0


# --- request id ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("rid", ["abc-123_XYZ", "a" * 64])
def test_sane_caller_request_id_is_echoed(make_client, rid):
    r = make_client().get("/healthz", headers={"X-Request-ID": rid})

    assert r.headers["x-request-id"] == rid


@pytest.mark.parametrize("rid", ["bad id!", "a" * 65, "x\r\nSet-Cookie"], ids=["space", "too-long", "crlf"])
def test_unsafe_caller_request_id_is_replaced(make_client, rid):
    r = make_client().get("/healthz", headers={"X-Request-ID": rid.replace("\r\n", "%0d%0a")})

    assert re.fullmatch(r"[0-9a-f]{32}", r.headers["x-request-id"])


async def test_stream_abandoned_by_the_client_is_audited_as_aborted(make_settings):
    class Stalling(FakeProvider):
        async def stream_pcm(self, job):
            yield PCM_CHUNKS[0]
            await asyncio.Event().wait()  # upstream stalls; only a disconnect ends this request
            yield b""

    settings = make_settings()
    app = create_app(settings, ProviderRegistry({"elevenlabs": Stalling("elevenlabs"),
                                                 "piper": FakeProvider("piper", enabled=False)}))
    first_body = asyncio.Event()
    sent: list[dict] = []
    request_body = json.dumps({"text": "Hi", "format": "wav"}).encode()
    messages = iter([{"type": "http.request", "body": request_body, "more_body": False}])

    async def receive():
        message = next(messages, None)
        if message:
            return message
        await first_body.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)
        if message["type"] == "http.response.body" and message.get("body"):
            first_body.set()

    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
             "method": "POST", "scheme": "http", "path": "/v1/speech/stream", "raw_path": b"/v1/speech/stream",
             "query_string": b"", "root_path": "", "headers": [(b"content-type", b"application/json")],
             "client": ("127.0.0.1", 5000), "server": ("testserver", 80)}

    await asyncio.wait_for(app(scope, receive, send), timeout=5)

    [line] = audit_lines(settings)
    assert sent[0]["status"] == 200
    assert (line["mode"], line["status"]) == ("stream", "aborted")
