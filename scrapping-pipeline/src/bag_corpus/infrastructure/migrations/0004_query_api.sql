-- A query API over both sites, for applications (RAG, exact lookups) that should not know the storage tables.
--
--   corpus.content            one row per live page of bag.admin.ch and css.ch (current version, full Markdown)
--   corpus.content_chunk      one row per passage; id = the Qdrant point id
--   corpus.search_content()   ranked full-text search, per language or across all four, with a snippet
--   corpus.find_exact()       case-insensitive substring search (article numbers, amounts, product names)

CREATE VIEW corpus.content AS
SELECT p.source || ':' || p.external_id                              AS id,
       CASE p.source WHEN 'css_page' THEN 'css.ch' ELSE 'bag.admin.ch' END AS site,
       p.source                                                      AS kind,
       p.lang,
       p.url,
       v.title,
       v.description,
       v.markdown,
       p.content_type,
       p.group_id                                                    AS translation_group,
       v.translations,
       v.published_at,
       v.source_updated_at,
       v.fetched_at                                                  AS collected_at,
       p.first_seen_at,
       v.version_no                                                  AS version,
       v.fingerprint                                                 AS content_sha256,
       coalesce(v.metadata -> 'keywords', '[]'::jsonb)               AS keywords,
       coalesce(v.metadata -> 'breadcrumb', '[]'::jsonb)             AS breadcrumb,
       nullif(v.metadata ->> 'author', '')                           AS author,
       p.indexable,
       length(v.markdown)                                            AS chars,
       v.search,
       p.id                                                          AS page_id,
       v.id                                                          AS version_id
FROM corpus.page p
JOIN corpus.page_version v ON v.id = p.current_version_id
WHERE p.removed_at IS NULL;

CREATE VIEW corpus.content_chunk AS
SELECT c.id,
       c.owner_key                                                   AS content_id,
       CASE WHEN c.owner_kind = 'css_page' OR c.owner_key LIKE 'document:css\_%' THEN 'css.ch'
            ELSE 'bag.admin.ch' END                                  AS site,
       c.owner_kind                                                  AS kind,
       c.lang,
       c.title,
       c.url,
       c.heading_path,
       c.ordinal,
       c.text,
       c.version_id,
       c.search
FROM corpus.chunk c;

-- exact (substring) search over whole pages, also before they are chunked
CREATE INDEX page_version_markdown_trgm ON corpus.page_version USING gin (markdown gin_trgm_ops);
CREATE INDEX page_version_title_trgm ON corpus.page_version USING gin (title gin_trgm_ops);

-- a query in the four languages at once: each page is matched with its own language's stemming
CREATE FUNCTION corpus.tsquery_for(q text, lang text DEFAULT NULL) RETURNS tsquery
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN lang IS NOT NULL THEN websearch_to_tsquery(corpus.ts_config(lang), q)
                ELSE websearch_to_tsquery('pg_catalog.german', q) || websearch_to_tsquery('pg_catalog.french', q)
                  || websearch_to_tsquery('pg_catalog.italian', q) || websearch_to_tsquery('pg_catalog.english', q)
           END
$$;

CREATE FUNCTION corpus.search_content(q text, lang text DEFAULT NULL, site text DEFAULT NULL, lim int DEFAULT 20)
RETURNS TABLE (id text, site text, kind text, lang text, title text, url text, content_type text, rank real,
               snippet text)
LANGUAGE sql STABLE AS $$
    WITH query AS (SELECT corpus.tsquery_for(search_content.q, search_content.lang) AS tq),
    hits AS (
        SELECT c.*, ts_rank_cd(c.search, query.tq, 32) AS rank, query.tq
        FROM corpus.content c, query
        WHERE c.search @@ query.tq AND c.indexable
          AND (search_content.lang IS NULL OR c.lang = search_content.lang)
          AND (search_content.site IS NULL OR c.site = search_content.site)
        ORDER BY rank DESC, c.id
        LIMIT search_content.lim)
    SELECT h.id, h.site, h.kind, h.lang, h.title, h.url, h.content_type, h.rank,
           ts_headline(corpus.ts_config(h.lang), h.markdown, h.tq,
                       'MaxFragments=2, MinWords=8, MaxWords=30, FragmentDelimiter=" … ", StartSel=«, StopSel=»')
    FROM hits h ORDER BY h.rank DESC, h.id
$$;

CREATE FUNCTION corpus.find_exact(q text, lang text DEFAULT NULL, site text DEFAULT NULL, lim int DEFAULT 20)
RETURNS TABLE (id text, site text, kind text, lang text, title text, url text, content_type text, snippet text)
LANGUAGE sql STABLE AS $$
    WITH pattern AS (
        SELECT '%' || replace(replace(replace(find_exact.q, '\', '\\'), '%', '\%'), '_', '\_') || '%' AS p)
    SELECT c.id, c.site, c.kind, c.lang, c.title, c.url, c.content_type,
           '…' || substr(c.markdown, greatest(1, strpos(lower(c.markdown), lower(find_exact.q)) - 120),
                         240 + length(find_exact.q)) || '…'
    FROM corpus.content c, pattern
    WHERE (c.markdown ILIKE pattern.p OR c.title ILIKE pattern.p) AND c.indexable
      AND (find_exact.lang IS NULL OR c.lang = find_exact.lang)
      AND (find_exact.site IS NULL OR c.site = find_exact.site)
    ORDER BY (c.title ILIKE pattern.p) DESC, c.site, c.id
    LIMIT find_exact.lim
$$;

DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bag_corpus_reader') THEN
        GRANT SELECT ON corpus.content, corpus.content_chunk TO bag_corpus_reader;
        GRANT EXECUTE ON FUNCTION corpus.tsquery_for(text, text), corpus.search_content(text, text, text, int),
                                  corpus.find_exact(text, text, text, int) TO bag_corpus_reader;
    END IF;
END $$;
