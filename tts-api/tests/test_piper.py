"""Piper worker/cancellation behaviour with a fake voice (no Hugging Face download, no real model)."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from tts_api.core.errors import ProviderError
from tts_api.providers.base import SynthesisJob
from tts_api.providers.piper import PiperProvider

pytest.importorskip("piper_tts", reason="Piper extra not installed (uv sync --extra piper)")

JOB = SynthesisJob(text="Grüezi", provider_voice_id="swissdial_zh", language="de",
                   params={"length_scale": 1.0, "noise_scale": 0.667, "noise_w_scale": 0.8})


class SlowVoice:
    """Simulates a long text: 1000 sentences of ~5 ms synthesis each (~5 s if never cancelled)."""

    def synthesize(self, text, syn_config=None):
        for i in range(1000):
            time.sleep(0.005)  # CPU time of one sentence, inside the worker thread
            yield SimpleNamespace(audio_int16_bytes=i.to_bytes(2, "little"))


class BrokenVoice:
    def synthesize(self, text, syn_config=None):
        raise RuntimeError("onnx session crashed")
        yield


class FakeVoicePiper(PiperProvider):
    def __init__(self, settings, voice):
        super().__init__(settings)
        self._fake_voice = voice

    def _load(self, provider_voice_id):
        return self._fake_voice


@pytest.fixture
async def piper_with(make_settings):
    providers = []

    def _make(voice) -> PiperProvider:
        p = FakeVoicePiper(make_settings(piper_enabled=True), voice)
        providers.append(p)
        return p

    yield _make
    for p in providers:
        await p.aclose()


async def test_abandoned_stream_releases_the_voice_for_the_next_request(piper_with):
    piper = piper_with(SlowVoice())
    first = piper.stream_pcm(JOB)
    assert await anext(first) == b"\x00\x00"

    await first.aclose()
    second = piper.stream_pcm(JOB)

    assert await asyncio.wait_for(anext(second), timeout=2) == b"\x00\x00"
    await second.aclose()


async def test_synthesis_failure_becomes_a_generic_provider_error(piper_with):
    piper = piper_with(BrokenVoice())

    with pytest.raises(ProviderError) as exc:
        await anext(piper.stream_pcm(JOB))

    assert exc.value.detail == "Upstream TTS provider failed (piper)."
    assert "onnx session crashed" in exc.value.internal
