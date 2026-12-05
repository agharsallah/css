"""ElevenLabs adapter against a respx-mocked HTTP API (no network)."""

import base64
import json

import httpx
import pytest
import respx

from tts_api.core.errors import ProviderError, ProviderUnavailableError
from tts_api.providers.base import SynthesisJob
from tts_api.providers.elevenlabs import ElevenLabsProvider

BASE = "https://elevenlabs.test"
STREAM_PATH = "/v1/text-to-speech/voice-123/stream"
JOB = SynthesisJob(text="Grüezi", provider_voice_id="voice-123", language="de",
                   params={"stability": 0.4, "style": 0.2, "similarity_boost": 0.75, "speed": 1.1})


class ChunkedStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]):
        self._chunks = chunks

    async def __aiter__(self):
        for c in self._chunks:
            yield c


@pytest.fixture
def api():
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        yield router


@pytest.fixture
async def provider_for(make_settings):
    providers = []

    def _make(**overrides) -> ElevenLabsProvider:
        settings = make_settings(elevenlabs_base_url=BASE, **overrides)
        p = ElevenLabsProvider(settings, client=httpx.AsyncClient(base_url=BASE))
        providers.append(p)
        return p

    yield _make
    for p in providers:
        await p.aclose()


async def collect(provider, job=JOB) -> list[bytes]:
    return [c async for c in provider.stream_pcm(job)]


async def test_request_carries_model_voice_settings_language_key_and_pcm_format(api, provider_for):
    route = api.post(STREAM_PATH).respond(200, content=b"\x01\x02")

    await collect(provider_for(elevenlabs_model="eleven_v4"))

    sent = route.calls.last.request
    assert sent.headers["xi-api-key"] == "test-el-key"
    assert sent.url.params["output_format"] == "pcm_22050"
    assert json.loads(sent.content) == {
        "text": "Grüezi",
        "model_id": "eleven_v4",
        "voice_settings": {"stability": 0.4, "similarity_boost": 0.75, "style": 0.2,
                           "use_speaker_boost": True, "speed": 1.1},
        "language_code": "de",
    }


async def test_language_code_is_omitted_when_disabled(api, provider_for):
    route = api.post(STREAM_PATH).respond(200, content=b"\x01\x02")

    await collect(provider_for(elevenlabs_send_language_code=False))

    assert "language_code" not in json.loads(route.calls.last.request.content)


async def test_dialect_text_goes_without_language_code(api, provider_for):
    """language_code "de" makes eleven_v4 read Swiss German text as Standard German."""
    route = api.post(STREAM_PATH).respond(200, content=b"\x01\x02")
    dialect_job = SynthesisJob(text="Dir zahlet zersch d Franchise.", provider_voice_id="voice-123", language="de",
                               dialect=True)

    await collect(provider_for(), dialect_job)
    assert "language_code" not in json.loads(route.calls.last.request.content)

    await collect(provider_for(elevenlabs_language_code_for_dialects=True), dialect_job)
    assert json.loads(route.calls.last.request.content)["language_code"] == "de"


async def test_seed_is_sent_only_when_configured(api, provider_for):
    route = api.post(STREAM_PATH).respond(200, content=b"\x01\x02")

    await collect(provider_for())
    assert "seed" not in json.loads(route.calls.last.request.content)

    await collect(provider_for(elevenlabs_seed=42))
    assert json.loads(route.calls.last.request.content)["seed"] == 42


async def test_odd_length_chunks_are_realigned_to_whole_int16_samples(api, provider_for):
    api.post(STREAM_PATH).mock(return_value=httpx.Response(
        200, stream=ChunkedStream([b"\x01\x02\x03", b"\x04\x05\x06\x07", b"\x08"])))

    chunks = await collect(provider_for())

    assert chunks == [b"\x01\x02", b"\x03\x04\x05\x06", b"\x07\x08"]


async def test_client_error_is_generic_for_clients_with_body_kept_internal(api, provider_for):
    api.post(STREAM_PATH).respond(401, text='{"detail": "invalid_api_key"}')

    with pytest.raises(ProviderError) as exc:
        await collect(provider_for())

    assert exc.value.detail == "Upstream TTS provider failed (elevenlabs, status 401)."
    assert "invalid_api_key" in exc.value.internal


async def test_transport_error_becomes_provider_error(api, provider_for):
    api.post(STREAM_PATH).mock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(ProviderError) as exc:
        await collect(provider_for())

    assert exc.value.detail == "Upstream TTS provider failed (elevenlabs)."
    assert "ConnectError" in exc.value.internal


async def test_without_api_key_provider_is_disabled_and_sends_nothing(api, provider_for):
    route = api.post(STREAM_PATH).respond(200, content=b"\x01\x02")
    provider = provider_for(elevenlabs_api_key=None)

    assert provider.enabled is False
    with pytest.raises(ProviderUnavailableError, match="ELEVENLABS_API_KEY"):
        await collect(provider)
    assert route.called is False


# --- with-timestamps (POST /v1/speech/timed) ---------------------------------------------------------------

TIMED_PATH = "/v1/text-to-speech/voice-123/with-timestamps"


def timed_body(pcm: bytes, **extra) -> dict:
    al = {"characters": ["H", "i"], "character_start_times_seconds": [0.0, 0.1],
          "character_end_times_seconds": [0.1, 0.2]}
    return {"audio_base64": base64.b64encode(pcm).decode(), "alignment": al, **extra}


async def test_timed_call_sends_the_stream_body_and_returns_pcm_and_alignment(api, provider_for):
    route = api.post(TIMED_PATH).respond(200, json=timed_body(b"\x01\x02\x03\x04"))

    audio = await provider_for().synthesize_timed(JOB)

    sent = route.calls.last.request
    assert (sent.headers["xi-api-key"], sent.url.params["output_format"]) == ("test-el-key", "pcm_22050")
    assert json.loads(sent.content)["text"] == "Grüezi"
    assert audio.pcm == b"\x01\x02\x03\x04"
    assert audio.alignment["characters"] == ["H", "i"]


async def test_timed_call_prefers_the_normalized_alignment_and_keeps_whole_samples(api, provider_for):
    normalized = {"characters": ["h"], "character_start_times_seconds": [0.0], "character_end_times_seconds": [0.1]}
    api.post(TIMED_PATH).respond(200, json=timed_body(b"\x01\x02\x03", normalized_alignment=normalized))

    audio = await provider_for().synthesize_timed(JOB)

    assert (audio.pcm, audio.alignment) == (b"\x01\x02", normalized)


@pytest.mark.parametrize("response", [
    httpx.Response(429, text='{"detail": "quota_exceeded"}'),
    httpx.Response(200, json={"alignment": None}),  # no audio
    httpx.Response(200, json={"audio_base64": "not base64!"}),
    httpx.Response(200, text="<html>"),
])
async def test_timed_call_failures_are_generic_provider_errors(api, provider_for, response):
    api.post(TIMED_PATH).mock(return_value=response)

    with pytest.raises(ProviderError) as exc:
        await provider_for().synthesize_timed(JOB)

    assert exc.value.detail.startswith("Upstream TTS provider failed (elevenlabs")
    assert "quota_exceeded" not in exc.value.detail


async def test_timed_transport_error_becomes_provider_error(api, provider_for):
    api.post(TIMED_PATH).mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(ProviderError, match="Upstream TTS provider failed"):
        await provider_for().synthesize_timed(JOB)


async def test_timed_without_api_key_sends_nothing(api, provider_for):
    route = api.post(TIMED_PATH).respond(200, json=timed_body(b"\x01\x02"))

    with pytest.raises(ProviderUnavailableError):
        await provider_for(elevenlabs_api_key=None).synthesize_timed(JOB)
    assert route.called is False
