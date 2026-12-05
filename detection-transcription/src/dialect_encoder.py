"""The laptop dialect encoder: whisper-small's encoder on CPU, for the dialect classifier in STT_BACKEND=scribe-only.

whisper-large-v3 (what dialect_id.py's first classifier reads) is a GPU model. On a laptop Speech-in loads no
local model for transcription (ElevenLabs Scribe does it), so the dialect classifier needs its own small encoder.
Measured on an Apple M1 Pro, CTranslate2 int8, 4 CPU threads, one 5 s clip (python src/dialect_id.py bench):

    encoder         download   30 s padded window   clip only (what we run)   embedding
    whisper-tiny      78 MB          76 ms                   -                  768-d
    whisper-base     148 MB         160 ms                 19 ms               1024-d
    whisper-small    486 MB         517 ms                 64 ms               1536-d   <- default

Whisper always pads its input to 30 s; CTranslate2 also accepts the real length, which is 8x cheaper on a 5 s clip.
Training and inference use the same window (the first WINDOW_S seconds, not padded), so the head sees the same
kind of input in both. whisper-small is the largest encoder inside the 300 ms budget with room to spare; base is
the fallback for a slower machine (DIALECT_ENCODER=whisper-base, with a head trained on its embeddings).

Weights: the public CTranslate2 conversions on Hugging Face (Systran/faster-whisper-*), the same weights as
openai/whisper-*, MIT licence. Downloaded on first use into the Hugging Face cache (~/.cache/huggingface), no
account needed. pool() is shared with the whisper-large-v3 classifier (dialect_id.pool).
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
WINDOW_S = 10.0  # dialect shows in a few seconds; a cap keeps a long question cheap (~130 ms for 10 s)
ENCODERS = {  # name -> public CTranslate2 conversion of openai/whisper-<size>
    "whisper-tiny": "Systran/faster-whisper-tiny",
    "whisper-base": "Systran/faster-whisper-base",
    "whisper-small": "Systran/faster-whisper-small",
}
DEFAULT_ENCODER = "whisper-small"
FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.*", "preprocessor_config.json"]


def encoder_name() -> str:
    """DIALECT_ENCODER from the environment (whisper-small by default)."""
    name = os.environ.get("DIALECT_ENCODER", DEFAULT_ENCODER).strip().lower()
    if name not in ENCODERS:
        raise ValueError(f"DIALECT_ENCODER={name}: choose one of {', '.join(ENCODERS)}")
    return name


def pool(frames: np.ndarray) -> np.ndarray:
    """(frames, dim) encoder output -> (2*dim,) utterance embedding (mean and standard deviation)."""
    x = frames.astype(np.float32)
    return np.concatenate([x.mean(0), x.std(0)])


class WhisperEncoder:
    """embed(audio 16 kHz mono float32) -> pooled whisper encoder output of the first WINDOW_S seconds."""

    def __init__(self, name: str = DEFAULT_ENCODER, cpu_threads: int | None = None, local_dir: str | None = None):
        from faster_whisper import WhisperModel  # optional: only a deployment with a dialect head installs it

        self.name, self.repo = name, ENCODERS[name]
        path = local_dir or self.download(name)
        threads = cpu_threads or int(os.environ.get("DIALECT_CPU_THREADS", "4"))
        self.model = WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=threads)
        self.revision = Path(path).name  # the snapshot (commit) the weights came from

    @staticmethod
    def download(name: str) -> str:
        """The weights' folder in the Hugging Face cache; downloaded the first time (public, no token needed)."""
        from huggingface_hub import snapshot_download

        return snapshot_download(ENCODERS[name], allow_patterns=FILES)

    def embed(self, audio: np.ndarray) -> np.ndarray:
        chunk = np.asarray(audio, np.float32)[: int(WINDOW_S * SAMPLE_RATE)]
        feats = self.model.feature_extractor(chunk)
        n = min(3000, max(2, feats.shape[-1] + feats.shape[-1] % 2))  # even (the encoder halves it), <= 30 s
        feats = np.pad(feats, ((0, 0), (0, max(0, n - feats.shape[-1]))))[:, :n]
        frames = np.array(self.model.encode(feats), dtype=np.float32)[0]
        return pool(frames)

    def latency_ms(self, audio: np.ndarray, runs: int = 6) -> float:
        """Median wall time of embed() on `audio` (the first run, a warm-up, is not counted)."""
        times = []
        for _ in range(runs):
            t = time.perf_counter()
            self.embed(audio)
            times.append((time.perf_counter() - t) * 1000)
        return float(np.median(times[1:]))
