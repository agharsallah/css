"""POST /v1/transcribe, POST /v1/speech and one trace across transcribe -> turn -> speech, with fake services."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from orchestrator.api import create_app

from fakes import AUDIO_CHUNKS, FakeChain

WEBM = b"\x1aE\xdf\xa3" + bytes(200)  # EBML magic: what Chrome's MediaRecorder sends (audio/webm;codecs=opus)
MP4 = b"\x00\x00\x00\x1cftypM4A " + bytes(200)  # Safari's MediaRecorder (audio/mp4, AAC)
WAV = b"RIFF" + bytes(200)
TRANSCRIPT = "Ich habe eine Rechnung von 1000 Franken, meine Franchise ist 300."


@pytest.fixture
def api(settings, chain):
    with TestClient(create_app(settings, chain.transports())) as client:
        yield client


def upload(api, audio: bytes = WEBM, mime: str = "audio/webm;codecs=opus", **fields):
    return api.post("/v1/transcribe", files={"audio": ("rec.webm", audio, mime)}, data=fields)


def speech_in_params(chain: FakeChain) -> dict[str, str]:
    """The query string Speech-in received on its last call."""
    return chain.last_speech_in_params


@pytest.fixture(autouse=True)
def _record_speech_in_params(chain):
    original = chain.speech_in

    def responder(request: httpx.Request):
        chain.last_speech_in_params = dict(request.url.params)
        chain.last_speech_in_type = request.headers.get("content-type")
        return original(request)

    chain.speech_in = responder


# ------------------------------------------------------------------------------------------------- transcribe
@pytest.mark.parametrize(("audio", "mime"), [(WEBM, "audio/webm;codecs=opus"), (MP4, "audio/mp4"),
                                             (WAV, "audio/wav")])
def test_transcribe_relays_the_recording_and_returns_speech_in_body_with_ids(api, chain, audio, mime):
    r = upload(api, audio, mime, dialect="Basel", session_id="conv-1", trace_id="turn-1")

    assert r.status_code == 200
    body = r.json()
    assert body["text"] == TRANSCRIPT and body["locale"] == "gsw-BS" and body["dialect"]["source"] == "picker"
    assert (body["trace_id"], body["session_id"]) == ("turn-1", "conv-1")
    assert body["read_back"]["facts"] and body["needs_confirmation"] is False and body["words"]
    assert chain.audio_received == [audio]  # the bytes as recorded, not re-encoded
    assert chain.last_speech_in_type == mime
    assert speech_in_params(chain) == {"dialect": "gsw-BS", "trace_id": "turn-1"}  # hint resolved, any spelling


def test_transcribe_accepts_a_raw_body_with_query_hints(api, chain):
    r = api.post("/v1/transcribe?lang=fr-CH", content=WAV, headers={"Content-Type": "audio/wav"})

    assert r.status_code == 200 and r.json()["trace_id"]
    assert chain.audio_received == [WAV]
    assert speech_in_params(chain)["lang"] == "fr"


def test_transcribe_trace_has_no_audio_and_no_text(api):
    trace_id = upload(api, trace_id="turn-2").json()["trace_id"]

    trace = api.get(f"/v1/traces/{trace_id}").json()
    assert trace["phase"] == "speech_in" and [s["name"] for s in trace["spans"]] == ["speech_in"]
    detail = trace["spans"][0]["detail"]
    assert detail["locale"] == "gsw-BS" and detail["duration_s"] == 3.1 and detail["stt_confidence"] == 0.82
    dumped = json.dumps(trace)
    assert "Rechnung" not in dumped and "Franchise" not in dumped  # neither the transcript nor its words


@pytest.mark.parametrize(("setup", "code", "status", "kind"), [
    (lambda c: c.down.add("speech_in"), "speech_in_unavailable", 503, "unreachable"),
    (lambda c: setattr(c, "speech_in", lambda r: httpx.Response(503, json={"error": "model is still loading"})),
     "speech_in_unavailable", 503, "http_5xx"),
    (lambda c: setattr(c, "speech_in", lambda r: httpx.Response(400, json={"error": "shorter than 0.3 s"})),
     "not_understood", 422, "http_4xx"),
    (lambda c: setattr(c, "speech_in", lambda r: httpx.Response(413, json={"error": "audio is 75 s"})),
     "not_understood", 422, "http_4xx"),
    (lambda c: setattr(c, "speech_in", lambda r: {**_body(r), "text": "  "}), "not_understood", 422,
     "empty_transcript"),
    (lambda c: setattr(c, "speech_in", lambda r: {"text": "no locale"}), "speech_in_unavailable", 503,
     "bad_response"),
])
def test_transcribe_failures_return_a_code_and_are_traced(api, chain, setup, code, status, kind):
    setup(chain)

    r = upload(api, trace_id="turn-x", session_id="conv-x")

    assert r.status_code == status
    error = r.json()["error"]
    assert (error["code"], error["step"], error["kind"]) == (code, "speech_in", kind)
    assert (error["trace_id"], error["session_id"]) == ("turn-x", "conv-x")
    trace = api.get("/v1/traces/turn-x").json()
    assert trace["phase"] == "speech_in" and trace["ok"] is False and trace["result"]["error"]["code"] == code


def _body(request: httpx.Request) -> dict:
    from fakes import transcript
    return transcript(request)


def test_empty_or_missing_audio_is_not_understood_without_calling_speech_in(api, chain):
    assert upload(api, audio=b"").json()["error"]["code"] == "not_understood"
    r = api.post("/v1/transcribe", data={"lang": "de"}, files={"other": ("x", b"x")})
    assert r.status_code == 422 and r.json()["error"]["kind"] == "empty_audio"
    assert chain.audio_received == []


def test_recording_over_the_upload_limit_is_refused_before_speech_in(settings, chain):
    settings.max_upload_bytes = 100
    with TestClient(create_app(settings, chain.transports())) as client:
        r = client.post("/v1/transcribe", content=WAV, headers={"Content-Type": "audio/wav"})
    assert (r.status_code, r.json()["error"]["kind"]) == (422, "too_large")
    assert chain.audio_received == []


@pytest.mark.parametrize("fields", [{"dialect": "Klingonisch"}, {"lang": "xx"}, {"trace_id": "bad id"}])
def test_bad_hints_are_a_422_validation_error(api, chain, fields):
    r = upload(api, **fields)
    assert r.status_code == 422 and "detail" in r.json()
    assert chain.audio_received == []


def test_a_refused_connection_is_retried_once_with_the_whole_recording(settings, chain):
    transports = chain.transports()
    real, attempts = transports["speech_in"], []

    async def flaky(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ConnectError("refused", request=request)
        return await real.handle_async_request(request)

    transports["speech_in"] = httpx.MockTransport(flaky)
    big = WEBM + bytes(300_000)  # several read chunks
    with TestClient(create_app(settings, transports)) as client:
        r = client.post("/v1/transcribe", files={"audio": ("rec.webm", big, "audio/webm")})
    assert r.status_code == 200 and len(attempts) == 2
    assert chain.audio_received == [big]


# ----------------------------------------------------------------------------------------------------- speech
def test_speech_streams_the_audio_through_with_tts_headers(api, chain):
    with api.stream("POST", "/v1/speech", json={"text": "Die Franchise ist 300 Franken.", "locale": "de-CH",
                                                "trace_id": "turn-3"}) as r:
        audio = b"".join(r.iter_bytes())
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert audio == b"".join(AUDIO_CHUNKS)
    assert (r.headers["x-tts-provider"], r.headers["x-tts-locale-spoken"]) == ("elevenlabs", "de-CH")
    assert r.headers["x-trace-id"] == "turn-3"
    [sent] = chain.bodies("tts", "/v1/speech/stream")
    assert {k: sent[k] for k in ("locale", "input_variety", "tone", "professionalism", "safe_mode", "format")} == {
        "locale": "de-CH", "input_variety": "standard", "tone": "neutral", "professionalism": "standard",
        "safe_mode": False, "format": "mp3"}
    span = api.get("/v1/traces/turn-3").json()["spans"][0]
    assert span["name"] == "tts" and span["ok"] and span["detail"]["bytes"] == len(audio)
    assert span["detail"]["voice"] == "el-lea-ch" and "Franchise" not in json.dumps(span)


def test_style_tts_is_mapped_to_the_tts_fields(api, chain):
    style = {"tts": {"tone": "serious", "professionalism": "professional", "safe_mode": True},
             "avatar": {"mood": "concerned", "gesture": "none"}}
    api.post("/v1/speech", json={"text": "Rufen Sie sofort 144 an.", "locale": "de-CH", "style": style,
                                 "format": "wav", "gender": "female"})
    [sent] = chain.bodies("tts", "/v1/speech/stream")
    assert {k: sent[k] for k in ("tone", "professionalism", "safe_mode", "format", "gender")} == {
        "tone": "serious", "professionalism": "professional", "safe_mode": True, "format": "wav", "gender": "female"}


def test_dialect_is_spoken_only_when_the_turn_rendered_it(api, chain):
    turn = api.post("/v1/turn", json={"text": "Was isch d Franchise?", "locale": "gsw-BS"}).json()
    assert turn["speech_locale_used"] == "gsw-BS"  # the fake answer-engine rendered the dialect

    api.post("/v1/speech", json={"text": turn["speech_text"], "locale": "gsw-BS", "trace_id": turn["trace_id"]})
    api.post("/v1/speech", json={"text": "Was isch d Franchise?", "locale": "gsw-BS", "trace_id": "no-such-turn"})
    api.post("/v1/speech", json={"text": "Was isch d Franchise?", "locale": "gsw-BS"})

    rendered, unknown, without = chain.bodies("tts", "/v1/speech/stream")
    assert (rendered["locale"], rendered["input_variety"]) == ("gsw-BS", "dialect")
    for sent in (unknown, without):  # no proof the text is dialect: the safe fallback, as Standard German
        assert (sent["locale"], sent["input_variety"]) == ("de-CH", "standard")


def test_answer_that_fell_back_to_standard_german_is_never_spoken_in_dialect(api, chain):
    def fell_back(body):
        from fakes import answer_result
        return {**answer_result(body), "speech_locale_used": "de-CH", "fallback": True}

    chain.answer = fell_back
    turn = api.post("/v1/turn", json={"text": "Was isch d Franchise?", "locale": "gsw-BE"}).json()
    api.post("/v1/speech", json={"text": turn["speech_text"], "locale": "gsw-BE", "trace_id": turn["trace_id"]})
    [sent] = chain.bodies("tts", "/v1/speech/stream")
    assert (sent["locale"], sent["input_variety"]) == ("de-CH", "standard")


def test_timed_speech_returns_pcm_and_word_timings(api, chain):
    r = api.post("/v1/speech", json={"text": "Si zahle 370 Franke.", "locale": "de-CH", "timed": True,
                                     "trace_id": "turn-4", "session_id": "conv-4"})
    assert r.status_code == 200
    body = r.json()
    assert body["words"] == ["Si", "zahle", "370", "Franke."] and body["wtimes"] == [0, 200, 450, 700]
    assert (body["sample_rate"], body["locale"], body["voice"]) == (22050, "de-CH", "el-lea-ch")
    assert (body["trace_id"], body["session_id"]) == ("turn-4", "conv-4")
    assert chain.bodies("tts", "/v1/speech/timed")
    span = api.get("/v1/traces/turn-4").json()["spans"][0]
    assert (span["name"], span["detail"]["words"], span["detail"]["duration_ms"]) == ("tts", 4, 900)


@pytest.mark.parametrize("timed", [False, True])
def test_tts_down_is_tts_unavailable_and_the_turn_stays_ok(api, chain, timed):
    turn = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "de-CH"}).json()
    chain.down.add("tts")

    r = api.post("/v1/speech", json={"text": turn["speech_text"], "locale": "de-CH", "trace_id": turn["trace_id"],
                                     "session_id": turn["session_id"], "timed": timed})

    assert r.status_code == 503
    assert r.json() == {"error": {"code": "tts_unavailable", "step": "tts", "kind": "unreachable", "status": None,
                                  "trace_id": turn["trace_id"], "session_id": turn["session_id"]}}
    trace = api.get(f"/v1/traces/{turn['trace_id']}").json()
    assert trace["ok"] is True and trace["phase"] == "turn+tts"  # the text answer stands
    assert trace["spans"][-1]["name"] == "tts" and trace["spans"][-1]["error"] == "unreachable"


def test_tts_rejecting_the_request_is_tts_unavailable_with_its_status(api, chain):
    chain.tts_timed = lambda body: httpx.Response(422, json={"type": "unknown-locale"})
    r = api.post("/v1/speech", json={"text": "Hallo", "timed": True})
    assert r.status_code == 503 and r.json()["error"]["kind"] == "http_4xx" and r.json()["error"]["status"] == 422


def test_speech_validation(api):
    assert api.post("/v1/speech", json={"text": ""}).status_code == 422
    assert api.post("/v1/speech", json={"text": "x", "format": "ogg"}).status_code == 422
    assert api.post("/v1/speech", content='{"text":"Hallo"}',  # curl -d: form Content-Type, JSON body
                    headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 200


# ------------------------------------------------------------------------------------- one trace, three calls
def test_one_trace_runs_from_speech_in_through_the_turn_to_tts(api):
    heard = upload(api, dialect="gsw-BS", session_id="conv-5").json()
    turn = api.post("/v1/turn", json={"text": heard["text"], "locale": heard["locale"], "input_mode": "voice",
                                      "dialect": heard["dialect"], "trace_id": heard["trace_id"],
                                      "session_id": "conv-5"}).json()
    with api.stream("POST", "/v1/speech", json={"text": turn["speech_text"], "locale": turn["speech_locale_used"],
                                                "trace_id": turn["trace_id"], "session_id": "conv-5"}) as r:
        b"".join(r.iter_bytes())

    trace = api.get(f"/v1/traces/{heard['trace_id']}").json()
    top = [s for s in trace["spans"] if s["parent"] is None]
    assert [s["name"] for s in top] == ["speech_in", "privacy", "guardrails", "answer", "tts"]
    assert all(a["start_ms"] <= b["start_ms"] for a, b in zip(top, top[1:], strict=False))
    assert trace["phase"] == "speech_in+turn+tts" and trace["ok"] is True
    assert trace["input"]["input_mode"] == "voice"
    assert trace["input"]["speech_in"]["content_type"] == "audio/webm;codecs=opus"
    assert trace["result"]["behaviour"] == "ANSWER" and trace["result"]["tts"]["locale_spoken"] == "gsw-BS"
    assert trace["session_id"] == "conv-5"


# ----------------------------------------------------------------------------------------- streaming, directly
@pytest.fixture
async def voice(settings, chain):
    from orchestrator.clients import Services
    from orchestrator.pipeline import Pipeline
    from orchestrator.sessions import SessionHistory
    from orchestrator.trace import TraceStore
    from orchestrator.voice import VoiceService

    services = Services.open(settings, chain.transports())
    store = TraceStore(settings.traces_dir)
    pipe = Pipeline(services, store, SessionHistory(6), settings)
    yield VoiceService(services, store, settings, pipe)
    await store.flush()
    await services.aclose()


@pytest.mark.anyio
async def test_audio_is_relayed_chunk_by_chunk_not_buffered(voice):
    from orchestrator.voice import SpeechRequest

    stream = await voice.open_speech(SpeechRequest(text="Hallo", trace_id="t-chunks"))
    assert [chunk async for chunk in stream] == AUDIO_CHUNKS  # the upstream chunks, as they came


@pytest.mark.anyio
async def test_client_leaving_mid_stream_closes_upstream_and_is_traced_cancelled(voice):
    from orchestrator.voice import SpeechRequest

    stream = await voice.open_speech(SpeechRequest(text="Hallo", trace_id="t-gone"))
    chunks = aiter(stream)
    assert await anext(chunks) == AUDIO_CHUNKS[0]
    await chunks.aclose()  # what the server does when the browser goes away
    assert stream.response.is_closed
    record = await voice.store.get("t-gone")
    assert record.spans[0].error == "cancelled" and record.spans[0].detail["bytes"] == len(AUDIO_CHUNKS[0])


@pytest.mark.anyio
async def test_tts_breaking_off_mid_stream_is_traced(voice, chain):
    from orchestrator.clients.base import StepError
    from orchestrator.voice import SpeechRequest

    chain.tts_fail_after = 1
    stream = await voice.open_speech(SpeechRequest(text="Hallo", trace_id="t-broken"))
    with pytest.raises(StepError):
        _ = [chunk async for chunk in stream]
    record = await voice.store.get("t-broken")
    assert record.ok is False and record.spans[0].error == "unreachable"


# ------------------------------------------------------------------------------------------------------- config
def test_config_features_follow_the_voice_services(api, chain):
    assert api.get("/v1/config").json()["features"] == {"text": True, "voice": True, "speech_out": True,
                                                        "sign": True, "visual": True}
    chain.down.add("speech_in")
    chain.health["tts"] = lambda: httpx.Response(503, json={"status": "degraded"})
    features = api.get("/v1/config").json()["features"]
    assert (features["voice"], features["speech_out"], features["text"], features["sign"]) == (False, False, True,
                                                                                               True)


# ------------------------------------------------------------------------------------ which voice speaks, and why
def voice_turn(api, heard: dict, **extra) -> dict:
    body = {"text": heard["text"], "locale": heard["locale"], "input_mode": "voice", "dialect": heard["dialect"],
            "trace_id": heard["trace_id"], **extra}
    return api.post("/v1/turn", json=body).json()


def test_a_detected_dialect_is_spoken_and_the_turn_says_it_was_detected(api, chain):
    heard = upload(api, trace_id="detected-1").json()  # no picker: the fake Speech-in's classifier says gsw-BS
    assert heard["dialect"]["source"] == "classifier" and heard["dialect"]["confirm"] is True
    turn = voice_turn(api, heard)
    assert turn["voice"]["source"] == "detected" and turn["voice"]["dialect"] is True
    assert turn["voice"]["speech_locale"] == "gsw-BS" and turn["voice"]["confidence"] == 0.91

    api.post("/v1/speech", json={"text": turn["speech_text"], "locale": turn["speech_locale_used"],
                                 "trace_id": turn["trace_id"]})
    [sent] = chain.bodies("tts", "/v1/speech/stream")
    assert (sent["locale"], sent["input_variety"]) == ("gsw-BS", "dialect")
    trace = api.get("/v1/traces/detected-1").json()
    assert trace["result"]["voice"]["source"] == "detected" and trace["input"]["voice_source"] == "detected"
    speech_in = next(s for s in trace["spans"] if s["name"] == "speech_in")["detail"]
    assert speech_in["dialect_source"] == "classifier" and speech_in["classifier_locale"] == "gsw-BS"
    tts = next(s for s in trace["spans"] if s["name"] == "tts")["detail"]
    assert tts["voice_source"] == "detected"


def test_a_picked_dialect_says_picked(api):
    heard = upload(api, dialect="Bern", trace_id="picked-1").json()
    assert heard["dialect"]["source"] == "picker" and heard["dialect"]["confirm"] is False
    turn = voice_turn(api, heard)
    assert turn["voice"]["source"] == "picked" and turn["voice"]["speech_locale"] == "gsw-BE"


def test_region_unknown_falls_back_to_standard_german_and_says_why(api, chain):
    from fakes import answer_result, transcript

    def unknown_region(request):
        body = transcript(request, locale="gsw")
        body["dialect"] = {"locale": "gsw", "label": "Swiss German", "id": "Swiss German-gsw", "confidence": 0.0,
                           "source": "none", "use_for_voice": False, "confirm": False,
                           "classifier": {"locale": "gsw-VS", "confidence": 0.55, "region_validated": True}}
        return body

    chain.speech_in = unknown_region
    chain.answer = lambda body: {**answer_result(body), "speech_locale_used": "de-CH"}  # gsw: Standard German
    heard = upload(api, trace_id="unknown-1").json()
    turn = voice_turn(api, heard)
    assert turn["voice"]["source"] == "fallback" and turn["voice"]["dialect"] is False
    assert "region unknown" in turn["voice"]["reason"] and "gsw-VS" in turn["voice"]["reason"]


def test_a_dialect_that_failed_its_checks_says_fallback(api, chain):
    from fakes import answer_result

    chain.answer = lambda body: {**answer_result(body), "speech_locale_used": "de-CH",
                                 "checks": [{"name": "dialect_fallback", "ok": False, "severity": "soft"}]}
    heard = upload(api, trace_id="failed-1").json()
    turn = voice_turn(api, heard)
    assert turn["voice"]["source"] == "fallback" and "failed its checks" in turn["voice"]["reason"]
    assert turn["voice"]["confidence"] == 0.91  # it was detected, then could not be spoken


def test_french_says_standard_and_typed_turns_have_no_voice(api):
    turn = api.post("/v1/turn", json={"text": "Qu'est-ce que la franchise ?", "locale": "fr-CH",
                                      "input_mode": "voice"}).json()
    assert turn["voice"]["source"] == "standard"
    typed = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "gsw-BS"}).json()
    assert typed["voice"] is None


# --------------------------------------------------------------- the region read from the words, and the caller's own
def text_detected(locale: str = "gsw-BS", confidence: float = 0.86):
    from fakes import transcript

    def respond(request):
        body = transcript(request, locale=locale)
        if not request.url.params.get("dialect"):
            body["dialect"] = {"locale": locale, "label": "Basel", "id": "Basel-gsw-BS", "confidence": confidence,
                               "source": "text", "use_for_voice": True, "confirm": True, "classifier": None,
                               "text": {"locale": locale, "confidence": confidence, "region_validated": True,
                                        "standard": 0.05}, "suggested": None}
        return body

    return respond


def test_a_region_read_from_the_transcript_is_detected_text(api, chain):
    chain.speech_in = text_detected()
    heard = upload(api, trace_id="text-1").json()
    assert heard["dialect"]["source"] == "text" and heard["dialect"]["text"]["locale"] == "gsw-BS"
    turn = voice_turn(api, heard)
    v = turn["voice"]
    assert (v["source"], v["method"], v["confidence"], v["dialect"]) == ("detected", "text", 0.86, True)
    assert v["reason"].startswith("detected (text, 0.86)")
    trace = api.get("/v1/traces/text-1").json()
    detail = next(s for s in trace["spans"] if s["name"] == "speech_in")["detail"]
    assert detail["text_locale"] == "gsw-BS" and detail["text_confidence"] == 0.86
    assert detail["dialect_source"] == "text" and heard["text"] not in json.dumps(detail)  # never the transcript


def test_an_unsure_region_comes_back_as_a_suggestion_and_says_so(api, chain):
    from fakes import answer_result, transcript

    def unsure(request):
        body = transcript(request, locale="gsw")
        body["dialect"] = {"locale": "gsw", "label": "Swiss German", "id": "Swiss German-gsw", "confidence": 0.0,
                           "source": "none", "use_for_voice": False, "confirm": False, "classifier": None,
                           "text": {"locale": "gsw-BE", "confidence": 0.41, "region_validated": False,
                                    "standard": 0.3},
                           "suggested": {"locale": "gsw-BE", "label": "Bern", "id": "Bern-gsw-BE",
                                         "confidence": 0.41, "source": "text"}}
        return body

    chain.speech_in = unsure
    chain.answer = lambda body: {**answer_result(body), "speech_locale_used": "de-CH"}
    heard = upload(api, trace_id="unsure-1").json()
    assert heard["dialect"]["suggested"] == {"locale": "gsw-BE", "label": "Bern", "id": "Bern-gsw-BE",
                                             "confidence": 0.41, "source": "text"}
    turn = voice_turn(api, heard)
    assert turn["voice"]["source"] == "fallback" and "suggested gsw-BE (text, 0.41)" in turn["voice"]["reason"]
    detail = next(s for s in api.get("/v1/traces/unsure-1").json()["spans"] if s["name"] == "speech_in")["detail"]
    assert (detail["suggested_locale"], detail["suggested_source"]) == ("gsw-BE", "text")


def test_the_callers_own_choice_says_picked_by_you(api, chain):
    chain.speech_in = text_detected()  # Speech-in heard Basel, the caller says Bern
    heard = upload(api, trace_id="user-1").json()
    turn = voice_turn(api, {**heard, "locale": "gsw-BE"},
                      dialect={"locale": "gsw-BE", "confidence": 1.0, "source": "user"})
    assert turn["voice"]["source"] == "picked" and turn["voice"]["speech_locale"] == "gsw-BE"
    assert turn["voice"]["reason"].startswith("picked by you") and turn["voice"]["method"] is None
    [sent] = [b for b in chain.bodies("answer", "/v1/answer")]
    assert sent["locale"] == "gsw-BE" and sent["dialect"]["locale"] == "gsw-BE"


def test_spoken_turns_carry_the_standard_speech_typed_ones_do_not(api):
    heard = upload(api, trace_id="std-1").json()
    turn = voice_turn(api, heard)
    assert turn["speech_text_standard"] == turn["speech_text"]  # the fake answers in Standard German
    typed = api.post("/v1/turn", json={"text": "Was ist die Franchise?", "locale": "gsw-BS"}).json()
    assert typed["speech_text_standard"] is None


def test_config_lists_each_locale_with_its_long_name(api):
    from css_config import locales

    by_code = {loc["code"]: loc for loc in api.get("/v1/config").json()["locales"]}
    assert by_code["gsw-BE"]["name"] == locales.get("gsw-BE").name and by_code["gsw-BE"]["label"] == "Bern"


# ------------------------------------------------------------------------- an answer again, in the corrected dialect
def test_respeak_renders_the_answer_in_the_chosen_dialect_and_speech_may_speak_it(api, chain):
    out = api.post("/v1/respeak", json={"text": "Sie zahlen 370 Franken.", "locale": "Bern", "session_id": "s1",
                                        "trace_id": "re-1"}).json()
    assert out["speech_text"] == "[gsw-BE] Sie zahlen 370 Franken." and out["speech_locale_used"] == "gsw-BE"
    assert out["voice"]["source"] == "picked" and out["voice"]["reason"].startswith("picked by you")
    assert out["trace_id"] == "re-1" and out["session_id"] == "s1"
    [sent] = chain.bodies("answer", "/v1/dialect")
    assert sent == {"text": "Sie zahlen 370 Franken.", "locale": "gsw-BE", "trace_id": "re-1"}

    api.post("/v1/speech", json={"text": out["speech_text"], "locale": out["speech_locale_used"], "trace_id": "re-1"})
    [tts] = chain.bodies("tts", "/v1/speech/stream")
    assert (tts["locale"], tts["input_variety"]) == ("gsw-BE", "dialect")
    trace = api.get("/v1/traces/re-1").json()
    names = [s["name"] for s in trace["spans"]]
    assert names[:2] == ["dialect", "dialect.dialect"] and "tts" in names and trace["apertus_calls"] == 1
    assert "370 Franken" not in json.dumps(trace)  # no text in the trace


def test_respeak_that_fails_its_checks_is_spoken_in_standard_german(api, chain):
    chain.answer_dialect = lambda body: {"speech_text": body["text"], "locale": body["locale"],
                                         "speech_locale_used": "de-CH",
                                         "checks": [{"name": "dialect_fallback", "ok": False, "severity": "soft"}]}
    out = api.post("/v1/respeak", json={"text": "Sie zahlen 370 Franken.", "locale": "gsw-VS",
                                        "trace_id": "re-2"}).json()
    assert out["speech_locale_used"] == "de-CH" and out["voice"]["source"] == "fallback"
    api.post("/v1/speech", json={"text": out["speech_text"], "locale": "gsw-VS", "trace_id": "re-2"})
    [tts] = chain.bodies("tts", "/v1/speech/stream")
    assert (tts["locale"], tts["input_variety"]) == ("de-CH", "standard")  # never a dialect it did not render


def test_respeak_with_answer_engine_down_is_service_unavailable(api, chain):
    chain.down.add("answer")
    r = api.post("/v1/respeak", json={"text": "Sie zahlen 370 Franken.", "locale": "gsw-BE", "trace_id": "re-3"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "service_unavailable"
    assert api.get("/v1/traces/re-3").json()["ok"] is False


def test_respeak_validation(api):
    assert api.post("/v1/respeak", json={"text": "", "locale": "gsw-BE"}).status_code == 422
    assert api.post("/v1/respeak", json={"text": "x"}).status_code == 422
