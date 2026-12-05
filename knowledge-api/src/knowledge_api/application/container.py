"""Wiring: builds the adapters from ``Settings`` + ``knowledge.yaml`` and hands them to the services.

Optional parts degrade instead of failing: without Qdrant (or when the embedding model cannot load) the search runs
keyword only and says so in ``warnings``; without the reranker it ranks without it.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from ..domain.lexicon import Lexicon
from ..domain.ports import CorpusStore, Embedder, Reranker, SemanticIndex
from ..domain.supplements import SupplementIndex
from ..settings import KnowledgeConfig, Settings
from .documents import DocumentService
from .search import SearchService

log = logging.getLogger(__name__)


@dataclass
class Container:
    settings: Settings
    config: KnowledgeConfig
    store: CorpusStore
    semantic: SemanticIndex | None
    embedder: Embedder | None
    reranker: Reranker | None
    lexicon: Lexicon | None
    search: SearchService
    documents: DocumentService
    startup_warnings: list[str] = field(default_factory=list)

    def close(self) -> None:
        close = getattr(self.store, "close", None)
        if close:
            close()


def build(settings: Settings, *, config: KnowledgeConfig | None = None, store: CorpusStore | None = None,
          semantic: SemanticIndex | None = None, embedder: Embedder | None = None,
          reranker: Reranker | None = None, load_models: bool = True,
          with_reranker: bool = False, stats_in_background: bool = True) -> Container:
    """Create every component. Pass ``store`` / ``semantic`` / ``embedder`` / ``reranker`` to replace the real
    adapters (tests); with ``load_models=False`` no ONNX model is loaded; ``with_reranker`` loads the
    cross-encoder even when ``rerank.enabled`` is false (requests then opt in with ``rerank: true``);
    ``stats_in_background=False`` loads the IDF statistics before returning (CLI, eval)."""
    cfg = config or KnowledgeConfig.from_file(settings.config)
    warnings: list[str] = []
    lexicon = Lexicon.from_file(cfg.lexicon_path(settings.lexicon)) if cfg.query.expansion else None

    if store is None:
        if not settings.database_url:
            raise RuntimeError("KNOWLEDGE_DATABASE_URL is not set (see .env.example)")
        from ..adapters.postgres import PostgresCorpus

        store = PostgresCorpus(settings.database_url, min_size=settings.db_pool_min, max_size=settings.db_pool_max,
                               statement_timeout_ms=settings.db_statement_timeout_ms)
        store.open()
        if settings.term_stats:
            import threading

            def _stats() -> None:
                try:
                    store.load_stats()  # type: ignore[union-attr]
                except Exception as e:  # noqa: BLE001 - ranking works without IDF, only less well
                    log.warning("term statistics not loaded: %s", e)

            if stats_in_background:  # the server answers at once; ranking uses IDF as soon as it is loaded
                threading.Thread(target=_stats, name="term-stats", daemon=True).start()
            else:
                _stats()

    if semantic is None and settings.qdrant_url:
        from ..adapters.qdrant import QdrantSemantic

        semantic = QdrantSemantic(settings.qdrant_url, api_key=settings.qdrant_api_key,
                                  collection=settings.qdrant_collection, timeout_s=settings.qdrant_timeout_s)
    if embedder is None and semantic is not None and load_models:
        try:
            from ..adapters.models import E5Embedder

            t = time.perf_counter()
            embedder = E5Embedder(settings.embed_model, cache_dir=settings.resolved_embed_cache_dir(),
                                  threads=settings.embed_threads)
            if settings.warmup:
                embedder.embed_query("Franchise und Selbstbehalt")
            log.info("embedder %s loaded in %.1fs", settings.embed_model, time.perf_counter() - t)
        except Exception as e:  # noqa: BLE001 - keyword search still works
            log.error("embedder %s failed to load: %s", settings.embed_model, e)
            warnings.append(f"embedding model unavailable ({e.__class__.__name__}): keyword only")
            embedder = None
    if reranker is None and (cfg.rerank.enabled or with_reranker) and load_models:
        try:
            from ..adapters.models import CrossEncoderReranker

            t = time.perf_counter()
            reranker = CrossEncoderReranker(cfg.rerank.model, cache_dir=settings.rerank_cache_dir,
                                            threads=settings.embed_threads)
            if settings.warmup:
                reranker.score("Franchise", ["Die Franchise ist ein fester Betrag pro Jahr."])
            log.info("reranker %s loaded in %.1fs", cfg.rerank.model, time.perf_counter() - t)
        except Exception as e:  # noqa: BLE001
            log.error("reranker %s failed to load: %s", cfg.rerank.model, e)
            warnings.append(f"reranker unavailable ({e.__class__.__name__})")
            reranker = None

    supplements = None
    if cfg.supplements.enabled:
        folder = cfg.supplements_path()
        if folder.is_dir():
            supplements = SupplementIndex.load(folder)
        else:
            warnings.append(f"supplements folder not found: {folder}")
    search = SearchService(store=store, semantic=semantic, embedder=embedder, lexicon=lexicon, config=cfg,
                           reranker=reranker, supplements=supplements)
    return Container(settings=settings, config=cfg, store=store, semantic=semantic, embedder=embedder,
                     reranker=reranker, lexicon=lexicon, search=search, documents=DocumentService(store),
                     startup_warnings=warnings)
