"""Read model for the dashboard and the status file: SQL that answers "what do we hold, how fresh, how polite"."""

from __future__ import annotations

import psycopg


def _all(conn: psycopg.Connection, sql: str, params: tuple = ()) -> list[dict]:
    return conn.execute(sql, params).fetchall()


def _one(conn: psycopg.Connection, sql: str, params: tuple = ()) -> dict:
    return conn.execute(sql, params).fetchone() or {}


def totals(conn: psycopg.Connection) -> dict:
    return _one(conn, """
        SELECT (SELECT count(*) FROM corpus.page WHERE removed_at IS NULL AND source = 'page') AS pages,
               (SELECT count(*) FROM corpus.page WHERE removed_at IS NULL AND source = 'press_release') AS press_releases,
               (SELECT count(*) FROM corpus.page WHERE removed_at IS NOT NULL) AS removed,
               (SELECT count(*) FROM corpus.page_version) AS page_versions,
               (SELECT count(*) FROM corpus.document WHERE removed_at IS NULL) AS documents,
               (SELECT count(*) FROM corpus.document_version) AS document_versions,
               (SELECT coalesce(sum(size_bytes), 0) FROM corpus.document_version) AS document_bytes,
               (SELECT count(*) FROM corpus.document_skip) AS documents_skipped,
               (SELECT count(*) FROM corpus.chunk) AS chunks,
               (SELECT count(*) FROM corpus.index_state) AS indexed_owners,
               (SELECT count(DISTINCT group_id) FROM corpus.page WHERE removed_at IS NULL) AS translation_groups""")


def by_language(conn: psycopg.Connection) -> list[dict]:
    return _all(conn, """
        SELECT p.lang,
               count(*) FILTER (WHERE p.source = 'page') AS pages,
               count(*) FILTER (WHERE p.source = 'press_release') AS press_releases,
               max(v.fetched_at) AS last_change,
               count(*) FILTER (WHERE v.version_no > 1) AS with_history
        FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id
        WHERE p.removed_at IS NULL GROUP BY p.lang ORDER BY p.lang""")


def recent_runs(conn: psycopg.Connection, limit: int = 30) -> list[dict]:
    return _all(conn, """
        SELECT r.id, r.kind, r.trigger, r.status, r.started_at, r.finished_at, r.parent_run_id, r.stats, r.error,
               extract(epoch FROM coalesce(r.finished_at, now()) - r.started_at)::int AS seconds,
               (SELECT count(*) FROM corpus.fetch_log f WHERE f.run_id = r.id) AS requests
        FROM corpus.crawl_run r ORDER BY r.started_at DESC LIMIT %s""", (limit,))


def last_runs_by_kind(conn: psycopg.Connection) -> list[dict]:
    return _all(conn, """
        SELECT DISTINCT ON (kind) kind, id, status, trigger, started_at, finished_at, stats
        FROM corpus.crawl_run ORDER BY kind, started_at DESC""")


def run_frequency(conn: psycopg.Connection, days: int = 14) -> list[dict]:
    """Per day: runs, requests, bytes and average request spacing (politeness check)."""
    return _all(conn, """
        SELECT date_trunc('day', at)::date AS day, count(*) AS requests, count(DISTINCT run_id) AS runs,
               coalesce(sum(bytes), 0) AS bytes,
               count(*) FILTER (WHERE outcome IN ('error', 'retry')) AS errors,
               round(avg(elapsed_ms))::int AS avg_ms
        FROM corpus.fetch_log WHERE at > now() - make_interval(days => %s)
        GROUP BY 1 ORDER BY 1 DESC""", (days,))


def request_rate(conn: psycopg.Connection, run_id: int) -> dict:
    return _one(conn, """
        SELECT count(*) AS requests,
               round((count(*) / greatest(extract(epoch FROM max(at) - min(at)), 1))::numeric, 2) AS per_second,
               count(*) FILTER (WHERE outcome IN ('error', 'retry')) AS errors,
               coalesce(sum(bytes), 0) AS bytes
        FROM corpus.fetch_log WHERE run_id = %s""", (run_id,))


def recent_changes(conn: psycopg.Connection, limit: int = 40, kind: str | None = None) -> list[dict]:
    return _all(conn, """
        SELECT v.id AS version_id, v.version_no, v.change, v.fetched_at, v.title, v.lang, v.url, p.source,
               p.id AS page_id, p.external_id
        FROM corpus.page_version v JOIN corpus.page p ON p.id = v.page_id
        WHERE (%s::text IS NULL OR v.change = %s)
        ORDER BY v.fetched_at DESC, v.id DESC LIMIT %s""", (kind, kind, limit))


def recent_documents(conn: psycopg.Connection, limit: int = 20) -> list[dict]:
    return _all(conn, """
        SELECT v.id, v.version_no, v.title, v.filename, v.lang, v.size_bytes, v.page_count, v.extraction_status,
               v.fetched_at, v.public_url, d.media_id
        FROM corpus.document_version v JOIN corpus.document d ON d.id = v.document_id
        ORDER BY v.fetched_at DESC LIMIT %s""", (limit,))


def extraction_summary(conn: psycopg.Connection) -> list[dict]:
    return _all(conn, """
        SELECT extraction_status AS status, count(*) AS n FROM corpus.current_document GROUP BY 1 ORDER BY 2 DESC""")


def skip_summary(conn: psycopg.Connection) -> list[dict]:
    return _all(conn, "SELECT reason, count(*) AS n FROM corpus.document_skip GROUP BY 1 ORDER BY 2 DESC")


def recent_errors(conn: psycopg.Connection, limit: int = 30) -> list[dict]:
    return _all(conn, """
        SELECT at, run_id, url, purpose, status, outcome, error FROM corpus.fetch_log
        WHERE outcome IN ('error', 'retry') ORDER BY at DESC LIMIT %s""", (limit,))


def page_history(conn: psycopg.Connection, page_id: int) -> tuple[dict, list[dict]]:
    page = _one(conn, "SELECT * FROM corpus.page WHERE id = %s", (page_id,))
    versions = _all(conn, """
        SELECT id, version_no, change, fetched_at, title, fingerprint, source_updated_at, run_id, markdown
        FROM corpus.page_version WHERE page_id = %s ORDER BY version_no DESC""", (page_id,))
    return page, versions


def search(conn: psycopg.Connection, q: str, *, lang: str | None, exact: bool, limit: int = 25) -> list[dict]:
    """Exact: case-insensitive substring over chunks (trigram index). Otherwise: ranked full-text search in
    each chunk's own language."""
    if exact:
        return _all(conn, """
            SELECT c.owner_key, c.title, c.url, c.lang, c.heading_path, c.text, 1.0 AS rank
            FROM corpus.chunk c WHERE c.text ILIKE '%%' || %s || '%%' ESCAPE '\\' AND (%s::text IS NULL OR c.lang = %s)
            LIMIT %s""", (_like_literal(q), lang, lang, limit))
    return _all(conn, """
        SELECT c.owner_key, c.title, c.url, c.lang, c.heading_path,
               ts_headline(corpus.ts_config(c.lang), c.text, websearch_to_tsquery(corpus.ts_config(c.lang), %s),
                           'StartSel=«, StopSel=», MaxFragments=2, MaxWords=30, MinWords=10') AS text,
               ts_rank_cd(c.search, websearch_to_tsquery(corpus.ts_config(c.lang), %s)) AS rank
        FROM corpus.chunk c
        WHERE c.search @@ websearch_to_tsquery(corpus.ts_config(c.lang), %s) AND (%s::text IS NULL OR c.lang = %s)
        ORDER BY rank DESC LIMIT %s""", (q, q, q, lang, lang, limit))


def _like_literal(q: str) -> str:
    """The user's text as a LIKE pattern that matches itself: % and _ are not wildcards."""
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
