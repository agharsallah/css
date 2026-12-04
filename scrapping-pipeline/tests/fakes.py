"""In-memory fakes of the ports and test-data builders.

``InMemoryCorpus`` mirrors the semantics of ``PostgresCorpus`` (versions only on a fingerprint change, missing-run
counting, pending documents, same-bytes mapping, skip retry rules, index bookkeeping, export rows). The contract
tests in ``test_repository_contract.py`` run the same scenarios against both, so the fake cannot drift silently.
"""

from __future__ import annotations

import dataclasses
import itertools
import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from bag_corpus.application.context import Context, StepResult
from bag_corpus.config import Settings
from bag_corpus.domain.chunking import Chunk
from bag_corpus.domain.model import (
    ChangeKind,
    DocumentRef,
    FetchedFile,
    FetchOutcome,
    Language,
    PageKey,
    PageLocator,
    PageSnapshot,
    SourceKind,
    Translation,
    classify_change,
    sha256_bytes,
)
from bag_corpus.domain.ports import IndexItem, PendingDocument, PressReleaseHit, SaveResult, StoredDocument
from bag_corpus.infrastructure.storage import FileBlobStore

BASE = "https://www.bag.admin.ch"
FIXTURES = Path(__file__).parent / "fixtures"
T0 = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)


# ---------------------------------------------------------------- real-site fixture files
def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def fixture_json(name: str):  # noqa: ANN201
    return json.loads(fixture_bytes(name))


# ---------------------------------------------------------------- builders
def make_ref(media_id: str = "M1", asset_key: str | None = None, *, mime_type: str = "application/pdf",
             size_bytes: int | None = 1000, lang: Language | None = Language.DE, filename: str | None = None,
             title: str = "A document") -> DocumentRef:
    filename = filename or f"{media_id}.pdf"
    url = f"{BASE}/dam/{lang or 'de'}/sd-web/{media_id}/{filename}"
    return DocumentRef(media_id=media_id, asset_key=asset_key or f"2026/01/01/{media_id}-v1.pdf", download_url=url,
                       public_url=url, filename=filename, mime_type=mime_type, size_bytes=size_bytes, title=title,
                       description="", lang=lang, source_updated_at=None, document_date=None)


def make_snapshot(external_id: str = "ld_1", *, lang: Language = Language.DE, slug: str | None = None,
                  title: str = "Title", markdown: str | None = None, documents: Sequence[DocumentRef] = (),
                  source: SourceKind = SourceKind.PAGE, source_updated_at: datetime | None = None,
                  robots: str = "all", metadata: dict | None = None, group_id: str | None = "G1",
                  published_at: datetime | None = None, raw: bytes = b'{"raw": true}') -> PageSnapshot:
    slug = slug if slug is not None else external_id.replace("_", "-")
    markdown = markdown if markdown is not None else f"# {title}\n\nSome body text about {external_id}.\n"
    return PageSnapshot(
        key=PageKey(source, external_id), lang=lang, url=f"{BASE}/{lang}/{slug}", slug=slug, title=title,
        description="", content_type="content-page", group_id=group_id,
        translations=[Translation(Language.FR, f"{BASE}/fr/{slug}-fr")], published_at=published_at,
        source_updated_at=source_updated_at, markdown=markdown, documents=list(documents),
        metadata={"robots": robots, "related": [], "unknown_components": {}, **(metadata or {})}, raw=raw,
    )


def make_hit(external_id: str = "bag_1", *, lang: Language = Language.DE, updated_at: datetime | None = T0,
             group_id: str = "grp1", title: str = "Press release") -> PressReleaseHit:
    return PressReleaseHit(external_id=external_id, lang=lang, group_id=group_id, title=title,
                           published_at=T0, updated_at=updated_at, extra={"kind": "CONTENT_HUB"})


def make_context(settings: Settings, run_id: int) -> Context:
    return Context(settings=settings, blobs=FileBlobStore(settings.raw_dir), run_id=run_id, trigger="test")


def run_step(runs, settings: Settings, kind: str, action: Callable[[Context], StepResult],  # noqa: ANN001
             *, site_marker: str | None = None) -> StepResult:
    """Run one use case the way the pipeline does: its own crawl run, finished with the step's stats."""
    run_id = runs.start_run(kind, trigger="test", params={}, site_marker=site_marker)
    result = action(make_context(settings, run_id))
    runs.finish_run(run_id, status=result.status, stats=result.as_stats())
    return result


# ---------------------------------------------------------------- site
class FakeSite:
    """SiteGateway over dictionaries. ``requests`` logs every call that would cost the real site a request."""

    def __init__(self) -> None:
        self.marker: str | None = None
        self.pages: dict[tuple[str, str], PageSnapshot | Exception | None] = {}
        self.hits: dict[Language, list[PressReleaseHit]] = {}
        self.releases: dict[str, PageSnapshot | Exception | None] = {}
        self.files: dict[str, bytes | Exception | FetchOutcome] = {}
        self.requests: list[tuple[str, str]] = []
        self.since_requested: list[datetime | None] = []

    def publish(self, snapshot: PageSnapshot) -> None:
        self.pages[(snapshot.lang.value, snapshot.slug)] = snapshot

    def unpublish(self, snapshot: PageSnapshot) -> None:
        del self.pages[(snapshot.lang.value, snapshot.slug)]

    def site_marker(self) -> str | None:
        self.requests.append(("marker", ""))
        return self.marker

    def page_locators(self, langs: Sequence[Language]) -> list[PageLocator]:
        self.requests.append(("inventory", ""))
        wanted = {x.value for x in langs}
        return [PageLocator(SourceKind.PAGE, Language(lang), slug, f"{BASE}/{lang}/{slug}")
                for lang, slug in sorted(self.pages) if lang in wanted]

    def fetch_page(self, locator: PageLocator) -> PageSnapshot | None:
        self.requests.append(("page", locator.slug))
        value = self.pages.get((locator.lang.value, locator.slug))
        if isinstance(value, Exception):
            raise value
        return value

    def press_releases(self, lang: Language, since: datetime | None) -> Iterator[PressReleaseHit]:
        self.requests.append(("news-search", lang.value))
        self.since_requested.append(since)
        yield from self.hits.get(lang, [])

    def fetch_press_release(self, hit: PressReleaseHit) -> PageSnapshot | None:
        self.requests.append(("press_release", hit.external_id))
        value = self.releases.get(hit.external_id)
        if isinstance(value, Exception):
            raise value
        return value

    def fetch_file(self, ref: DocumentRef, *, etag: str | None, last_modified: str | None) -> FetchedFile:
        self.requests.append(("document", ref.download_url))
        value = self.files.get(ref.download_url, FetchOutcome.NOT_FOUND)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, FetchOutcome):
            return FetchedFile(ref, value)
        return FetchedFile(ref, FetchOutcome.OK, content=value, sha256=sha256_bytes(value), etag='"e1"')


class FakeExtractor:
    """Text files are 'extracted' to their own text; content starting with BROKEN raises like a corrupt PDF."""

    name = "fake"

    def supports(self, mime_type: str) -> bool:
        return mime_type in ("application/pdf", "text/plain")

    def extract(self, data: bytes, mime_type: str) -> tuple[str, int | None]:
        if data.startswith(b"BROKEN"):
            raise ValueError("cannot parse file")
        return data.decode(), 1


class FakeVectorIndex:
    def __init__(self) -> None:
        self.points: dict[str, tuple[list[float], dict]] = {}
        self.collection: tuple[int, str] | None = None

    def ensure_collection(self, dimension: int, model: str) -> None:
        self.collection = (dimension, model)

    def upsert(self, ids: Sequence[str], vectors: Sequence[list[float]], payloads: Sequence[dict]) -> None:
        assert self.collection is not None, "upsert before ensure_collection"
        for i, v, p in zip(ids, vectors, payloads, strict=True):
            assert len(v) == self.collection[0]
            self.points[i] = (v, p)

    def delete_owner(self, owner_key: str, *, keep_ids: Sequence[str] = ()) -> None:
        keep = set(keep_ids)
        for pid in [p for p, (_, payload) in self.points.items() if payload["owner_key"] == owner_key]:
            if pid not in keep:
                del self.points[pid]

    def count(self) -> int | None:
        return len(self.points)

    def ids_of(self, owner_key: str) -> set[str]:
        return {p for p, (_, payload) in self.points.items() if payload["owner_key"] == owner_key}


# ---------------------------------------------------------------- corpus
@dataclass
class _PageVersion:
    id: int
    version_no: int
    change: ChangeKind
    fingerprint: str
    snapshot: PageSnapshot
    run_id: int
    fetched_at: datetime


@dataclass
class _Page:
    id: int
    key: PageKey
    lang: str
    first_seen_at: datetime
    last_seen_run: int
    indexable: bool = True
    missing_runs: int = 0
    removed_at: datetime | None = None
    current: _PageVersion | None = None
    versions: list[_PageVersion] = field(default_factory=list)


@dataclass
class _DocVersion:
    id: int
    version_no: int
    stored: StoredDocument
    run_id: int
    fetched_at: datetime


@dataclass
class _Doc:
    id: int
    media_id: str
    first_seen_at: datetime
    removed_at: datetime | None = None
    current: _DocVersion | None = None
    versions: list[_DocVersion] = field(default_factory=list)


@dataclass
class _Skip:
    reason: str
    detail: str
    attempts: int
    last_attempt_at: datetime


class InMemoryCorpus:
    """RunLog, PageRepository, DocumentRepository, IndexRepository and ExportRepository in memory."""

    def __init__(self) -> None:
        self.now = T0
        self._ids = itertools.count(1)
        self.runs: dict[int, dict] = {}
        self._locks: set[str] = set()
        self._locks_elsewhere: set[str] = set()
        self.pages: dict[PageKey, _Page] = {}
        self.docs: dict[str, _Doc] = {}
        self.assets: dict[str, int] = {}          # asset key -> document version id
        self.skips: dict[str, _Skip] = {}
        self.chunks: dict[str, list[tuple[str, Chunk]]] = {}
        self.index_state: dict[str, tuple[int, str, int]] = {}

    # ------------------------------------------------------------ RunLog
    def start_run(self, kind: str, *, trigger: str, params: dict, parent: int | None = None,
                  site_marker: str | None = None) -> int:
        self.now += timedelta(minutes=1)
        run_id = next(self._ids)
        self.runs[run_id] = {"id": run_id, "kind": kind, "trigger": trigger, "params": params,
                             "parent_run_id": parent, "site_marker": site_marker, "status": "running",
                             "stats": {}, "error": None, "started_at": self.now}
        return run_id

    def finish_run(self, run_id: int, *, status: str, stats: dict, error: str | None = None) -> None:
        self.runs[run_id].update(status=status, stats=stats, error=error)

    def last_run(self, kind: str, *, statuses: Sequence[str] = ("succeeded",)) -> dict | None:
        runs = [r for r in self.runs.values() if r["kind"] == kind and r["status"] in statuses]
        return max(runs, key=lambda r: (r["started_at"], r["id"]), default=None)

    def close_interrupted(self, kind: str) -> int:
        stale = [r for r in self.runs.values() if r["kind"] == kind and r["status"] == "running"]
        for r in stale:
            r.update(status="aborted", error="interrupted")
            parent = self.runs.get(r["parent_run_id"])
            if parent and parent["status"] == "running":
                parent.update(status="aborted", error="interrupted")
        return len(stale)

    def try_lock(self, name: str) -> bool:
        if name in self._locks_elsewhere:
            return False
        self._locks.add(name)
        return True

    def unlock(self, name: str) -> None:
        self._locks.discard(name)

    def hold_lock_elsewhere(self, name: str) -> None:
        """Another process (e.g. the nightly run) holds this step's lock."""
        self._locks_elsewhere.add(name)

    def holds_lock(self, name: str) -> bool:
        return name in self._locks

    # ------------------------------------------------------------ PageRepository
    def save_snapshot(self, snapshot: PageSnapshot, *, run_id: int,
                      store_raw: Callable[[], tuple[str, str]] | None = None) -> SaveResult:
        fingerprint = snapshot.fingerprint()
        indexable = "noindex" not in (snapshot.metadata.get("robots") or "").lower()
        page = self.pages.get(snapshot.key)
        if page is None:
            page = _Page(id=next(self._ids), key=snapshot.key, lang=snapshot.lang.value, first_seen_at=self.now,
                         last_seen_run=run_id)
            self.pages[snapshot.key] = page
        page.lang, page.indexable, page.last_seen_run = snapshot.lang.value, indexable, run_id
        page.missing_runs, page.removed_at = 0, None
        previous = page.current.fingerprint if page.current else None
        change = classify_change(previous, fingerprint)
        if change is ChangeKind.UNCHANGED:
            assert page.current is not None
            return SaveResult(change, page.id, page.current.id, page.current.version_no)
        if store_raw:
            store_raw()
        version = _PageVersion(id=next(self._ids), version_no=len(page.versions) + 1, change=change,
                               fingerprint=fingerprint, snapshot=dataclasses.replace(snapshot), run_id=run_id,
                               fetched_at=self.now)
        page.versions.append(version)
        page.current = version
        return SaveResult(change, page.id, version.id, version.version_no)

    def touch(self, key: PageKey, *, run_id: int) -> None:
        page = self.pages.get(key)
        if page:
            page.last_seen_run, page.missing_runs, page.removed_at = run_id, 0, None

    def current_source_updated_at(self, key: PageKey) -> datetime | None:
        page = self.pages.get(key)
        return page.current.snapshot.source_updated_at if page and page.current else None

    def mark_missing(self, source: SourceKind, *, run_id: int, langs: Sequence[Language],
                     threshold: int) -> list[PageKey]:
        in_scope = [p for p in self.pages.values()
                    if p.key.source is source and p.lang in {x.value for x in langs} and p.removed_at is None]
        for p in in_scope:
            if p.last_seen_run != run_id:
                p.missing_runs += 1
        removed = [p for p in in_scope if p.missing_runs >= threshold]
        for p in removed:
            p.removed_at = self.now
        return [p.key for p in removed]

    # ------------------------------------------------------------ DocumentRepository
    def _live_versions(self) -> list[_PageVersion]:
        return [p.current for p in self.pages.values() if p.removed_at is None and p.current]

    def pending_documents(self, *, mime_types: set[str], limit: int | None = None) -> list[PendingDocument]:
        by_asset: dict[str, DocumentRef] = {}
        for version in sorted(self._live_versions(), key=lambda v: v.fetched_at, reverse=True):
            for ref in version.snapshot.documents:
                by_asset.setdefault(ref.asset_key, ref)
        out = []
        for asset_key in sorted(by_asset):
            if asset_key in self.assets:
                continue
            skip = self.skips.get(asset_key)
            if skip and (skip.reason != "error" or skip.attempts >= 3
                         or skip.last_attempt_at > self.now - timedelta(hours=20)):
                continue
            ref = by_asset[asset_key]
            doc = self.docs.get(ref.media_id)
            out.append(PendingDocument(ref, doc.current.stored.sha256 if doc and doc.current else None))
        return out[:limit] if limit is not None else out

    def save_document(self, stored: StoredDocument, *, run_id: int) -> int:
        ref = stored.ref
        doc = self.docs.get(ref.media_id)
        if doc is None:
            doc = self.docs[ref.media_id] = _Doc(id=next(self._ids), media_id=ref.media_id, first_seen_at=self.now)
        doc.removed_at = None
        if doc.current and doc.current.stored.sha256 == stored.sha256:
            self.assets.setdefault(ref.asset_key, doc.current.id)
            return doc.current.id
        version = _DocVersion(id=next(self._ids), version_no=len(doc.versions) + 1, stored=stored, run_id=run_id,
                              fetched_at=self.now)
        doc.versions.append(version)
        doc.current = version
        self.assets[ref.asset_key] = version.id
        self.skips.pop(ref.asset_key, None)
        return version.id

    def record_skip(self, ref: DocumentRef, *, reason: str, detail: str) -> None:
        previous = self.skips.get(ref.asset_key)
        attempts = previous.attempts + 1 if previous else 1
        self.skips[ref.asset_key] = _Skip(reason, detail[:2000], attempts, self.now)

    def refresh_document_liveness(self) -> int:
        live = {ref.media_id for v in self._live_versions() for ref in v.snapshot.documents}
        gone = 0
        for doc in self.docs.values():
            if doc.removed_at is None and doc.media_id not in live:
                doc.removed_at = self.now
                gone += 1
            elif doc.removed_at is not None and doc.media_id in live:
                doc.removed_at = None
        return gone

    # ------------------------------------------------------------ IndexRepository
    def _index_candidates(self) -> list[IndexItem]:
        items = []
        for p in self.pages.values():
            if p.removed_at is not None or not p.current or not p.indexable or not p.current.snapshot.markdown:
                continue
            s = p.current.snapshot
            items.append(IndexItem(
                owner_key=f"{p.key.source.value}:{p.key.external_id}", owner_kind=p.key.source.value,
                version_id=p.current.id, lang=s.lang.value, title=s.title, url=s.url, markdown=s.markdown,
                payload={"source": p.key.source.value, "content_type": s.content_type, "group_id": s.group_id,
                         "published_at": s.published_at, "source_updated_at": s.source_updated_at,
                         "version_no": p.current.version_no, "description": s.description}))
        for d in self.docs.values():
            if d.removed_at is not None or not d.current:
                continue
            st = d.current.stored
            if st.extraction_status != "ok" or not st.markdown:
                continue
            items.append(IndexItem(
                owner_key=f"document:{d.media_id}", owner_kind="document", version_id=d.current.id,
                lang=st.ref.lang.value if st.ref.lang else "und", title=st.ref.title or st.ref.filename,
                url=st.ref.public_url, markdown=st.markdown,
                payload={"source": "document", "content_type": st.ref.mime_type, "media_id": d.media_id,
                         "filename": st.ref.filename, "published_at": st.ref.document_date,
                         "version_no": d.current.version_no}))
        return items

    def items_to_index(self, *, model: str, limit: int | None = None) -> list[IndexItem]:
        todo = [i for i in self._index_candidates()
                if (state := self.index_state.get(i.owner_key)) is None
                or state[0] != i.version_id or state[1] != model]
        kinds = ("css_page", "page", "press_release", "document")
        todo.sort(key=lambda i: (kinds.index(i.owner_kind) if i.owner_kind in kinds else len(kinds), i.owner_key))
        order = ("de", "fr", "it", "en")
        todo.sort(key=lambda i: order.index(i.lang) if i.lang in order else len(order))
        return todo[:limit] if limit is not None else todo

    def replace_chunks(self, item: IndexItem, chunks: Sequence[Chunk], ids: Sequence[str]) -> None:
        self.chunks[item.owner_key] = list(zip(ids, chunks, strict=True))

    def mark_indexed(self, item: IndexItem, *, model: str, chunk_count: int) -> None:
        self.index_state[item.owner_key] = (item.version_id, model, chunk_count)

    def owners_to_unindex(self) -> list[str]:
        live = {f"{p.key.source.value}:{p.key.external_id}" for p in self.pages.values()
                if p.removed_at is None and p.current and p.indexable}
        live |= {f"document:{d.media_id}" for d in self.docs.values()
                 if d.removed_at is None and d.current and d.current.stored.extraction_status == "ok"}
        return [owner for owner in self.index_state if owner not in live]

    def forget_owner(self, owner_key: str) -> None:
        self.chunks.pop(owner_key, None)
        self.index_state.pop(owner_key, None)

    # ------------------------------------------------------------ ExportRepository
    def export_rows(self) -> Iterable[dict]:
        pages = [p for p in self.pages.values() if p.removed_at is None and p.current]
        pages.sort(key=lambda p: (p.lang, p.key.source.value, p.current.snapshot.slug))
        for p in pages:
            v = p.current
            s = v.snapshot
            yield {
                "row_kind": "page", "source": p.key.source.value, "external_id": p.key.external_id,
                "lang": s.lang.value, "slug": s.slug, "url": s.url, "group_id": s.group_id,
                "content_type": s.content_type, "indexable": p.indexable, "first_seen_at": p.first_seen_at,
                "version_id": v.id, "version_no": v.version_no, "title": s.title, "description": s.description,
                "markdown": s.markdown, "metadata": s.metadata,
                "translations": [{"lang": t.lang.value, "url": t.url} for t in s.translations],
                "published_at": s.published_at, "source_updated_at": s.source_updated_at,
                "fetched_at": v.fetched_at, "fingerprint": v.fingerprint, "run_id": v.run_id,
                "documents": [{"media_id": d.media_id, "title": d.title, "url": d.public_url,
                               "filename": d.filename} for d in s.documents],
            }
        live_pages = self._live_versions()
        for d in sorted(self.docs.values(), key=lambda d: d.media_id):
            if d.removed_at is not None or not d.current or d.current.stored.extraction_status != "ok":
                continue
            st, ref = d.current.stored, d.current.stored.ref
            linked = sorted({v.snapshot.url for v in live_pages
                             if any(r.media_id == d.media_id for r in v.snapshot.documents)})
            yield {
                "row_kind": "document", "media_id": d.media_id, "version_id": d.current.id,
                "version_no": d.current.version_no, "asset_key": ref.asset_key, "title": ref.title,
                "lang": ref.lang.value if ref.lang else None, "filename": ref.filename, "mime_type": ref.mime_type,
                "size_bytes": st.size_bytes, "public_url": ref.public_url, "document_date": ref.document_date,
                "source_updated_at": ref.source_updated_at, "fetched_at": d.current.fetched_at,
                "extraction_status": st.extraction_status, "page_count": st.page_count, "markdown": st.markdown,
                "sha256": st.sha256, "first_seen_at": d.first_seen_at, "linked_from": linked or None,
            }

    # ------------------------------------------------------------ test inspection helpers
    def version_count(self, key: PageKey) -> int:
        return len(self.pages[key].versions) if key in self.pages else 0

    def is_removed(self, key: PageKey) -> bool:
        return self.pages[key].removed_at is not None

    def document_versions(self, media_id: str) -> list[StoredDocument]:
        return [v.stored for v in self.docs[media_id].versions] if media_id in self.docs else []

    def skip_reason(self, asset_key: str) -> str | None:
        skip = self.skips.get(asset_key)
        return skip.reason if skip else None
