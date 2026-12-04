"""Piper (local, offline) with the SwissDial dialect voices. Voices are downloaded once, pinned to a revision.

CPU-bound synthesis runs in a dedicated worker thread; audio is yielded sentence by sentence, so streaming
starts after the first sentence. The thread->asyncio bridge never blocks: if the client disconnects, the
consumer sets a cancel flag and the worker stops at the next sentence (no leaked thread, no held lock).
"""

import asyncio
import threading
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor

from tts_api.core.errors import ProviderError, ProviderUnavailableError
from tts_api.core.settings import Settings
from tts_api.providers.base import SynthesisJob

SAMPLE_RATE = 22050  # all SwissDial voices are "medium" quality, 22.05 kHz
_DONE = object()


class PiperProvider:
    name = "piper"
    sample_rate = SAMPLE_RATE

    def __init__(self, settings: Settings, max_workers: int = 2):
        self._settings = settings
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="piper")
        self._voices: dict[str, object] = {}
        self._voice_locks: dict[str, threading.Lock] = {}
        self._registry_lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        if not self._settings.piper_enabled:
            return False
        try:
            import piper_tts  # noqa: F401
        except ImportError:
            return False
        return True

    def _lock_for(self, voice_id: str) -> threading.Lock:
        with self._registry_lock:
            return self._voice_locks.setdefault(voice_id, threading.Lock())

    def _load(self, provider_voice_id: str):
        """Load (and on first use download) a voice. Called with that voice's lock held."""
        if provider_voice_id in self._voices:
            return self._voices[provider_voice_id]
        from huggingface_hub import hf_hub_download
        from piper_tts import PiperVoice

        dialect = provider_voice_id.removeprefix("swissdial_")
        base = f"de/de_CH/swissdial_{dialect}/medium/de_CH-swissdial_{dialect}-medium"
        kw = dict(revision=self._settings.piper_hf_revision, local_dir=self._settings.piper_voice_dir)
        onnx = hf_hub_download(self._settings.piper_hf_repo, f"{base}.onnx", **kw)
        cfg = hf_hub_download(self._settings.piper_hf_repo, f"{base}.onnx.json", **kw)
        voice = PiperVoice.load(onnx, config_path=cfg)
        if voice.config.sample_rate != SAMPLE_RATE:
            raise RuntimeError(f"voice {provider_voice_id} is {voice.config.sample_rate} Hz, expected {SAMPLE_RATE}")
        self._voices[provider_voice_id] = voice
        return voice

    async def stream_pcm(self, job: SynthesisJob) -> AsyncIterator[bytes]:
        if not self.enabled:
            raise ProviderUnavailableError("Piper is not installed or disabled.")
        from piper_tts.config import SynthesisConfig

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()  # unbounded: puts never block the worker
        cancelled = threading.Event()
        p = job.params
        cfg = SynthesisConfig(
            length_scale=p.get("length_scale"), noise_scale=p.get("noise_scale"), noise_w_scale=p.get("noise_w_scale")
        )

        def emit(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        def work():
            try:
                # One lock per voice: onnxruntime sessions are not shared by concurrent calls; other voices proceed.
                with self._lock_for(job.provider_voice_id):
                    voice = self._load(job.provider_voice_id)
                    for chunk in voice.synthesize(job.text, syn_config=cfg):
                        if cancelled.is_set():
                            return
                        emit(chunk.audio_int16_bytes)
            except Exception as e:
                emit(e)
            finally:
                emit(_DONE)

        future = loop.run_in_executor(self._executor, work)
        try:
            while (item := await queue.get()) is not _DONE:
                if isinstance(item, Exception):
                    raise ProviderError.upstream("piper", f"{type(item).__name__}: {item}") from item
                yield item
        finally:
            cancelled.set()  # stops the worker at the next sentence if the consumer went away
            if future.done():
                future.result()

    async def aclose(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
