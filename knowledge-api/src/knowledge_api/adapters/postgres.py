"""Postgres adapter: full-text, exact and metadata access through the corpus' stable query layer.

Only ``corpus.content`` (one row per live page), ``corpus.content_chunk`` (one row per passage, id = Qdrant point
id) and their ``search`` tsvectors are used, never the storage tables, so the scrapping pipeline may change its
internals. The read-only role ``bag_corpus_reader`` is enough.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Sequence
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from ..domain.models import Candidate, site_of
from ..domain.ports import StoreUnavailable

log = logging.getLogger(__name__)

TS_CONFIG = {"de": "pg_catalog.german", "fr": "pg_catalog.french", "it": "pg_catalog.italian",
             "en": "pg_catalog.english"}
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def tsquery_text(terms: Sequence[str]) -> str:
    """OR of the terms for ``to_tsquery``; the words of a multi-word term are AND-ed (``assurance de base`` ->
    ``(assurance & de & base)``; to_tsquery drops the stopwords and stems the rest). Only letters and digits reach
    the query, so it cannot be malformed."""
    parts = []
    for t in terms:
        ws = _WORD.findall(t)
        if ws:
            parts.append("(" + " & ".join(ws) + ")" if len(ws) > 1 else ws[0])
    return " | ".join(dict.fromkeys(parts))


class PostgresCorpus:
    """``CorpusStore`` over the scrapping pipeline's Postgres (connection pool, read-only)."""

    def __init__(self, dsn: str, *, min_size: int = 1, max_size: int = 8, statement_timeout_ms: int = 8000,
                 connect_timeout_s: float = 5.0) -> None:
        self.pool = ConnectionPool(
            dsn, min_size=min_size, max_size=max_size, open=False, timeout=connect_timeout_s,
            kwargs={"row_factory": dict_row, "autocommit": True,
                    "options": f"-c statement_timeout={statement_timeout_ms}",
                    "connect_timeout": int(max(connect_timeout_s, 1))},
            name="knowledge-api")
        self._stats: dict[tuple[str, str], tuple[int, dict[str, int]]] = {}
        self._lexeme_cache: dict[tuple[str, str], list[str]] = {}

    def open(self) -> None:
        self.pool.open(wait=False)

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def _conn(self):
        try:
            with self.pool.connection() as conn:
                yield conn
        except PoolTimeout as e:
            raise StoreUnavailable("postgres unreachable (pool timeout)") from e
        except psycopg.OperationalError as e:
            raise StoreUnavailable(f"postgres unavailable: {e.__class__.__name__}") from e

    def _all(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return conn.execute(sql, params).fetchall()

    def healthy(self) -> bool:
        try:
            return self._all("SELECT 1 AS ok")[0]["ok"] == 1
        except Exception:  # noqa: BLE001 - health check
            return False

    # ------------------------------------------------------------ retrieval

    @staticmethod
    def _filters(alias: str, sites: list[str] | None, content_types: list[str] | None, *, page: bool) -> str:
        out = []
        if sites:
            out.append(f"{alias}.site = ANY(%(sites)s)")
        if content_types:
            out.append(f"{alias}.content_type = ANY(%(ctypes)s)" if page else
                       f"EXISTS (SELECT 1 FROM corpus.content f WHERE f.id = {alias}.content_id "
                       "AND f.content_type = ANY(%(ctypes)s))")
        return "".join(f" AND {f}" for f in out)

    # ------------------------------------------------------------ term statistics (IDF)

    def load_stats(self) -> None:
        """Document frequency of every lexeme, per language, for chunks and for pages (``ts_stat``: under a second
        per table and language). Keyword ranking weights each term group by its IDF; without these statistics every
        group weighs the same. Lexemes seen once are not kept (their df is 1 by default)."""
        stats: dict[tuple[str, str], tuple[int, dict[str, int]]] = {}
        for table, view in (("chunk", "corpus.content_chunk"), ("page", "corpus.content")):
            for lang in TS_CONFIG:
                inner = f"SELECT search FROM {view} WHERE lang = '{lang}'"
                n = self._all(f"SELECT count(*) AS n FROM {view} WHERE lang = %s", (lang,))[0]["n"]
                rows = self._all("SELECT word, ndoc FROM ts_stat(%s) WHERE ndoc > 1", (inner,))
                stats[(table, lang)] = (int(n), {r["word"]: int(r["ndoc"]) for r in rows})
        self._stats = stats
        log.info("term statistics loaded: %s", {f"{t}/{lang}": n for (t, lang), (n, _) in stats.items()})

    def _lexemes(self, pairs: Sequence[tuple[str, str]]) -> dict[tuple[str, str], list[str]]:
        missing = [p for p in dict.fromkeys(pairs) if p not in self._lexeme_cache]
        if missing:
            rows = self._all("""
                SELECT x.l, x.t, tsvector_to_array(to_tsvector(x.c::regconfig, x.t)) AS lx
                FROM unnest(%s::text[], %s::text[], %s::text[]) AS x(l, c, t)""",
                             ([lang for lang, _ in missing], [TS_CONFIG[lang] for lang, _ in missing],
                              [t for _, t in missing]))
            if len(self._lexeme_cache) > 50_000:
                self._lexeme_cache.clear()
            for r in rows:
                self._lexeme_cache[(r["l"], r["t"])] = list(r["lx"] or [])
        return {p: self._lexeme_cache.get(p, []) for p in pairs}

    def weigh_groups(self, table: str, lang: str, groups: Sequence[Sequence[str]],
                     common_df: float) -> list[tuple[str, float, bool]]:
        """For each synonym group: (tsquery text, IDF weight, selective?). A group is selective when it occurs in
        at most ``common_df`` of the documents; groups whose words are all stopwords are dropped."""
        stats = getattr(self, "_stats", {}).get((table, lang))
        lex = self._lexemes([(lang, t) for g in groups for t in g]) if stats else {}
        out = []
        for g in groups:
            q = tsquery_text(g)
            if not q:
                continue
            if not stats:
                out.append((q, 1.0, True))
                continue
            n, df_of = stats
            dfs = [min(df_of.get(x, 1) for x in lex[(lang, t)]) for t in g if lex.get((lang, t))]
            if not dfs:
                continue  # only stopwords
            df = min(n, sum(dfs))
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            out.append((q, idf, df <= common_df * n))
        return out

    def _keyword_sql(self, table: str, groups: dict[str, list[list[str]]], *, limit: int,
                     sites: list[str] | None, content_types: list[str] | None, rank_function: str,
                     normalization: int, common_df: float) -> list[dict[str, Any]]:
        """Per language: match = any selective group (any group when none is selective), rank = sum over groups
        of IDF x ts_rank. Each language uses its own stemming; the best rows of all languages are merged."""
        if rank_function not in ("ts_rank", "ts_rank_cd"):
            raise ValueError(f"unknown rank function {rank_function!r}")
        parts, params = [], {"sites": sites, "ctypes": content_types, "norm": normalization, "lim": limit}
        alias = "cc" if table == "chunk" else "c"
        for i, (lang, gs) in enumerate(groups.items()):
            if lang not in TS_CONFIG or not gs:
                continue
            weighed = self.weigh_groups(table, lang, gs, common_df)
            if not weighed:
                continue
            selective = [q for q, _, sel in weighed if sel] or [q for q, _, _ in weighed]
            params[f"cfg{i}"], params[f"l{i}"] = TS_CONFIG[lang], lang
            params[f"m{i}"] = " | ".join(f"({q})" for q in selective)
            rank_terms = []
            for j, (q, w, _) in enumerate(weighed):
                params[f"g{i}_{j}"], params[f"w{i}_{j}"] = q, w
                rank_terms.append(f"%(w{i}_{j})s * {rank_function}({alias}.search, "
                                  f"to_tsquery(%(cfg{i})s::regconfig, %(g{i}_{j})s), %(norm)s)")
            rank = " + ".join(rank_terms)
            match = f"{alias}.search @@ to_tsquery(%(cfg{i})s::regconfig, %(m{i})s)"
            if table == "chunk":
                parts.append(f"""(SELECT cc.id::text AS id, cc.content_id, cc.kind, cc.lang, cc.title, cc.url,
                           cc.heading_path, cc.ordinal, cc.text, ({rank}) AS rank
                    FROM corpus.content_chunk cc
                    WHERE cc.lang = %(l{i})s AND {match}{self._filters('cc', sites, content_types, page=False)}
                    ORDER BY rank DESC, cc.id LIMIT %(lim)s)""")
            else:
                parts.append(f"""(SELECT c.id, c.kind, c.lang, c.title, c.url, c.content_type, c.translation_group,
                           c.breadcrumb, c.description, c.published_at, c.source_updated_at, ({rank}) AS rank
                    FROM corpus.content c
                    WHERE c.lang = %(l{i})s AND c.indexable AND {match}
                      AND NOT EXISTS (SELECT 1 FROM corpus.content_chunk x WHERE x.content_id = c.id)
                      {self._filters('c', sites, content_types, page=True)}
                    ORDER BY rank DESC, c.id LIMIT %(lim)s)""")
        if not parts:
            return []
        return self._all("SELECT * FROM (" + " UNION ALL ".join(parts) + ") u ORDER BY rank DESC, id LIMIT %(lim)s",
                         params)

    def keyword_chunks(self, groups: dict[str, list[list[str]]], *, limit: int, sites: list[str] | None = None,
                       content_types: list[str] | None = None, rank_function: str = "ts_rank",
                       normalization: int = 1, common_df: float = 0.1) -> list[Candidate]:
        rows = self._keyword_sql("chunk", groups, limit=limit, sites=sites, content_types=content_types,
                                 rank_function=rank_function, normalization=normalization, common_df=common_df)
        return [Candidate(key=r["id"], content_id=r["content_id"], source="chunk", lang=r["lang"], title=r["title"],
                          url=r["url"], kind=r["kind"], site=site_of(r["kind"], r["content_id"]),
                          heading_path=list(r["heading_path"] or []), ordinal=r["ordinal"], text=r["text"])
                for r in rows]

    def keyword_pages(self, groups: dict[str, list[list[str]]], *, limit: int, sites: list[str] | None = None,
                      content_types: list[str] | None = None, rank_function: str = "ts_rank",
                      normalization: int = 1, common_df: float = 0.1) -> list[Candidate]:
        rows = self._keyword_sql("page", groups, limit=limit, sites=sites, content_types=content_types,
                                 rank_function=rank_function, normalization=normalization, common_df=common_df)
        return [self._page_candidate(r) for r in rows]

    def exact(self, patterns: Sequence[str], *, limit: int, langs: Sequence[str] | None = None,
              sites: list[str] | None = None, content_types: list[str] | None = None) -> list[Candidate]:
        if not patterns:
            return []
        rx = "|".join(f"({p})" for p in patterns)
        score = " + ".join(f"(t ~* %(p{i})s)::int" for i in range(len(patterns)))
        params: dict[str, Any] = {"rx": rx, "lim": limit, "sites": sites, "ctypes": content_types,
                                  "langs": list(langs) if langs else None,
                                  **{f"p{i}": p for i, p in enumerate(patterns)}}
        chunks = self._all(f"""
            SELECT * FROM (SELECT cc.id::text AS id, cc.content_id, cc.kind, cc.lang, cc.title, cc.url,
                                  cc.heading_path, cc.ordinal, cc.text AS t
                           FROM corpus.content_chunk cc WHERE cc.text ~* %(rx)s
                           {self._filters('cc', sites, content_types, page=False)} LIMIT 200) h
            ORDER BY ({score}) DESC, (lang = ANY(coalesce(%(langs)s, ARRAY[lang]))) DESC, length(t), id
            LIMIT %(lim)s""", params)
        lang_filter = " AND c.lang = ANY(%(langs)s)" if langs else ""
        pages = self._all(f"""
            SELECT * FROM (SELECT c.id, c.kind, c.lang, c.title, c.url, c.content_type, c.translation_group,
                                  c.breadcrumb, c.description, c.published_at, c.source_updated_at, c.markdown AS t
                           FROM corpus.content c
                           WHERE c.indexable AND (c.markdown ~* %(rx)s OR c.title ~* %(rx)s){lang_filter}
                             AND NOT EXISTS (SELECT 1 FROM corpus.content_chunk x WHERE x.content_id = c.id)
                             {self._filters('c', sites, content_types, page=True)} LIMIT 200) h
            ORDER BY ({score}) DESC, length(t), id LIMIT %(lim)s""", params)
        out = [Candidate(key=r["id"], content_id=r["content_id"], source="chunk", lang=r["lang"], title=r["title"],
                         url=r["url"], kind=r["kind"], site=site_of(r["kind"], r["content_id"]),
                         heading_path=list(r["heading_path"] or []), ordinal=r["ordinal"], text=r["t"])
               for r in chunks]
        # interleave: chunk 1, page 1, chunk 2, ... (both are exact matches; neither list is better per se)
        merged: list[Candidate] = []
        page_cands = [self._page_candidate(r) for r in pages]
        for i in range(max(len(out), len(page_cands))):
            merged += out[i:i + 1] + page_cands[i:i + 1]
        return merged[:limit]

    @staticmethod
    def _page_candidate(r: dict[str, Any]) -> Candidate:
        return Candidate(key=f"page:{r['id']}", content_id=r["id"], source="page", lang=r["lang"], title=r["title"],
                         url=r["url"], kind=r["kind"], site=site_of(r["kind"], r["id"]),
                         content_type=r.get("content_type"), translation_group=r.get("translation_group"),
                         breadcrumb=list(r.get("breadcrumb") or []), description=r.get("description"),
                         published_at=r.get("published_at"), updated_at=r.get("source_updated_at"))

    # ------------------------------------------------------------ metadata and text

    def pages(self, content_ids: Sequence[str], *, urls: Sequence[str] = (), markdown_ids: Sequence[str] = (),
              max_markdown: int = 60000) -> dict[str, dict[str, Any]]:
        """Page metadata by content id; ``markdown`` (cut to ``max_markdown``) only for ``markdown_ids``. Give the
        pages' ``urls`` too: the view's id is computed, the url is indexed (0.2 ms instead of 100 ms)."""
        if not content_ids:
            return {}
        where = "url = ANY(%(urls)s) AND id = ANY(%(ids)s)" if urls else "id = ANY(%(ids)s)"
        rows = self._all(f"""
            SELECT id, site, kind, lang, url, title, description, content_type, translation_group, translations,
                   breadcrumb, published_at, source_updated_at,
                   CASE WHEN id = ANY(%(md)s) THEN left(markdown, %(max)s) END AS markdown
            FROM corpus.content WHERE {where}""",
                         {"urls": list(set(urls)), "ids": list(set(content_ids)), "md": list(set(markdown_ids)),
                          "max": max_markdown})
        return {r["id"]: r for r in rows}

    def markdown(self, content_ids: Sequence[str], max_chars: int = 60000) -> dict[str, str]:
        if not content_ids:
            return {}
        rows = self._all("SELECT id, left(markdown, %s) AS markdown FROM corpus.content WHERE id = ANY(%s)",
                         (max_chars, list(set(content_ids))))
        return {r["id"]: r["markdown"] or "" for r in rows}

    def neighbours(self, wanted: Sequence[tuple[str, int]], window: int) -> dict[str, list[dict[str, Any]]]:
        if not wanted:
            return {}
        rows = self._all("""
            SELECT cc.id::text AS id, cc.content_id, cc.ordinal, cc.heading_path, cc.text
            FROM corpus.content_chunk cc
            JOIN unnest(%s::text[], %s::int[]) AS w(cid, o)
              ON cc.content_id = w.cid AND cc.ordinal BETWEEN w.o - %s AND w.o + %s
            ORDER BY cc.content_id, cc.ordinal""",
                         ([c for c, _ in wanted], [o for _, o in wanted], window, window))
        out: dict[str, list[dict[str, Any]]] = {}
        seen: set[str] = set()
        for r in rows:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            out.setdefault(r["content_id"], []).append(r)
        return out

    def urls_in_lang(self, groups: Sequence[str], lang: str) -> dict[str, str]:
        if not groups:
            return {}
        rows = self._all("""
            SELECT DISTINCT ON (translation_group) translation_group, url FROM corpus.content
            WHERE translation_group = ANY(%s) AND lang = %s ORDER BY translation_group, id""",
                         (list(set(groups)), lang))
        return {r["translation_group"]: r["url"] for r in rows}

    def document(self, content_id: str) -> dict[str, Any] | None:
        rows = self._all("""
            SELECT id, site, kind, lang, url, title, description, markdown, content_type, translation_group,
                   translations, published_at, source_updated_at
            FROM corpus.content WHERE id = %s""", (content_id,))
        return rows[0] if rows else None

    def translation(self, group: str, lang: str) -> dict[str, Any] | None:
        rows = self._all("""
            SELECT id, site, kind, lang, url, title, description, markdown, content_type, translation_group,
                   translations, published_at, source_updated_at
            FROM corpus.content WHERE translation_group = %s AND lang = %s ORDER BY id LIMIT 1""", (group, lang))
        return rows[0] if rows else None

    def translations(self, group: str) -> dict[str, str]:
        rows = self._all("SELECT lang, url FROM corpus.content WHERE translation_group = %s ORDER BY lang, id",
                         (group,))
        out: dict[str, str] = {}
        for r in rows:
            out.setdefault(r["lang"], r["url"])
        return out

    def chunks_of(self, content_id: str) -> list[dict[str, Any]]:
        return self._all("""
            SELECT id::text AS id, content_id, kind, site, lang, title, url, heading_path, ordinal, text
            FROM corpus.content_chunk WHERE content_id = %s ORDER BY ordinal""", (content_id,))
