"""Local ONNX models (fastembed): the query embedder and the optional cross-encoder reranker.

Queries are embedded with the model the corpus was indexed with (``Xenova/multilingual-e5-large-q8``: int8
multilingual-e5-large, the scrapping pipeline's default). e5 expects the ``query: `` prefix. Nothing leaves the
machine.
"""

from __future__ import annotations

import hashlib
import math
import os
import threading
from collections.abc import Sequence
from pathlib import Path

# Large single-file downloads through the Hugging Face Xet backend stalled on this network; plain HTTP works.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

# ONNX exports fastembed does not list (kept in step with scrapping-pipeline/.../vectors.py)
CUSTOM_MODELS = {
    "Xenova/multilingual-e5-large-q8": {"hf": "Xenova/multilingual-e5-large", "dim": 1024,
                                        "model_file": "onnx/model_quantized.onnx"},
}


def _register(model_name: str) -> None:
    spec = CUSTOM_MODELS.get(model_name)
    if not spec:
        return
    from fastembed import TextEmbedding
    from fastembed.common.model_description import ModelSource, PoolingType

    if any(m["model"] == model_name for m in TextEmbedding.list_supported_models()):
        return
    TextEmbedding.add_custom_model(model=model_name, pooling=PoolingType.MEAN, normalization=True,
                                   sources=ModelSource(hf=spec["hf"]), dim=spec["dim"], model_file=spec["model_file"])


class E5Embedder:
    """fastembed text embedder; loaded once, thread-safe for queries."""

    def __init__(self, model_name: str, *, cache_dir: Path | None = None, threads: int | None = None) -> None:
        from fastembed import TextEmbedding

        _register(model_name)
        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir) if cache_dir else None,
                                    threads=threads)
        self._e5 = "e5" in model_name.lower()
        self._lock = threading.Lock()

    def embed_query(self, text: str) -> list[float]:
        with self._lock:  # one ONNX session: serialise (it already uses all cores)
            return next(iter(self._model.embed([f"query: {text}" if self._e5 else text]))).tolist()


class HashEmbedder:
    """Deterministic bag-of-words hashing embedder: tests and dry runs only, never real retrieval."""

    def __init__(self, dimension: int = 64) -> None:
        self.dimension = dimension
        self.model_name = f"hash-{dimension}"

    def embed_query(self, text: str) -> list[float]:
        v = [0.0] * self.dimension
        for token in text.lower().split():
            v[int(hashlib.md5(token.encode()).hexdigest(), 16) % self.dimension] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]


class CrossEncoderReranker:
    """fastembed ``TextCrossEncoder`` (e.g. ``jinaai/jina-reranker-v2-base-multilingual``). Scores are logits;
    the pipeline squashes them with a sigmoid."""

    def __init__(self, model_name: str, *, cache_dir: Path | None = None, threads: int | None = None) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.name = model_name
        self._model = TextCrossEncoder(model_name=model_name, cache_dir=str(cache_dir) if cache_dir else None,
                                       threads=threads)
        self._lock = threading.Lock()

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        with self._lock:
            return [float(s) for s in self._model.rerank(query, list(texts), batch_size=16)]
