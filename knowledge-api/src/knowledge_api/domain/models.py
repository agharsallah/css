"""Public data shapes of the knowledge API (request, passage, response) and the internal search candidate.

The request/response models are the fixed contract with answer-engine: fields may be added (optional), never
renamed or removed. ``Candidate`` is internal: one passage on its way through the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

LANGS = ("de", "fr", "it", "en")
Lang = Literal["de", "fr", "it", "en"]
Mode = Literal["hybrid", "semantic", "keyword", "exact"]
Site = Literal["css.ch", "bag.admin.ch"]


def normalize_lang(value: str | None) -> str | None:
    """``de``/``fr``/``it``/``en`` as given; any locale css-config knows (``fr-CH``, ``gsw-LU``, ``Bern-gsw-BE``) is
    reduced to its language. Unknown values raise ``ValueError`` (a 422 for the caller)."""
    if value is None or value == "":
        return None
    v = value.strip()
    if v.lower() in LANGS:
        return v.lower()
    try:
        from css_config import locales

        code = locales.resolve(v)
        if code:
            language = locales.get(code).language
            if language in LANGS:
                return language
    except Exception:  # noqa: BLE001 - css-config missing or broken: only the plain codes are accepted
        pass
    raise ValueError(f"lang must be one of {', '.join(LANGS)} (or a Swiss locale code such as fr-CH), got {value!r}")


class SearchRequest(BaseModel):
    """Body of ``POST /v1/search``."""

    model_config = ConfigDict(extra="ignore")

    query: str = Field(..., min_length=1, max_length=500,
                       description="The question or a search phrase (de/fr/it/en). Standard German for Swiss German.")
    lang: str | None = Field(None, description="Answer language: de|fr|it|en (locale codes like fr-CH accepted).")
    top_k: int = Field(5, ge=1, le=15, description="Passages to return.")
    max_chars: int = Field(6000, ge=500, le=20000, description="Total budget for all returned `text`.")
    sites: list[Site] | None = Field(None, description="Restrict to these sites.")
    content_types: list[str] | None = Field(None, description="e.g. ['insurance', 'service'] or BAG types.")
    mode: Mode = Field("hybrid", description="Retrieval strategy.")
    insurance_focus: bool = Field(True, description="Boost basic health-insurance content, demote magazine/press.")
    expand_context: bool = Field(True, description="Add neighbouring chunks of the same section when short.")
    exclude_ids: list[str] = Field(default_factory=list, description="Passage ids already given to the model.")
    published_after: date | None = Field(None, description="Only content published/updated after this date.")
    # additions to the contract (optional)
    expand_query: bool = Field(True, description="Multilingual insurance-lexicon query expansion (keyword search).")
    rerank: bool | None = Field(None, description="Cross-encoder rerank: null = server default (config).")
    trace_id: str | None = Field(None, max_length=128, pattern=r"^[A-Za-z0-9._:\-]+$",
                                 description="The caller's turn id (orchestrator trace): logged and echoed, nothing "
                                             "else. The X-Trace-Id header works on every endpoint.")

    @field_validator("lang", mode="before")
    @classmethod
    def _lang(cls, v: str | None) -> str | None:
        return normalize_lang(v)

    @field_validator("query")
    @classmethod
    def _query(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("query must not be blank")
        return v.strip()


class Signals(BaseModel):
    """Why a passage ranks where it does (debugging, never needed to use the result)."""

    model_config = ConfigDict(extra="allow")

    semantic_rank: int | None = None
    keyword_rank: int | None = None
    exact: bool = False
    domain_boost: float = 1.0
    rerank: float | None = None
    # additions
    semantic_score: float | None = None
    page_keyword: bool = False
    lang_match: bool = False
    expanded: list[int] = Field(default_factory=list)


class Passage(BaseModel):
    """One result of ``POST /v1/search``."""

    id: str
    content_id: str
    title: str
    section: str = ""
    url: str
    url_in_lang: str
    site: str
    publisher: str
    kind: str
    content_type: str | None = None
    lang: str
    text: str
    score: float
    published_at: datetime | None = None
    updated_at: datetime | None = None
    signals: Signals = Field(default_factory=Signals)
    # additions
    translation_group: str | None = None
    source: Literal["chunk", "page", "supplement"] = "chunk"  # supplement: corpus/supplements (cantons, countries)


class QueryAnalysis(BaseModel):
    """What the service understood of the query (an optional addition to the response)."""

    query_lang: str | None = None
    exact_terms: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    keyword_langs: list[str] = Field(default_factory=list)


class SearchResponse(BaseModel):
    """Response of ``POST /v1/search``."""

    query: str
    lang: str | None = None
    expanded_queries: list[str] = Field(default_factory=list)
    results: list[Passage] = Field(default_factory=list)
    total_chars: int = 0
    took_ms: int = 0
    warnings: list[str] = Field(default_factory=list)
    # additions
    mode: str = "hybrid"
    analysis: QueryAnalysis | None = None
    timings_ms: dict[str, int] = Field(default_factory=dict)
    trace_id: str | None = None  # the request's trace_id (or X-Trace-Id header), echoed


class DocumentResponse(BaseModel):
    """Response of ``GET /v1/documents/{content_id}``."""

    content_id: str
    title: str
    url: str
    site: str
    publisher: str
    lang: str
    updated_at: datetime | None = None
    text: str
    truncated: bool = False
    sections: list[str] = Field(default_factory=list)
    # additions
    kind: str | None = None
    content_type: str | None = None
    published_at: datetime | None = None
    translation_group: str | None = None
    translations: dict[str, str] = Field(default_factory=dict)
    section: str | None = None


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    postgres: bool
    qdrant: bool
    embedder: str
    # additions
    reranker: str | None = None
    version: str = "0.1.0"


def site_of(kind: str | None, content_id: str) -> str:
    """css.ch for its pages and its files (``document:css_…``), bag.admin.ch for everything else."""
    if kind == "css_page" or content_id.startswith("css_page:") or content_id.startswith("document:css_"):
        return "css.ch"
    return "bag.admin.ch"


def publisher_of(site: str) -> str:
    return "CSS" if site == "css.ch" else "BAG"


@dataclass
class Candidate:
    """One passage moving through the pipeline. ``key`` is the fusion identity: the chunk id, or for a page found as a
    whole (not chunked) ``page:<content_id>`` until a window of it is chosen."""

    key: str
    content_id: str
    source: Literal["chunk", "page"] = "chunk"
    lang: str = "de"
    title: str = ""
    url: str = ""
    kind: str | None = None
    site: str = "bag.admin.ch"
    heading_path: list[str] = field(default_factory=list)
    ordinal: int | None = None
    text: str = ""
    content_type: str | None = None
    translation_group: str | None = None
    breadcrumb: list[str] = field(default_factory=list)
    description: str | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    # retrieval signals
    semantic_rank: int | None = None
    semantic_score: float | None = None
    keyword_rank: int | None = None
    page_keyword_rank: int | None = None
    exact_rank: int | None = None
    fused: float = 0.0
    domain_boost: float = 1.0
    lang_match: bool = False
    recency: float = 0.0
    rerank: float | None = None
    final: float = 0.0
    expanded: list[int] = field(default_factory=list)
    window_id: int | None = None
    page_windows: list = field(default_factory=list, repr=False)  # a whole page cut into windows

    @property
    def id(self) -> str:
        """The passage id returned to callers: the chunk id, or ``<content_id>#w<n>`` for a window of a whole page."""
        if self.source == "page":
            return f"{self.content_id}#w{self.window_id or 0}"
        return self.key

    @property
    def section(self) -> str:
        return " > ".join(p for p in self.heading_path if p)
