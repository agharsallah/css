"""Two layers of configuration.

* ``Settings`` (environment / ``.env``, prefix ``KNOWLEDGE_``): endpoints, secrets, model names, port.
* ``KnowledgeConfig`` (``config/knowledge.yaml``, path overridable with ``KNOWLEDGE_CONFIG``): every ranking weight
  and limit. Each key has a default here, so the YAML only needs what it changes.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Environment variables (``KNOWLEDGE_*``), also read from ``knowledge-api/.env``."""

    model_config = SettingsConfigDict(env_prefix="KNOWLEDGE_", env_file=PROJECT_ROOT / ".env", extra="ignore")

    database_url: str | None = None
    db_pool_min: int = 1
    db_pool_max: int = 8
    db_statement_timeout_ms: int = 8000
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "bag_corpus"
    qdrant_timeout_s: float = 5.0
    embed_model: str = "Xenova/multilingual-e5-large-q8"
    embed_cache_dir: Path | None = None  # default: see resolved_embed_cache_dir()
    embed_threads: int | None = None
    rerank_cache_dir: Path = PROJECT_ROOT / ".cache" / "models"
    config: Path = PROJECT_ROOT / "config" / "knowledge.yaml"
    lexicon: Path | None = None  # default: lexicon_file in knowledge.yaml, relative to it
    api_key: str | None = None
    host: str = "127.0.0.1"
    port: int = 8030
    cors_origins: str = ""  # comma-separated; empty = CORS off
    log_level: str = "INFO"
    warmup: bool = True
    term_stats: bool = True  # load IDF statistics at startup (background thread)

    def resolved_embed_cache_dir(self) -> Path:
        """``KNOWLEDGE_EMBED_CACHE_DIR`` if set; else the scrapping pipeline's model cache when it holds a complete copy
        of the model (no second download); else ``knowledge-api/.cache/models``."""
        if self.embed_cache_dir:
            return self.embed_cache_dir
        shared = SHARED_MODEL_CACHE
        repo = CUSTOM_MODEL_FILES.get(self.embed_model)
        if repo and any(shared.glob(f"models--{repo[0].replace('/', '--')}/snapshots/*/{repo[1]}")):
            return shared
        return self.rerank_cache_dir


SHARED_MODEL_CACHE = PROJECT_ROOT.parent / "scrapping-pipeline" / "data" / "models"
CUSTOM_MODEL_FILES = {"Xenova/multilingual-e5-large-q8": ("Xenova/multilingual-e5-large", "onnx/model_quantized.onnx")}


# ---------------------------------------------------------------- knowledge.yaml


class Retrieval(BaseModel):
    semantic_k: int = 40
    keyword_k: int = 40
    page_keyword_k: int = 25
    exact_k: int = 20
    rrf_k: int = 60
    weight_semantic: float = 1.0
    weight_keyword: float = 1.0
    weight_page_keyword: float = 1.0
    weight_exact: float = 1.0
    keyword_rank_function: str = "ts_rank"  # ts_rank | ts_rank_cd
    keyword_rank_normalization: int = 1
    common_df: float = 0.1  # a term group in more than this share of documents does not select, it only ranks
    fused_pool: int = 60  # candidates kept after fusion
    semantic_pivot_lang: str | None = "de"  # non-German queries: interleave vector hits in this language
    semantic_min_score: float = 0.0  # drop semantic hits below this cosine
    empty_below_semantic: float = 0.0  # off-topic guard (0 = off): see SearchService._nothing_relevant
    search_unchunked_pages: bool = True
    timeout_s: float = 8.0
    exact_timeout_s: float = 1.5  # hybrid mode: total time the exact lookup may take (exact mode: timeout_s)
    max_exact_patterns: int = 3


class Query(BaseModel):
    expansion: bool = True
    chunk_langs_always: list[str] = Field(default_factory=lambda: ["de"])
    max_terms_per_lang: int = 24
    min_token_len: int = 2
    exact_detection: bool = True
    lexicon_file: str = "lexicon.yaml"


class Rule(BaseModel):
    """A domain-prior rule: multiplies the score when every given condition holds."""

    name: str
    factor: float
    sites: list[str] | None = None
    kinds: list[str] | None = None
    content_types: list[str] | None = None
    keywords: list[str] | None = None  # any of them in url / title / breadcrumb (lower-case substring)
    not_keywords: list[str] | None = None  # none of them in url / title / breadcrumb
    unless_query: list[str] | None = None  # the rule is skipped when the query contains one of these


class Ranking(BaseModel):
    domain_rules: list[Rule] = Field(default_factory=list)
    max_domain_boost: float = 2.0
    min_domain_boost: float = 0.2
    lang_match_boost: float = 1.05
    recency_weight: float = 0.03
    recency_half_life_days: int = 730
    insurance_keywords: list[str] = Field(default_factory=list)  # "insurance-relevant" (eval domain precision)


class Rerank(BaseModel):
    enabled: bool = False
    model: str = "jinaai/jina-reranker-v2-base-multilingual"
    top_n: int = 20
    alpha: float = 0.7  # final = boost * (alpha * rerank + (1 - alpha) * fused_norm)
    max_chars: int = 1200


class Diversify(BaseModel):
    max_per_page: int = 2
    max_per_group: int = 2
    same_page_penalty: float = 0.85
    near_duplicate_jaccard: float = 0.6


class Context(BaseModel):
    neighbour_min_chars: int = 500
    neighbour_max_add_chars: int = 1200
    neighbour_window: int = 1
    page_window_chars: int = 1400
    page_candidates: int = 12  # whole-page candidates cut into windows per query


class Packing(BaseModel):
    min_passage_chars: int = 250


class Supplements(BaseModel):
    """Curated official pages beyond the BAG / css.ch corpus (corpus/supplements): cantons, other countries."""

    enabled: bool = True
    dir: str = "../corpus/supplements"  # relative to knowledge.yaml
    limit: int = 2  # supplement passages per answer at most
    min_score: float = 4.0  # BM25 score to add a passage when the question names no region
    max_chars: int = 1400  # per supplement passage


class KnowledgeConfig(BaseModel):
    """Everything in ``config/knowledge.yaml``."""

    retrieval: Retrieval = Field(default_factory=Retrieval)
    query: Query = Field(default_factory=Query)
    ranking: Ranking = Field(default_factory=Ranking)
    rerank: Rerank = Field(default_factory=Rerank)
    diversify: Diversify = Field(default_factory=Diversify)
    context: Context = Field(default_factory=Context)
    packing: Packing = Field(default_factory=Packing)
    supplements: Supplements = Field(default_factory=Supplements)
    source: str | None = None  # path it was read from

    @classmethod
    def from_file(cls, path: Path) -> KnowledgeConfig:
        data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls.model_validate({**data, "source": str(path)})

    def lexicon_path(self, override: Path | None = None) -> Path:
        if override:
            return override
        base = Path(self.source).parent if self.source else PROJECT_ROOT / "config"
        return base / self.query.lexicon_file

    def supplements_path(self) -> Path:
        base = Path(self.source).parent if self.source else PROJECT_ROOT / "config"
        return (base / self.supplements.dir).resolve()


@functools.cache
def get_settings() -> Settings:
    return Settings()
