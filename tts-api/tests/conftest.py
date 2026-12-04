"""Shared fixtures: explicit settings, fake providers, app/client factory.

No test touches the network, Hugging Face or real Piper voices: providers are replaced by in-memory fakes
(the ElevenLabs adapter itself is tested against respx in test_elevenlabs.py).
"""

import copy
import math
import os
import struct
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tts_api.catalog.schema import Catalog, load_catalog, merge_shared_locales, read_yaml
from tts_api.core.errors import ProviderError
from tts_api.core.settings import PROJECT_ROOT, Settings
from tts_api.main import create_app
from tts_api.providers.base import SynthesisJob
from tts_api.providers.registry import ProviderRegistry

CATALOG_PATH = PROJECT_ROOT / "config" / "catalog.yaml"
LOCALES_PATH = PROJECT_ROOT.parent / "config" / "locales.yaml"  # repo-wide codes
SAMPLE_RATE = 22050


def sine_pcm(n_samples: int, freq: float = 440.0, offset: int = 0) -> bytes:
    """Little-endian int16 mono PCM of a sine wave (audible content, so the mp3 encoder emits frames)."""
    return b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * (offset + i) / SAMPLE_RATE)))
        for i in range(n_samples)
    )


# Three chunks, 0.3 s of audio in total.
PCM_CHUNKS = [sine_pcm(2205, offset=i * 2205) for i in range(3)]
PCM = b"".join(PCM_CHUNKS)


class FakeProvider:
    """In-memory TTSProvider: yields fixed PCM chunks and records every job it receives."""

    sample_rate = SAMPLE_RATE

    def __init__(self, name: str, *, enabled: bool = True, chunks: list[bytes] | None = None):
        self.name = name
        self._enabled = enabled
        self.chunks = PCM_CHUNKS if chunks is None else chunks
        self.jobs: list[SynthesisJob] = []

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def stream_pcm(self, job: SynthesisJob) -> AsyncIterator[bytes]:
        self.jobs.append(job)
        for chunk in self.chunks:
            yield chunk


class FailingProvider(FakeProvider):
    """Fails before the first chunk (fail_after=0) or after `fail_after` chunks have been sent."""

    def __init__(self, name: str, *, fail_after: int = 0, message: str = "upstream exploded"):
        super().__init__(name)
        self.fail_after = fail_after
        self.message = message

    async def stream_pcm(self, job: SynthesisJob) -> AsyncIterator[bytes]:
        self.jobs.append(job)
        for chunk in self.chunks[: self.fail_after]:
            yield chunk
        raise ProviderError.upstream(self.name, internal=self.message)


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch):
    """A developer's shell (TTS_*, ELEVENLABS_API_KEY) must never leak into Settings."""
    for key in list(os.environ):
        if key.startswith("TTS_") or key == "ELEVENLABS_API_KEY":
            monkeypatch.delenv(key)


@pytest.fixture
def make_settings(tmp_path: Path) -> Callable[..., Settings]:
    """Settings built explicitly: no .env, audit log under tmp_path, generous rate limit."""

    def _make(**overrides) -> Settings:
        values = {
            "_env_file": None,
            "elevenlabs_api_key": "test-el-key",
            "piper_enabled": False,
            "allow_non_commercial_voices": False,
            "audit_log_path": tmp_path / "audit.jsonl",
            "rate_limit_per_minute": 1000,
            "catalog_path": CATALOG_PATH,
            "locales_path": LOCALES_PATH,
        }
        values.update(overrides)
        return Settings(**values)

    return _make


def make_registry(elevenlabs: bool = True, piper: bool = True) -> ProviderRegistry:
    return ProviderRegistry({
        "elevenlabs": FakeProvider("elevenlabs", enabled=elevenlabs),
        "piper": FakeProvider("piper", enabled=piper),
    })


@pytest.fixture(scope="session")
def catalog() -> Catalog:
    return load_catalog(CATALOG_PATH, LOCALES_PATH)


@pytest.fixture
def catalog_data() -> dict:
    """catalog.yaml merged with config/locales.yaml, as a fresh dict per test so tests can mutate it."""
    return copy.deepcopy(merge_shared_locales(read_yaml(CATALOG_PATH), read_yaml(LOCALES_PATH)))


@pytest.fixture
def raw_catalog_data() -> dict:
    """catalog.yaml exactly as written (routing only), fresh per test."""
    return read_yaml(CATALOG_PATH)


@pytest.fixture
def shared_locales() -> dict:
    return read_yaml(LOCALES_PATH)


@pytest.fixture
def make_client(make_settings):
    """Build a started TestClient around create_app with injected providers. Closed at teardown."""
    clients: list[TestClient] = []

    def _make(
        settings: Settings | None = None,
        providers: dict | None = None,
        raise_server_exceptions: bool = True,
    ) -> TestClient:
        registry = ProviderRegistry(providers) if providers is not None else make_registry()
        app = create_app(settings or make_settings(), registry)
        client = TestClient(app, raise_server_exceptions=raise_server_exceptions)
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
