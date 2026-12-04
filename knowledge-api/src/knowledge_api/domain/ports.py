"""Ports: what the search pipeline needs from the outside world. Adapters (Postgres, Qdrant, fastembed) implement
them; tests use in-memory fakes. Swapping a strategy = another adapter behind the same port."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from .models import Candidate


class StoreUnavailable(RuntimeError):
    """The corpus store (Postgres) cannot be reached: the API answers 503."""


class Embedder(Protocol):
    model_name: str

    def embed_query(self, text: str) -> list[float]: ...


class SemanticIndex(Protocol):
    """Vector search over chunks (all languages share one vector space)."""

    def search(self, vector: list[float], *, limit: int, sites: list[str] | None = None,
               content_types: list[str] | None = None, exclude_ids: Sequence[str] = (),
               langs: Sequence[str] | None = None) -> list[Candidate]: ...

    def healthy(self) -> bool: ...


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: Sequence[str]) -> list[float]: ...


class CorpusStore(Protocol):
    """Full-text, exact and metadata access to the corpus (Postgres query layer)."""

    def keyword_chunks(self, groups: dict[str, list[list[str]]], *, limit: int, sites: list[str] | None,
                       content_types: list[str] | None, rank_function: str = "ts_rank",
                       normalization: int = 1, common_df: float = 0.1) -> list[Candidate]:
        """Chunks matching the synonym groups (lang -> groups of terms), each language with its own stemming,
        best first (IDF-weighted)."""
        ...

    def keyword_pages(self, groups: dict[str, list[list[str]]], *, limit: int, sites: list[str] | None,
                      content_types: list[str] | None, rank_function: str = "ts_rank",
                      normalization: int = 1, common_df: float = 0.1) -> list[Candidate]:
        """Whole pages that have no chunks (not indexed yet, or a language not chunked), best first."""
        ...

    def exact(self, patterns: Sequence[str], *, limit: int, langs: Sequence[str] | None,
              sites: list[str] | None, content_types: list[str] | None) -> list[Candidate]:
        """Chunks and unchunked pages containing any of the regex patterns (case-insensitive)."""
        ...

    def pages(self, content_ids: Sequence[str], *, urls: Sequence[str] = (), markdown_ids: Sequence[str] = (),
              max_markdown: int = 60000) -> dict[str, dict[str, Any]]:
        """Page metadata by content id (site, kind, content_type, translation_group, breadcrumb, dates, …), with the
        page's ``markdown`` for the ids in ``markdown_ids``."""
        ...

    def markdown(self, content_ids: Sequence[str], max_chars: int = 60000) -> dict[str, str]: ...

    def neighbours(self, wanted: Sequence[tuple[str, int]], window: int) -> dict[str, list[dict[str, Any]]]:
        """For (content_id, ordinal) pairs: the chunks of that page with ordinal within ``window``."""
        ...

    def urls_in_lang(self, groups: Sequence[str], lang: str) -> dict[str, str]: ...

    def document(self, content_id: str) -> dict[str, Any] | None: ...

    def translation(self, group: str, lang: str) -> dict[str, Any] | None: ...

    def translations(self, group: str) -> dict[str, str]: ...

    def chunks_of(self, content_id: str) -> list[dict[str, Any]]: ...

    def healthy(self) -> bool: ...
