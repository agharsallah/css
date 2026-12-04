"""Embeddings (local, multilingual) and the Qdrant collection that holds them.

Embeddings run on this machine (fastembed / ONNX): no text leaves the server. The default model,
intfloat/multilingual-e5-large, covers de/fr/it/en in one vector space, so an Italian question can retrieve a
German page. e5 expects ``passage:`` / ``query:`` prefixes.
"""

from __future__ import annotations

import hashlib
import math
import warnings
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

import structlog

log = structlog.get_logger(__name__)


# ONNX exports fastembed does not list. multilingual-e5-large in int8: measured on the server against the
# float model, vectors at cosine 0.99, the same top-5 results for 92 % of queries, 1.7x faster on CPU.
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
                                   sources=ModelSource(hf=spec["hf"]), dim=spec["dim"],
                                   model_file=spec["model_file"])


class FastEmbedder:
    def __init__(self, model_name: str, *, cache_dir: Path | None = None, batch_size: int = 32,
                 threads: int | None = None) -> None:
        from fastembed import TextEmbedding

        _register(model_name)
        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir) if cache_dir else None,
                                    threads=threads)
        self._batch = batch_size
        self._e5 = "e5" in model_name.lower()
        self.dimension = len(next(iter(self._model.embed(["dimension probe"]))))

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        # identical texts are embedded once; sorting by length keeps each batch's padding short
        unique = sorted(set(texts), key=len)
        prefixed = [f"passage: {t}" if self._e5 else t for t in unique]
        by_text = {t: v.tolist() for t, v in zip(unique, self._model.embed(prefixed, batch_size=self._batch),
                                                 strict=True)}
        return [by_text[t] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._model.embed([f"query: {text}" if self._e5 else text]))).tolist()


class HashEmbedder:
    """Deterministic bag-of-words hashing embedder: for tests and dry runs, never for production retrieval."""

    def __init__(self, dimension: int = 64) -> None:
        self.dimension = dimension
        self.model_name = f"hash-{dimension}"

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dimension
        for token in text.lower().split():
            h = int(hashlib.md5(token.encode()).hexdigest(), 16)
            v[h % self.dimension] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class QdrantIndex:
    """One collection, cosine distance; payload indexes on the fields a RAG query filters by."""

    KEYWORD_FIELDS = ("owner_key", "owner_kind", "site", "lang", "source", "content_type", "group_id", "media_id")

    def __init__(self, url: str, *, api_key: str | None, collection: str) -> None:
        from qdrant_client import QdrantClient

        with warnings.catch_warnings():
            if urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1"):  # loopback or a tunnel
                warnings.filterwarnings("ignore", message="Api key is used with an insecure connection")
            self.client = QdrantClient(url=url, api_key=api_key, timeout=60, check_compatibility=False)
        self.collection = collection

    def ensure_collection(self, dimension: int, model: str) -> None:
        from qdrant_client import models

        if self.client.collection_exists(self.collection):
            info = self.client.get_collection(self.collection)
            size = info.config.params.vectors.size  # type: ignore[union-attr]
            if size != dimension:
                raise RuntimeError(f"collection {self.collection} has vectors of {size}, model {model} makes "
                                   f"{dimension}: use another BAGCORPUS_QDRANT_COLLECTION or "
                                   "`bagcorpus index --rebuild`")
            return
        self.client.create_collection(
            self.collection,
            vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE, on_disk=True),
            hnsw_config=models.HnswConfigDiff(on_disk=True),
            on_disk_payload=True,
            metadata={"embedding_model": model},
        )
        for name in self.KEYWORD_FIELDS:
            self.client.create_payload_index(self.collection, name, models.PayloadSchemaType.KEYWORD)
        self.client.create_payload_index(self.collection, "published_at", models.PayloadSchemaType.DATETIME)
        log.info("qdrant.collection_created", collection=self.collection, dimension=dimension, model=model)

    def drop(self) -> None:
        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)

    def upsert(self, ids: Sequence[str], vectors: Sequence[list[float]], payloads: Sequence[dict]) -> None:
        from qdrant_client import models

        points = [models.PointStruct(id=i, vector=v, payload=p) for i, v, p in zip(ids, vectors, payloads, strict=True)]
        for start in range(0, len(points), 256):
            self.client.upsert(self.collection, points=points[start:start + 256], wait=True)

    def delete_owner(self, owner_key: str, *, keep_ids: Sequence[str] = ()) -> None:
        from qdrant_client import models

        must = [models.FieldCondition(key="owner_key", match=models.MatchValue(value=owner_key))]
        must_not = [models.HasIdCondition(has_id=list(keep_ids))] if keep_ids else []
        self.client.delete(self.collection, points_selector=models.FilterSelector(
            filter=models.Filter(must=must, must_not=must_not)), wait=True)

    def count(self) -> int | None:
        try:
            return self.client.count(self.collection, exact=False).count
        except Exception:  # noqa: BLE001 - reported as unknown on the dashboard
            return None

    def search(self, vector: list[float], *, limit: int = 8, lang: str | None = None,
               kind: str | None = None, site: str | None = None) -> list[dict]:
        from qdrant_client import models

        def match(key: str, value: str) -> models.FieldCondition:
            return models.FieldCondition(key=key, match=models.MatchValue(value=value))

        must = [match(key, value) for key, value in (("lang", lang), ("owner_kind", kind)) if value]
        # css.ch = its pages, or a point marked site=css.ch (its files); bag.admin.ch = everything else
        is_css = [match("owner_kind", "css_page"), match("site", "css.ch")]
        should = is_css if site == "css.ch" else None
        must_not = is_css if site == "bag.admin.ch" else None
        flt = models.Filter(must=must or None, should=should, must_not=must_not) if (must or site) else None
        hits = self.client.query_points(self.collection, query=vector, limit=limit, query_filter=flt,
                                        with_payload=True).points
        return [{"id": str(h.id), "score": h.score, **(h.payload or {})} for h in hits]
