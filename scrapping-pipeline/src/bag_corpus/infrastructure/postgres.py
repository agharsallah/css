"""Postgres adapter: the system of record (schema ``corpus``) and every repository port.

Writes are short transactions; a page's version, its document links and the move of its current pointer
commit together. The connection is autocommit outside those blocks, so a crash mid-run keeps everything
already saved and the next run carries on.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from importlib import resources

import psycopg
import structlog
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from bag_corpus.domain.chunking import Chunk
from bag_corpus.domain.model import (
    ChangeKind,
    DocumentRef,
    Language,
    PageKey,
    PageSnapshot,
    SourceKind,
    classify_change,
)
from bag_corpus.domain.ports import IndexItem, PendingDocument, SaveResult, StoredDocument

log = structlog.get_logger(__name__)


def connect(dsn: str) -> psycopg.Connection:
    return psycopg.connect(dsn, autocommit=True, row_factory=dict_row, application_name="bag-corpus")


def _jsonable(value):  # noqa: ANN001, ANN202
    return json.loads(json.dumps(value, default=str))


# ---------------------------------------------------------------- migrations
def migrate(conn: psycopg.Connection) -> list[str]:
    """Apply the packaged SQL migrations not applied yet, each in its own transaction. Returns their names."""
    applied: list[str] = []
    conn.execute("SELECT pg_advisory_lock(hashtext('bag_corpus:migrate'))")
    try:
        conn.execute("CREATE SCHEMA IF NOT EXISTS corpus")
        conn.execute("""CREATE TABLE IF NOT EXISTS corpus.schema_migration (
                          name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())""")
        done = {r["name"]: r["checksum"] for r in conn.execute("SELECT name, checksum FROM corpus.schema_migration")}
        files = sorted(p for p in resources.files("bag_corpus.infrastructure.migrations").iterdir()
                       if p.name.endswith(".sql"))
        for f in files:
            sql = f.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode()).hexdigest()
            if f.name in done:
                if done[f.name] != checksum:
                    log.warning("migrate.changed_after_apply", migration=f.name)
                continue
            with conn.transaction():
                conn.execute(sql)
                conn.execute("INSERT INTO corpus.schema_migration (name, checksum) VALUES (%s, %s)", (f.name, checksum))
            applied.append(f.name)
            log.info("migrate.applied", migration=f.name)
    finally:
        conn.execute("SELECT pg_advisory_unlock(hashtext('bag_corpus:migrate'))")
    return applied


INDEX_LANG_ORDER = ("de", "fr", "it", "en")   # German and French first: most readers, most questions
INDEX_KIND_ORDER = ("css_page", "page", "press_release", "document")    # the insurer's own pages first


class PostgresCorpus:
    """RunLog, FetchLog, PageRepository, DocumentRepository, IndexRepository and ExportRepository."""

    def __init__(self, conn: psycopg.Connection, *, code_revision: str = "", host: str = "") -> None:
        self.conn = conn
        self.code_revision = code_revision
        self.host = host
        self._fetch_buffer: list[dict] = []

    # ------------------------------------------------------------ runs, locks, audit
    def start_run(self, kind: str, *, trigger: str, params: dict, parent: int | None = None,
                  site_marker: str | None = None) -> int:
        row = self.conn.execute(
            """INSERT INTO corpus.crawl_run (kind, trigger, params, parent_run_id, site_marker, code_revision, host)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (kind, trigger, Jsonb(_jsonable(params)), parent, site_marker, self.code_revision, self.host),
        ).fetchone()
        return row["id"]

    def finish_run(self, run_id: int, *, status: str, stats: dict, error: str | None = None) -> None:
        self.flush()
        self.conn.execute(
            "UPDATE corpus.crawl_run SET status=%s, stats=%s, error=%s, finished_at=now() WHERE id=%s",
            (status, Jsonb(_jsonable(stats)), error, run_id),
        )

    def set_site_marker(self, run_id: int, marker: str | None) -> None:
        self.conn.execute("UPDATE corpus.crawl_run SET site_marker=%s WHERE id=%s", (marker, run_id))

    def last_run(self, kind: str, *, statuses: Sequence[str] = ("succeeded",)) -> dict | None:
        return self.conn.execute(
            """SELECT * FROM corpus.crawl_run WHERE kind=%s AND status = ANY(%s)
               ORDER BY started_at DESC LIMIT 1""", (kind, list(statuses))).fetchone()

    def try_lock(self, name: str) -> bool:
        return self.conn.execute("SELECT pg_try_advisory_lock(hashtext(%s)) AS ok", (f"bag_corpus:{name}",)).fetchone()["ok"]

    def unlock(self, name: str) -> None:
        self.conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (f"bag_corpus:{name}",))

    def set_progress(self, run_id: int, data: dict) -> None:
        """A running step's live counters (replaced by its final stats when it finishes)."""
        self.flush()                     # the request counts on the dashboard follow too
        self.conn.execute("UPDATE corpus.crawl_run SET stats=%s WHERE id=%s AND status='running'",
                          (Jsonb(_jsonable(data)), run_id))

    def close_interrupted(self, kind: str) -> int:
        """Called while holding the step's lock: a run of this kind still marked running belongs to a process
        that died (reboot, OOM, kill). It and its parent pipeline run (same process) are closed as aborted."""
        rows = self.conn.execute(
            """UPDATE corpus.crawl_run SET status='aborted', finished_at=now(),
                      error='interrupted: the process ended without closing this run'
               WHERE kind=%s AND status='running' RETURNING parent_run_id""", (kind,)).fetchall()
        parents = [r["parent_run_id"] for r in rows if r["parent_run_id"]]
        if parents:
            self.conn.execute(
                """UPDATE corpus.crawl_run SET status='aborted', finished_at=now(),
                          error='interrupted: the process ended without closing this run'
                   WHERE id = ANY(%s) AND status='running'""", (parents,))
        return len(rows)

    def log_fetch(self, record: dict) -> None:
        self._fetch_buffer.append(record)
        if len(self._fetch_buffer) >= 200:
            self.flush()

    def flush(self) -> None:
        if not self._fetch_buffer:
            return
        rows, self._fetch_buffer = self._fetch_buffer, []
        with self.conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO corpus.fetch_log (run_id, at, url, purpose, status, outcome, bytes, elapsed_ms, attempt, error)
                   VALUES (%(run_id)s, coalesce(%(at)s, now()), %(url)s, %(purpose)s, %(status)s, %(outcome)s, %(bytes)s,
                           %(elapsed_ms)s, %(attempt)s, %(error)s)""", [{"at": None, **r} for r in rows])

    # ------------------------------------------------------------ pages
    def save_snapshot(self, snapshot: PageSnapshot, *, run_id: int,
                      store_raw: Callable[[], tuple[str, str]] | None = None) -> SaveResult:
        """Record that the page was seen; add a version when its fingerprint changed. ``store_raw`` writes the
        raw payload and is called only for a new version (unchanged pages add nothing to the raw layer)."""
        fingerprint = snapshot.fingerprint()
        indexable = "noindex" not in (snapshot.metadata.get("robots") or "").lower()
        key = snapshot.key
        with self.conn.transaction():
            row = self.conn.execute(
                """SELECT p.id, p.current_version_id, v.fingerprint, v.version_no
                   FROM corpus.page p LEFT JOIN corpus.page_version v ON v.id = p.current_version_id
                   WHERE p.source=%s AND p.external_id=%s FOR UPDATE OF p""",
                (key.source.value, key.external_id)).fetchone()
            if row is None:
                page_id = self.conn.execute(
                    """INSERT INTO corpus.page (source, external_id, lang, slug, url, group_id, content_type,
                                                indexable, first_seen_run, last_seen_run)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                    (key.source.value, key.external_id, snapshot.lang.value, snapshot.slug, snapshot.url,
                     snapshot.group_id, snapshot.content_type, indexable, run_id, run_id)).fetchone()["id"]
                previous, version_no = None, 0
            else:
                page_id, previous, version_no = row["id"], row["fingerprint"], row["version_no"] or 0
                self.conn.execute(
                    """UPDATE corpus.page SET lang=%s, slug=%s, url=%s, group_id=%s, content_type=%s, indexable=%s,
                              last_seen_at=now(), last_seen_run=%s, missing_runs=0, removed_at=NULL
                       WHERE id=%s""",
                    (snapshot.lang.value, snapshot.slug, snapshot.url, snapshot.group_id, snapshot.content_type,
                     indexable, run_id, page_id))
            change = classify_change(previous, fingerprint)
            if change is ChangeKind.UNCHANGED:
                return SaveResult(change, page_id, row["current_version_id"], version_no)
            version_no += 1
            raw_path, raw_sha256 = store_raw() if store_raw else (None, None)
            version_id = self.conn.execute(
                """INSERT INTO corpus.page_version (page_id, version_no, change, fingerprint, lang, url, title,
                         description, markdown, metadata, translations, published_at, source_updated_at, run_id,
                         raw_sha256, raw_path, raw_format)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (page_id, version_no, change.value, fingerprint, snapshot.lang.value, snapshot.url, snapshot.title,
                 snapshot.description, snapshot.markdown, Jsonb(_jsonable(snapshot.metadata)),
                 Jsonb([{"lang": t.lang.value, "url": t.url} for t in snapshot.translations]),
                 snapshot.published_at, snapshot.source_updated_at, run_id, raw_sha256, raw_path,
                 snapshot.raw_format)).fetchone()["id"]
            if snapshot.documents:
                with self.conn.cursor() as cur:
                    cur.executemany(
                        """INSERT INTO corpus.page_document (page_version_id, position, media_id, asset_key, title,
                                 description, filename, mime_type, size_bytes, lang, public_url, download_url,
                                 source_updated_at, document_date)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                        [(version_id, i, d.media_id, d.asset_key, d.title, d.description, d.filename, d.mime_type,
                          d.size_bytes, d.lang.value if d.lang else None, d.public_url, d.download_url,
                          d.source_updated_at, d.document_date) for i, d in enumerate(snapshot.documents)])
            self.conn.execute("UPDATE corpus.page SET current_version_id=%s WHERE id=%s", (version_id, page_id))
        return SaveResult(change, page_id, version_id, version_no)

    def touch(self, key: PageKey, *, run_id: int) -> None:
        self.conn.execute(
            """UPDATE corpus.page SET last_seen_at=now(), last_seen_run=%s, missing_runs=0, removed_at=NULL
               WHERE source=%s AND external_id=%s""", (run_id, key.source.value, key.external_id))

    def current_source_updated_at(self, key: PageKey) -> datetime | None:
        row = self.conn.execute(
            """SELECT v.source_updated_at FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id
               WHERE p.source=%s AND p.external_id=%s""", (key.source.value, key.external_id)).fetchone()
        return row["source_updated_at"] if row else None

    def mark_missing(self, source: SourceKind, *, run_id: int, langs: Sequence[Language], threshold: int) -> list[PageKey]:
        lang_values = [x.value for x in langs]
        with self.conn.transaction():
            self.conn.execute(
                """UPDATE corpus.page SET missing_runs = missing_runs + 1
                   WHERE source=%s AND lang = ANY(%s) AND removed_at IS NULL AND last_seen_run IS DISTINCT FROM %s""",
                (source.value, lang_values, run_id))
            rows = self.conn.execute(
                """UPDATE corpus.page SET removed_at = now()
                   WHERE source=%s AND lang = ANY(%s) AND removed_at IS NULL AND missing_runs >= %s
                   RETURNING external_id""", (source.value, lang_values, threshold)).fetchall()
        return [PageKey(source, r["external_id"]) for r in rows]

    # ------------------------------------------------------------ documents
    def pending_documents(self, *, mime_types: set[str], limit: int | None = None) -> list[PendingDocument]:
        rows = self.conn.execute(
            """SELECT DISTINCT ON (pd.asset_key) pd.*, cur.sha256 AS previous_sha256
               FROM corpus.current_page cp
               JOIN corpus.page_document pd ON pd.page_version_id = cp.version_id
               LEFT JOIN corpus.document d ON d.media_id = pd.media_id
               LEFT JOIN corpus.document_version cur ON cur.id = d.current_version_id
               WHERE NOT EXISTS (SELECT 1 FROM corpus.document_asset a WHERE a.asset_key = pd.asset_key)
                 AND NOT EXISTS (SELECT 1 FROM corpus.document_skip s WHERE s.asset_key = pd.asset_key
                                 AND (s.reason <> 'error' OR s.attempts >= 3
                                      OR s.last_attempt_at > now() - interval '20 hours'))
               ORDER BY pd.asset_key, cp.fetched_at DESC
               LIMIT %s""", (limit,)).fetchall()
        out = []
        for r in rows:
            ref = DocumentRef(
                media_id=r["media_id"], asset_key=r["asset_key"], download_url=r["download_url"],
                public_url=r["public_url"], filename=r["filename"], mime_type=r["mime_type"],
                size_bytes=r["size_bytes"], title=r["title"], description=r["description"],
                lang=Language(r["lang"]) if r["lang"] else None, source_updated_at=r["source_updated_at"],
                document_date=r["document_date"])
            out.append(PendingDocument(ref, r["previous_sha256"]))
        return out

    def save_document(self, stored: StoredDocument, *, run_id: int) -> int:
        ref = stored.ref
        with self.conn.transaction():
            doc = self.conn.execute(
                """INSERT INTO corpus.document (media_id, lang) VALUES (%s, %s)
                   ON CONFLICT (media_id) DO UPDATE SET last_seen_at=now(), removed_at=NULL,
                          lang=coalesce(EXCLUDED.lang, corpus.document.lang)
                   RETURNING id, current_version_id""",
                (ref.media_id, ref.lang.value if ref.lang else None)).fetchone()
            if doc["current_version_id"]:
                cur = self.conn.execute("SELECT id, sha256, version_no FROM corpus.document_version WHERE id=%s",
                                        (doc["current_version_id"],)).fetchone()
                if cur["sha256"] == stored.sha256:      # same bytes under a new asset key
                    self.conn.execute(
                        "INSERT INTO corpus.document_asset (asset_key, media_id, document_version_id) VALUES (%s, %s, %s)"
                        " ON CONFLICT DO NOTHING", (ref.asset_key, ref.media_id, cur["id"]))
                    return cur["id"]
                version_no = cur["version_no"] + 1
            else:
                version_no = 1
            version_id = self.conn.execute(
                """INSERT INTO corpus.document_version (document_id, version_no, asset_key, sha256, size_bytes,
                         mime_type, filename, title, lang, public_url, download_url, etag, last_modified,
                         source_updated_at, document_date, run_id, blob_path, extraction_status, extractor,
                         page_count, markdown)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id""",
                (doc["id"], version_no, ref.asset_key, stored.sha256, stored.size_bytes, ref.mime_type, ref.filename,
                 ref.title, ref.lang.value if ref.lang else None, ref.public_url, ref.download_url, stored.etag,
                 stored.last_modified, ref.source_updated_at, ref.document_date, run_id, stored.blob_path,
                 stored.extraction_status, stored.extractor, stored.page_count, stored.markdown)).fetchone()["id"]
            self.conn.execute(
                "INSERT INTO corpus.document_asset (asset_key, media_id, document_version_id) VALUES (%s, %s, %s)",
                (ref.asset_key, ref.media_id, version_id))
            self.conn.execute("UPDATE corpus.document SET current_version_id=%s WHERE id=%s", (version_id, doc["id"]))
            self.conn.execute("DELETE FROM corpus.document_skip WHERE asset_key=%s", (ref.asset_key,))
        return version_id

    def record_skip(self, ref: DocumentRef, *, reason: str, detail: str) -> None:
        self.conn.execute(
            """INSERT INTO corpus.document_skip (asset_key, media_id, reason, detail) VALUES (%s, %s, %s, %s)
               ON CONFLICT (asset_key) DO UPDATE SET reason=EXCLUDED.reason, detail=EXCLUDED.detail,
                      attempts=corpus.document_skip.attempts + 1, last_attempt_at=now()""",
            (ref.asset_key, ref.media_id, reason, detail[:2000]))

    def refresh_document_liveness(self) -> int:
        live = """EXISTS (SELECT 1 FROM corpus.current_page cp JOIN corpus.page_document pd
                          ON pd.page_version_id = cp.version_id WHERE pd.media_id = d.media_id)"""
        with self.conn.transaction():
            gone = self.conn.execute(
                f"UPDATE corpus.document d SET removed_at=now() WHERE removed_at IS NULL AND NOT {live}").rowcount
            self.conn.execute(
                f"UPDATE corpus.document d SET removed_at=NULL, last_seen_at=now() WHERE removed_at IS NOT NULL AND {live}")
        return gone

    # ------------------------------------------------------------ retrieval layer
    def items_to_index(self, *, model: str, limit: int | None = None) -> list[IndexItem]:
        rows = self.conn.execute(
            """WITH candidates AS (
                 SELECT cp.source || ':' || cp.external_id AS owner_key, cp.source AS owner_kind, cp.version_id,
                        cp.lang, cp.title, cp.url, cp.markdown,
                        jsonb_build_object('source', cp.source, 'content_type', cp.content_type,
                            'group_id', cp.group_id, 'published_at', cp.published_at,
                            'source_updated_at', cp.source_updated_at, 'version_no', cp.version_no,
                            'description', cp.description) AS payload
                 FROM corpus.current_page cp WHERE cp.indexable AND length(cp.markdown) > 0
                 UNION ALL
                 SELECT 'document:' || cd.media_id, 'document', cd.version_id, coalesce(cd.lang, 'und'),
                        coalesce(nullif(cd.title, ''), cd.filename), cd.public_url, cd.markdown,
                        jsonb_build_object('source', 'document', 'content_type', cd.mime_type, 'media_id', cd.media_id,
                            'filename', cd.filename, 'published_at', cd.document_date, 'version_no', cd.version_no,
                            'linked_from', (SELECT jsonb_agg(DISTINCT cp.url) FROM corpus.current_page cp
                                            JOIN corpus.page_document pd ON pd.page_version_id = cp.version_id
                                            WHERE pd.media_id = cd.media_id))
                 FROM corpus.current_document cd WHERE cd.extraction_status = 'ok' AND length(cd.markdown) > 0
               )
               SELECT c.* FROM candidates c LEFT JOIN corpus.index_state s ON s.owner_key = c.owner_key
               WHERE s.owner_key IS NULL OR s.version_id <> c.version_id OR s.model <> %s
               ORDER BY array_position(%s::text[], c.lang) NULLS LAST, array_position(%s::text[], c.owner_kind),
                        c.owner_key
               LIMIT %s""", (model, list(INDEX_LANG_ORDER), list(INDEX_KIND_ORDER), limit)).fetchall()
        return [IndexItem(owner_key=r["owner_key"], owner_kind=r["owner_kind"], version_id=r["version_id"],
                          lang=r["lang"], title=r["title"], url=r["url"], markdown=r["markdown"],
                          payload=r["payload"]) for r in rows]

    def replace_chunks(self, item: IndexItem, chunks: Sequence[Chunk], ids: Sequence[str]) -> None:
        with self.conn.transaction():
            self.conn.execute("DELETE FROM corpus.chunk WHERE owner_key=%s", (item.owner_key,))
            with self.conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO corpus.chunk (id, owner_key, owner_kind, version_id, ordinal, lang, title, url,
                                                heading_path, text, sha256)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    [(cid, item.owner_key, item.owner_kind, item.version_id, c.ordinal, item.lang, item.title,
                      item.url, list(c.heading_path), c.text, c.sha256) for cid, c in zip(ids, chunks, strict=True)])

    def mark_indexed(self, item: IndexItem, *, model: str, chunk_count: int) -> None:
        self.conn.execute(
            """INSERT INTO corpus.index_state (owner_key, version_id, model, chunk_count) VALUES (%s, %s, %s, %s)
               ON CONFLICT (owner_key) DO UPDATE SET version_id=EXCLUDED.version_id, model=EXCLUDED.model,
                      chunk_count=EXCLUDED.chunk_count, indexed_at=now()""",
            (item.owner_key, item.version_id, model, chunk_count))

    def owners_to_unindex(self) -> list[str]:
        rows = self.conn.execute(
            """SELECT s.owner_key FROM corpus.index_state s
               WHERE NOT EXISTS (SELECT 1 FROM corpus.current_page cp
                                 WHERE cp.indexable AND cp.source || ':' || cp.external_id = s.owner_key)
                 AND NOT EXISTS (SELECT 1 FROM corpus.current_document cd
                                 WHERE 'document:' || cd.media_id = s.owner_key AND cd.extraction_status = 'ok')""").fetchall()
        return [r["owner_key"] for r in rows]

    def forget_owner(self, owner_key: str) -> None:
        with self.conn.transaction():
            self.conn.execute("DELETE FROM corpus.chunk WHERE owner_key=%s", (owner_key,))
            self.conn.execute("DELETE FROM corpus.index_state WHERE owner_key=%s", (owner_key,))

    def reset_index_state(self) -> None:
        with self.conn.transaction():
            self.conn.execute("DELETE FROM corpus.chunk")
            self.conn.execute("DELETE FROM corpus.index_state")

    # ------------------------------------------------------------ export
    def export_rows(self) -> Iterable[dict]:
        # server-side cursors need a transaction (the connection is autocommit)
        with self.conn.transaction(), self.conn.cursor(name="export_pages", row_factory=dict_row) as cur:
            cur.itersize = 200
            cur.execute(
                """SELECT 'page' AS row_kind, cp.*, pv.run_id, pv.raw_sha256,
                          (SELECT coalesce(jsonb_agg(jsonb_build_object('media_id', pd.media_id, 'title', pd.title,
                                   'url', pd.public_url, 'filename', pd.filename) ORDER BY pd.position), '[]')
                           FROM corpus.page_document pd WHERE pd.page_version_id = cp.version_id) AS documents
                   FROM corpus.current_page cp JOIN corpus.page_version pv ON pv.id = cp.version_id
                   ORDER BY cp.lang, cp.source, cp.slug""")
            yield from cur
        with self.conn.transaction(), self.conn.cursor(name="export_documents", row_factory=dict_row) as cur:
            cur.itersize = 100
            cur.execute(
                """SELECT 'document' AS row_kind, cd.*, d.first_seen_at,
                          (SELECT jsonb_agg(DISTINCT cp.url) FROM corpus.current_page cp
                           JOIN corpus.page_document pd ON pd.page_version_id = cp.version_id
                           WHERE pd.media_id = cd.media_id) AS linked_from
                   FROM corpus.current_document cd JOIN corpus.document d ON d.id = cd.document_id
                   WHERE cd.extraction_status = 'ok'
                   ORDER BY cd.media_id""")
            yield from cur
