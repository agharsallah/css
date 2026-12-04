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
               (SELECT count(*) FROM corpus.page WHERE removed_at IS NULL AND source = 'css_page') AS css_pages,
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
               count(*) FILTER (WHERE p.source = 'css_page') AS css_pages,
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


# Current versions not chunked yet (crawled since the last "chunk & embed"): searched whole, so nothing
# downloaded is unsearchable. One row per owner, the same shape as a chunk.
_UNCHUNKED = """
    SELECT p.source || ':' || p.external_id AS owner_key, p.source AS owner_kind, v.title, v.url, v.lang,
           v.markdown AS text, v.search
    FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id
    LEFT JOIN corpus.index_state s ON s.owner_key = p.source || ':' || p.external_id AND s.version_id = v.id
    WHERE p.removed_at IS NULL AND s.owner_key IS NULL
    UNION ALL
    SELECT 'document:' || d.media_id, 'document', coalesce(nullif(v.title, ''), v.filename), v.public_url, v.lang,
           v.markdown, v.search
    FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id
    LEFT JOIN corpus.index_state s ON s.owner_key = 'document:' || d.media_id AND s.version_id = v.id
    WHERE d.removed_at IS NULL AND s.owner_key IS NULL AND v.markdown <> ''
"""


def site_sql(kind_col: str, key_col: str) -> str:
    """The site of a row, in SQL (keep in step with ``domain.model.site_of``)."""
    return (f"(CASE WHEN {kind_col} = 'css_page' OR {key_col} LIKE 'document:css!_%%' ESCAPE '!' "
            "THEN 'css.ch' ELSE 'bag.admin.ch' END)")


def search(conn: psycopg.Connection, q: str, *, lang: str | None, exact: bool, limit: int = 25,
           kind: str | None = None, site: str | None = None) -> list[dict]:
    """Exact: case-insensitive substring. Otherwise: ranked full-text search in each text's own language
    (stemming per language; websearch syntax: "a phrase", -word, or). Searches the chunks, plus the current
    versions not chunked yet (``whole: true``), so a page is findable as soon as it is downloaded. The text is the
    highlighted passage (full-text) or the chunk (exact)."""
    hits = search_hits(conn, q, lang=lang, kind=kind, site=site, exact=exact, limit=limit)
    texts = passages(conn, q, hits, exact=exact)
    return [{**h, "text": texts.get(h["id"], "")} for h in hits]


def search_hits(conn: psycopg.Connection, q: str, *, lang: str | None, exact: bool, limit: int | None = None,
                kind: str | None = None, site: str | None = None) -> list[dict]:
    """Every match, best first, without its text (``passages`` loads that for the rows shown): a common word
    matches thousands of passages, and a page not chunked yet carries its whole text."""
    filters = ("(%s::text IS NULL OR c.lang = %s) AND (%s::text IS NULL OR c.owner_kind = %s) "
               f"AND (%s::text IS NULL OR {site_sql('c.owner_kind', 'c.owner_key')} = %s)")
    fparams = (lang, lang, kind, kind, site, site)
    cols = "c.owner_key, c.owner_kind, c.title, c.url, c.lang"
    cap = " LIMIT %s" if limit else ""
    lparams = (limit,) if limit else ()
    if exact:
        pattern = _like_literal(q)
        return _all(conn, f"""
            SELECT * FROM (
                SELECT c.id::text AS id, {cols}, c.heading_path, 1.0 AS rank, false AS whole, c.ordinal
                FROM corpus.chunk c WHERE c.text ILIKE '%%' || %s || '%%' ESCAPE '\\' AND {filters}
                UNION ALL
                SELECT 'whole:' || c.owner_key, {cols}, '{{}}'::text[], 0.5, true, 0
                FROM ({_UNCHUNKED}) c WHERE c.text ILIKE '%%' || %s || '%%' ESCAPE '\\' AND {filters}) h
            ORDER BY rank DESC, lang, title, ordinal{cap}""", (pattern, *fparams, pattern, *fparams, *lparams))
    return _all(conn, f"""
        WITH query AS (SELECT %s::text AS q)
        SELECT * FROM (
            SELECT c.id::text AS id, {cols}, c.heading_path,
                   ts_rank_cd(c.search, websearch_to_tsquery(corpus.ts_config(c.lang), (SELECT q FROM query))) AS rank,
                   false AS whole
            FROM corpus.chunk c
            WHERE c.search @@ websearch_to_tsquery(corpus.ts_config(c.lang), (SELECT q FROM query)) AND {filters}
            UNION ALL
            SELECT 'whole:' || c.owner_key, {cols}, '{{}}'::text[],
                   ts_rank_cd(c.search, websearch_to_tsquery(corpus.ts_config(c.lang), (SELECT q FROM query)))
                     / 4,                                             -- a whole page vs a passage: damped
                   true
            FROM ({_UNCHUNKED}) c
            WHERE c.search @@ websearch_to_tsquery(corpus.ts_config(c.lang), (SELECT q FROM query)) AND {filters}) h
        ORDER BY rank DESC, id{cap}""", (q, *fparams, *fparams, *lparams))


def passages(conn: psycopg.Connection, q: str, hits: list[dict], *, exact: bool, full: bool = False) -> dict[str, str]:
    """The text to show for each hit, by hit id. A chunk: its full-text highlight (``«…»`` around the matches), or
    the whole chunk when ``exact`` or ``full``. A page not chunked yet: an excerpt around the match."""
    out: dict[str, str] = {}
    chunk_ids = [h["id"] for h in hits if not h.get("whole")]
    owners = [h["owner_key"] for h in hits if h.get("whole")]
    headline = ("ts_headline(corpus.ts_config(c.lang), c.text, websearch_to_tsquery(corpus.ts_config(c.lang), %s), "
                "'StartSel=«, StopSel=», MaxFragments=2, MaxWords=30, MinWords=10')")
    if chunk_ids:
        plain = exact or full
        rows = _all(conn, f"SELECT c.id::text AS id, {'c.text' if plain else headline} AS text FROM corpus.chunk c "
                          "WHERE c.id = ANY(%s::uuid[])", ((chunk_ids,) if plain else (q, chunk_ids)))
        out.update({r["id"]: r["text"] for r in rows})
    if owners:
        excerpt = ("substr(c.text, greatest(1, strpos(lower(c.text), lower(%s)) - 150), 450)" if exact
                   else headline)
        rows = _all(conn, f"""
            SELECT 'whole:' || c.owner_key AS id, {excerpt} AS text FROM (
                SELECT p.source || ':' || p.external_id AS owner_key, v.lang, v.markdown AS text
                FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id
                WHERE p.source || ':' || p.external_id = ANY(%s)
                UNION ALL
                SELECT 'document:' || d.media_id, v.lang, v.markdown
                FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id
                WHERE 'document:' || d.media_id = ANY(%s)) c""", (q, owners, owners))
        out.update({r["id"]: r["text"] for r in rows})
    return out


def _like_literal(q: str) -> str:
    """The user's text as a LIKE pattern that matches itself: % and _ are not wildcards."""
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------------------------------------------------------------- overview statistics

def coverage(conn: psycopg.Connection) -> list[dict]:
    """Per site and language: what is live, what is chunked, what is embedded (index_state). Subtotal rows per
    site (``g_lang`` = 1) and for both sites (``g_site`` = 1)."""
    return _all(conn, """
        WITH owners AS (
            SELECT CASE WHEN p.source = 'css_page' THEN 'css.ch' ELSE 'bag.admin.ch' END AS site,
                   p.lang, p.source AS kind, p.source || ':' || p.external_id AS owner_key
            FROM corpus.page p WHERE p.removed_at IS NULL AND p.current_version_id IS NOT NULL
            UNION ALL
            SELECT CASE WHEN d.media_id LIKE 'css!_%%' ESCAPE '!' THEN 'css.ch' ELSE 'bag.admin.ch' END,
                   coalesce(v.lang, '—'), 'document', 'document:' || d.media_id
            FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id
            WHERE d.removed_at IS NULL)
        SELECT o.site, o.lang, GROUPING(o.site) AS g_site, GROUPING(o.lang) AS g_lang,
               count(*) FILTER (WHERE o.kind IN ('page', 'css_page')) AS pages,
               count(*) FILTER (WHERE o.kind = 'press_release') AS press_releases,
               count(*) FILTER (WHERE o.kind = 'document') AS documents,
               count(s.owner_key) AS indexed,
               count(*) AS owners,
               coalesce(sum(s.chunk_count), 0)::bigint AS chunks,
               count(*) FILTER (WHERE s.owner_key IS NOT NULL AND s.model NOT LIKE 'chunks-only%%') AS embedded
        FROM owners o LEFT JOIN corpus.index_state s ON s.owner_key = o.owner_key
        GROUP BY GROUPING SETS ((o.site, o.lang), (o.site), ())
        ORDER BY GROUPING(o.site), o.site, GROUPING(o.lang), o.lang""")


def activity(conn: psycopg.Connection, days: int = 30) -> list[dict]:
    """Per day: page/press-release versions (new, changed), documents stored, requests made."""
    return _all(conn, """
        WITH d AS (SELECT generate_series(current_date - (%s - 1), current_date, '1 day')::date AS day)
        SELECT d.day,
               (SELECT count(*) FROM corpus.page_version v WHERE v.fetched_at::date = d.day AND v.change = 'new') AS new,
               (SELECT count(*) FROM corpus.page_version v WHERE v.fetched_at::date = d.day AND v.change = 'changed') AS changed,
               (SELECT count(*) FROM corpus.document_version v WHERE v.fetched_at::date = d.day) AS documents,
               (SELECT count(*) FROM corpus.page p WHERE p.removed_at::date = d.day) AS removed,
               (SELECT count(*) FROM corpus.fetch_log f WHERE f.at >= d.day AND f.at < d.day + 1) AS requests
        FROM d ORDER BY d.day""", (days,))


def content_types(conn: psycopg.Connection) -> list[dict]:
    return _all(conn, """
        SELECT coalesce(content_type, '—') AS content_type, source, count(*) AS n
        FROM corpus.page WHERE removed_at IS NULL GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 15""")


# ---------------------------------------------------------------- filtered lists (browse, runs, documents)

def _page(limit: int, offset: int) -> str:
    return f" LIMIT {int(limit)} OFFSET {int(offset)}"


def browse(conn: psycopg.Connection, *, kind: str, lang: str | None, q: str | None, state: str,
           since_days: int | None, sort: str, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    """Pages, press releases or documents with their history and index state, filtered and paged."""
    where, params = [], []
    if kind == "document":
        base = """
            SELECT d.id, d.media_id AS external_id, v.lang, v.title, v.filename AS slug, v.public_url AS url,
                   d.first_seen_at, d.last_seen_at, d.removed_at, v.fetched_at AS last_changed,
                   v.version_no AS versions, v.extraction_status AS detail, v.size_bytes, v.page_count,
                   'document:' || d.media_id AS owner_key, NULL::text AS content_type
            FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id"""
    else:
        base = """
            SELECT p.id, p.external_id, p.lang, v.title, p.slug, p.url, p.first_seen_at, p.last_seen_at, p.removed_at,
                   v.fetched_at AS last_changed, v.version_no AS versions, NULL::text AS detail,
                   NULL::bigint AS size_bytes, NULL::int AS page_count,
                   p.source || ':' || p.external_id AS owner_key, p.content_type
            FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id"""
        where.append("p.source = %s")
        params.append(kind)
    if lang:
        where.append("v.lang = %s")
        params.append(lang)
    if q:
        where.append("(v.title ILIKE %s OR " + ("v.filename" if kind == "document" else "p.url") + " ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    alias = "d" if kind == "document" else "p"
    if state == "live":
        where.append(f"{alias}.removed_at IS NULL")
    elif state == "removed":
        where.append(f"{alias}.removed_at IS NOT NULL")
    if since_days:
        where.append("v.fetched_at >= now() - make_interval(days => %s)")
        params.append(since_days)
    sql = base + (" WHERE " + " AND ".join(where) if where else "")
    order = {"changed": "last_changed DESC", "title": "title", "versions": "versions DESC, last_changed DESC",
             "first_seen": "first_seen_at DESC"}.get(sort, "last_changed DESC")
    total = _one(conn, f"SELECT count(*) AS n FROM ({sql}) x", tuple(params))["n"]
    rows = _all(conn, f"""
        SELECT x.*, s.chunk_count, s.model, s.indexed_at FROM ({sql}) x
        LEFT JOIN corpus.index_state s ON s.owner_key = x.owner_key
        ORDER BY {order}""" + _page(limit, offset), tuple(params))
    return rows, total


def runs(conn: psycopg.Connection, *, kind: str | None, status: str | None, trigger: str | None,
         limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    where, params = [], []
    for col, val in (("kind", kind), ("status", status), ("trigger", trigger)):
        if val:
            where.append(f"r.{col} = %s")
            params.append(val)
    cond = (" WHERE " + " AND ".join(where)) if where else ""
    total = _one(conn, "SELECT count(*) AS n FROM corpus.crawl_run r" + cond, tuple(params))["n"]
    rows = _all(conn, """
        SELECT r.id, r.kind, r.trigger, r.status, r.started_at, r.finished_at, r.parent_run_id, r.stats, r.error,
               extract(epoch FROM coalesce(r.finished_at, now()) - r.started_at)::int AS seconds,
               (SELECT count(*) FROM corpus.fetch_log f WHERE f.run_id = r.id) AS requests
        FROM corpus.crawl_run r""" + cond + " ORDER BY r.started_at DESC" + _page(limit, offset), tuple(params))
    return rows, total


def run_facets(conn: psycopg.Connection) -> dict:
    return {col: [r["v"] for r in _all(conn, f"SELECT DISTINCT {col} AS v FROM corpus.crawl_run ORDER BY 1")]
            for col in ("kind", "status", "trigger")}


def documents(conn: psycopg.Connection, *, lang: str | None, status: str | None, mime: str | None, q: str | None,
              limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    where, params = [], []
    for col, val in (("v.lang", lang), ("v.extraction_status", status), ("v.mime_type", mime)):
        if val:
            where.append(f"{col} = %s")
            params.append(val)
    if q:
        where.append("(v.title ILIKE %s OR v.filename ILIKE %s OR d.media_id = %s)")
        params += [f"%{q}%", f"%{q}%", q]
    cond = (" WHERE " + " AND ".join(where)) if where else ""
    total = _one(conn, "SELECT count(*) AS n FROM corpus.document d JOIN corpus.document_version v "
                       "ON v.id = d.current_version_id" + cond, tuple(params))["n"]
    rows = _all(conn, """
        SELECT d.media_id, d.removed_at, v.version_no, v.lang, v.title, v.filename, v.mime_type, v.size_bytes,
               v.page_count, v.extraction_status, v.fetched_at, v.public_url, length(v.markdown) AS text_chars,
               s.chunk_count
        FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id
        LEFT JOIN corpus.index_state s ON s.owner_key = 'document:' || d.media_id""" + cond
        + " ORDER BY v.fetched_at DESC" + _page(limit, offset), tuple(params))
    return rows, total


def document_facets(conn: psycopg.Connection) -> dict:
    return {
        "lang": [r["v"] for r in _all(conn, "SELECT DISTINCT lang AS v FROM corpus.document_version WHERE lang IS NOT NULL ORDER BY 1")],
        "status": [r["v"] for r in _all(conn, "SELECT DISTINCT extraction_status AS v FROM corpus.document_version ORDER BY 1")],
        "mime": [r["v"] for r in _all(conn, "SELECT DISTINCT mime_type AS v FROM corpus.document_version ORDER BY 1")],
    }


def document_stats(conn: psycopg.Connection) -> dict:
    return _one(conn, """
        SELECT count(*) AS documents, coalesce(sum(v.size_bytes), 0)::bigint AS bytes,
               coalesce(sum(v.page_count), 0)::bigint AS pdf_pages,
               count(*) FILTER (WHERE v.extraction_status = 'ok') AS extracted,
               (SELECT count(*) FROM corpus.document_version) AS versions,
               (SELECT count(*) FROM corpus.document_skip) AS skipped,
               (SELECT count(DISTINCT pd.asset_key) FROM corpus.page_document pd
                  JOIN corpus.page p ON p.current_version_id = pd.page_version_id AND p.removed_at IS NULL
                  LEFT JOIN corpus.document_asset a ON a.asset_key = pd.asset_key
                  LEFT JOIN corpus.document_skip k ON k.asset_key = pd.asset_key
                  WHERE a.asset_key IS NULL AND k.asset_key IS NULL) AS pending
        FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id
        WHERE d.removed_at IS NULL""")


def export_items(conn: psycopg.Connection, *, q: str | None = None, match: str = "keyword",
                 owner_keys: list[str] | None = None, kind: str | None = None, lang: str | None = None,
                 site: str | None = None,
                 state: str = "live", since_days: int | None = None, limit: int = 5000,
                 count_only: bool = False) -> list[dict] | int:
    """Whole current versions (pages, press releases, documents) for a download, shaped like the Markdown export's
    rows so ``export.render`` writes them. Selected by ``q`` (``match``: keyword = full text over the whole text,
    exact = substring of text or title, title = title or URL contains) or-ed with ``owner_keys`` (semantic hits);
    with neither, everything the filters keep. Best match first."""
    out: list[dict] = []
    total = 0
    for row_kind in ("page", "document"):
        if kind and (kind == "document") != (row_kind == "document"):
            continue
        alias, key = ("d", "'document:' || d.media_id") if row_kind == "document" else \
                     ("p", "p.source || ':' || p.external_id")
        text_col, url_col = "v.markdown", ("v.filename" if row_kind == "document" else "p.url")
        where, params, rank, rank_params = [], [], "0", []
        if row_kind == "page" and kind:
            where.append("p.source = %s")
            params.append(kind)
        if site:
            css = "p.source = 'css_page'" if row_kind == "page" else "d.media_id LIKE 'css!_%%' ESCAPE '!'"
            where.append(f"({css}) = (%s = 'css.ch')")
            params.append(site)
        if lang:
            where.append("v.lang = %s")
            params.append(lang)
        if state == "live":
            where.append(f"{alias}.removed_at IS NULL")
        elif state == "removed":
            where.append(f"{alias}.removed_at IS NOT NULL")
        if since_days:
            where.append("v.fetched_at >= now() - make_interval(days => %s)")
            params.append(since_days)
        selectors, sparams = [], []
        if q:
            if match == "keyword":
                tsq = "websearch_to_tsquery(corpus.ts_config(v.lang), %s)"
                selectors.append(f"v.search @@ {tsq}")
                sparams.append(q)
                rank, rank_params = f"ts_rank_cd(v.search, {tsq})", [q]
            elif match == "exact":
                selectors.append(f"({text_col} ILIKE %s ESCAPE '\\' OR v.title ILIKE %s ESCAPE '\\')")
                pattern = f"%{_like_literal(q)}%"
                sparams += [pattern, pattern]
            else:
                selectors.append(f"(v.title ILIKE %s OR {url_col} ILIKE %s)")
                sparams += [f"%{q}%", f"%{q}%"]
        if owner_keys:
            selectors.append(f"{key} = ANY(%s)")
            sparams.append(list(owner_keys))
        if selectors:
            where.append("(" + " OR ".join(selectors) + ")")
            params += sparams
        cond = " WHERE " + " AND ".join(where) if where else ""
        if row_kind == "document":
            frm = "FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id"
            cols = """'document' AS row_kind, d.media_id, d.first_seen_at, d.removed_at, v.version_no, v.asset_key,
                      v.title, v.lang, v.filename, v.mime_type, v.size_bytes, v.public_url, v.public_url AS url,
                      v.document_date, v.source_updated_at, v.fetched_at, v.extraction_status, v.page_count,
                      v.markdown, v.sha256,
                      (SELECT jsonb_agg(DISTINCT cp.url) FROM corpus.current_page cp
                       JOIN corpus.page_document pd ON pd.page_version_id = cp.version_id
                       WHERE pd.media_id = d.media_id) AS linked_from"""
        else:
            frm = "FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id"
            cols = """'page' AS row_kind, p.id AS page_id, p.source, p.external_id, p.lang, p.slug, p.url,
                      p.group_id, p.content_type, p.first_seen_at, p.removed_at, v.id AS version_id, v.version_no,
                      v.title, v.description, v.markdown, v.metadata, v.translations, v.published_at,
                      v.source_updated_at, v.fetched_at, v.fingerprint, v.run_id,
                      (SELECT coalesce(jsonb_agg(jsonb_build_object('media_id', pd.media_id, 'title', pd.title,
                               'url', pd.public_url, 'filename', pd.filename) ORDER BY pd.position), '[]')
                       FROM corpus.page_document pd WHERE pd.page_version_id = v.id) AS documents"""
        if count_only:
            total += _one(conn, f"SELECT count(*) AS n {frm}{cond}", tuple(params))["n"]
            continue
        out += _all(conn, f"SELECT {cols}, {key} AS owner_key, {rank} AS rank {frm}{cond} "
                          f"ORDER BY rank DESC, v.lang, v.title LIMIT %s",
                    (*rank_params, *params, limit))
    if count_only:
        return total
    out.sort(key=lambda r: -(r["rank"] or 0))           # stable: keeps the language and title order within a rank
    return out[:limit]
