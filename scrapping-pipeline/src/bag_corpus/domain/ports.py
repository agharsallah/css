"""What the application needs from the outside world. Adapters in ``infrastructure`` implement these; tests use
in-memory fakes. Nothing here knows about HTTP, SQL or Qdrant."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from bag_corpus.domain.chunking import Chunk
from bag_corpus.domain.model import (
    ChangeKind,
    DocumentRef,
    FetchedFile,
    Language,
    PageKey,
    PageLocator,
    PageSnapshot,
    SourceKind,
)


class SiteUnavailable(RuntimeError):
    """The site keeps failing (circuit breaker open): stop the run instead of hammering it."""


class NoContent(RuntimeError):
    """The URL answers but carries no article content (a listing or search page)."""


class FetchDisallowed(RuntimeError):
    """robots.txt does not allow this URL."""


@dataclass(frozen=True, slots=True)
class PressReleaseHit:
    external_id: str
    lang: Language
    group_id: str
    title: str
    published_at: datetime | None
    updated_at: datetime | None
    lead: str = ""
    extra: dict = field(default_factory=dict)


class PageSource(Protocol):
    """A site whose pages are collected: the BAG CMS, css.ch."""

    def site_marker(self) -> str | None: ...                       # changes whenever the site publishes
    def page_locators(self, langs: Sequence[Language]) -> list[PageLocator]: ...
    def fetch_page(self, locator: PageLocator) -> PageSnapshot | None: ...      # None: gone (404)
    def fetch_file(self, ref: DocumentRef, *, etag: str | None, last_modified: str | None) -> FetchedFile: ...


class SiteGateway(PageSource, Protocol):
    """The BAG site: pages plus the federal news service."""

    def press_releases(self, lang: Language, since: datetime | None) -> Iterator[PressReleaseHit]: ...
    def fetch_press_release(self, hit: PressReleaseHit) -> PageSnapshot | None: ...


@dataclass(frozen=True, slots=True)
class SaveResult:
    change: ChangeKind
    page_id: int
    version_id: int
    version_no: int


@dataclass(frozen=True, slots=True)
class PendingDocument:
    """An asset key a live page links to that is neither stored nor permanently skipped."""

    ref: DocumentRef
    previous_sha256: str | None       # bytes of the document's current version, if any


@dataclass(frozen=True, slots=True)
class StoredDocument:
    ref: DocumentRef
    sha256: str
    size_bytes: int
    blob_path: str
    etag: str | None
    last_modified: str | None
    extraction_status: str          # ok | empty | unsupported | failed
    extractor: str | None
    page_count: int | None
    markdown: str


@dataclass(frozen=True, slots=True)
class IndexItem:
    """A current version waiting to be (re)indexed."""

    owner_key: str                  # page:ld_10585 | press_release:… | document:<media id>
    owner_kind: str
    version_id: int
    lang: str
    title: str
    url: str
    markdown: str
    payload: dict                   # filterable metadata copied into every chunk


class RunLog(Protocol):
    def start_run(self, kind: str, *, trigger: str, params: dict, parent: int | None = None,
                  site_marker: str | None = None) -> int: ...
    def finish_run(self, run_id: int, *, status: str, stats: dict, error: str | None = None) -> None: ...
    def last_run(self, kind: str, *, statuses: Sequence[str] = ("succeeded",)) -> dict | None: ...
    def try_lock(self, name: str) -> bool: ...
    def unlock(self, name: str) -> None: ...
    def close_interrupted(self, kind: str) -> int: ...   # runs of this kind (and their parents) left "running"


class FetchLog(Protocol):
    def log_fetch(self, record: dict) -> None: ...
    def flush(self) -> None: ...


class PageRepository(Protocol):
    def save_snapshot(self, snapshot: PageSnapshot, *, run_id: int,
                      store_raw: Callable[[], tuple[str, str]] | None = None) -> SaveResult: ...
    def touch(self, key: PageKey, *, run_id: int) -> None: ...               # seen, content not re-fetched
    def current_source_updated_at(self, key: PageKey) -> datetime | None: ...
    def mark_missing(self, source: SourceKind, *, run_id: int, langs: Sequence[Language],
                     threshold: int) -> list[PageKey]: ...


class DocumentRepository(Protocol):
    def pending_documents(self, *, mime_types: set[str], limit: int | None = None) -> list[PendingDocument]: ...
    def save_document(self, stored: StoredDocument, *, run_id: int) -> int: ...
    def record_skip(self, ref: DocumentRef, *, reason: str, detail: str) -> None: ...
    def refresh_document_liveness(self) -> int: ...      # tombstone documents no live page links to


class IndexRepository(Protocol):
    def items_to_index(self, *, model: str, limit: int | None = None) -> list[IndexItem]: ...
    def replace_chunks(self, item: IndexItem, chunks: Sequence[Chunk], ids: Sequence[str]) -> None: ...
    def mark_indexed(self, item: IndexItem, *, model: str, chunk_count: int) -> None: ...
    def owners_to_unindex(self) -> list[str]: ...
    def forget_owner(self, owner_key: str) -> None: ...


class ExportRepository(Protocol):
    def export_rows(self) -> Iterable[dict]: ...          # current, live pages and documents with their metadata


class BlobStore(Protocol):
    def put(self, data: bytes, *, kind: str, extension: str, compress: bool = True) -> tuple[str, str]: ...
    def get(self, path: str) -> bytes: ...


class TextExtractor(Protocol):
    name: str
    def supports(self, mime_type: str) -> bool: ...
    def extract(self, data: bytes, mime_type: str) -> tuple[str, int | None]: ...   # markdown, page count


class Embedder(Protocol):
    model_name: str
    dimension: int
    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class VectorIndex(Protocol):
    def ensure_collection(self, dimension: int, model: str) -> None: ...
    def upsert(self, ids: Sequence[str], vectors: Sequence[list[float]], payloads: Sequence[dict]) -> None: ...
    def delete_owner(self, owner_key: str, *, keep_ids: Sequence[str] = ()) -> None: ...
    def count(self) -> int | None: ...
