-- bag-corpus: the system of record of what was collected from bag.admin.ch, when, and in which version.
--
-- Rules the schema enforces:
--   * history is append-only: a page or document gets a new *_version row when its content changes; old
--     versions are never updated or deleted (only the pointer current_version_id moves);
--   * nothing is deleted when it disappears from the site: removed_at is set (a tombstone) so that answers
--     given from it can still be traced, and the indexer removes it from retrieval;
--   * every HTTP request is in fetch_log with the run that made it (audit, politeness reporting).
CREATE EXTENSION IF NOT EXISTS pg_trgm;      -- trusted extension: the database owner may create it
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE SCHEMA IF NOT EXISTS corpus;
SET search_path = corpus, public;

-- Postgres text-search configuration for a page language. plpgsql (never inlined) and declared IMMUTABLE, so it
-- can feed generated columns: the mapping is fixed by this migration.
CREATE OR REPLACE FUNCTION corpus.ts_config(lang text) RETURNS regconfig
    LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS
$$ BEGIN
    RETURN CASE lang WHEN 'de' THEN 'pg_catalog.german' WHEN 'fr' THEN 'pg_catalog.french'
                     WHEN 'it' THEN 'pg_catalog.italian' WHEN 'en' THEN 'pg_catalog.english'
                     ELSE 'pg_catalog.simple' END::regconfig;
END $$;

-- array_to_string is only STABLE; the heading path is plain text, so joining it is immutable here
CREATE OR REPLACE FUNCTION corpus.join_path(parts text[]) RETURNS text
    LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS
$$ BEGIN RETURN coalesce(array_to_string(parts, ' '), ''); END $$;

-- ---------------------------------------------------------------- runs and audit
CREATE TABLE corpus.crawl_run (
    id             bigserial PRIMARY KEY,
    kind           text        NOT NULL CHECK (kind IN ('pages', 'press_releases', 'documents', 'export', 'index', 'pipeline')),
    trigger        text        NOT NULL DEFAULT 'manual',          -- manual | timer | test
    status         text        NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running', 'succeeded', 'partial', 'failed', 'skipped', 'aborted')),
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    parent_run_id  bigint REFERENCES corpus.crawl_run (id),
    params         jsonb       NOT NULL DEFAULT '{}',
    stats          jsonb       NOT NULL DEFAULT '{}',
    site_marker    text,                                           -- the site's lastPublish when the run started
    code_revision  text,
    host           text,
    error          text
);
CREATE INDEX crawl_run_kind_started ON corpus.crawl_run (kind, started_at DESC);

CREATE TABLE corpus.fetch_log (
    id          bigserial PRIMARY KEY,
    run_id      bigint REFERENCES corpus.crawl_run (id),
    at          timestamptz NOT NULL DEFAULT now(),
    method      text        NOT NULL DEFAULT 'GET',
    url         text        NOT NULL,
    purpose     text,                                    -- sitemap | page | press_release | document | …
    status      int,
    outcome     text        NOT NULL,                    -- ok | not_modified | not_found | error | skipped
    bytes       int,
    elapsed_ms  int,
    attempt     int         NOT NULL DEFAULT 1,
    error       text
);
CREATE INDEX fetch_log_run ON corpus.fetch_log (run_id);
CREATE INDEX fetch_log_at ON corpus.fetch_log (at DESC);

-- ---------------------------------------------------------------- pages (CMS pages and press releases)
CREATE TABLE corpus.page (
    id                 bigserial PRIMARY KEY,
    source             text        NOT NULL CHECK (source IN ('page', 'press_release')),
    external_id        text        NOT NULL,              -- ld_10585 (CMS) or bag_24833 (news service)
    lang               text        NOT NULL,
    slug               text        NOT NULL,
    url                text        NOT NULL,
    group_id           text,                              -- translation group: same value across languages
    content_type       text,
    indexable          boolean     NOT NULL DEFAULT true, -- false when the page says robots: noindex
    first_seen_at      timestamptz NOT NULL DEFAULT now(),
    first_seen_run     bigint REFERENCES corpus.crawl_run (id),
    last_seen_at       timestamptz NOT NULL DEFAULT now(),
    last_seen_run      bigint REFERENCES corpus.crawl_run (id),
    missing_runs       int         NOT NULL DEFAULT 0,    -- complete sweeps in a row that did not find it
    removed_at         timestamptz,                       -- tombstone
    current_version_id bigint,
    UNIQUE (source, external_id)
);
CREATE INDEX page_lang ON corpus.page (lang) WHERE removed_at IS NULL;
CREATE INDEX page_group ON corpus.page (group_id);
CREATE INDEX page_url ON corpus.page (url);

CREATE TABLE corpus.page_version (
    id                 bigserial PRIMARY KEY,
    page_id            bigint      NOT NULL REFERENCES corpus.page (id),
    version_no         int         NOT NULL,
    change             text        NOT NULL CHECK (change IN ('new', 'changed')),
    fingerprint        text        NOT NULL,              -- sha256 of the normalised content
    lang               text        NOT NULL,
    url                text        NOT NULL,
    title              text        NOT NULL,
    description        text        NOT NULL DEFAULT '',
    markdown           text        NOT NULL,
    metadata           jsonb       NOT NULL DEFAULT '{}',
    translations       jsonb       NOT NULL DEFAULT '[]',
    published_at       timestamptz,
    source_updated_at  timestamptz,                       -- the site's own updatedAt
    fetched_at         timestamptz NOT NULL DEFAULT now(),
    run_id             bigint REFERENCES corpus.crawl_run (id),
    raw_sha256         text,
    raw_path           text,                              -- the payload as received (raw layer on disk)
    raw_format         text,
    search             tsvector GENERATED ALWAYS AS (
                           setweight(to_tsvector(corpus.ts_config(lang), coalesce(title, '')), 'A') ||
                           setweight(to_tsvector(corpus.ts_config(lang), coalesce(description, '')), 'B') ||
                           setweight(to_tsvector(corpus.ts_config(lang), coalesce(markdown, '')), 'C')) STORED,
    UNIQUE (page_id, version_no)
);
CREATE INDEX page_version_search ON corpus.page_version USING gin (search);
CREATE INDEX page_version_fetched ON corpus.page_version (fetched_at DESC);
ALTER TABLE corpus.page ADD CONSTRAINT page_current_version
    FOREIGN KEY (current_version_id) REFERENCES corpus.page_version (id) DEFERRABLE INITIALLY DEFERRED;

-- documents a page version links to (the list as published, in order)
CREATE TABLE corpus.page_document (
    page_version_id    bigint NOT NULL REFERENCES corpus.page_version (id),
    position           int    NOT NULL,
    media_id           text   NOT NULL,
    asset_key          text   NOT NULL,
    title              text   NOT NULL DEFAULT '',
    description        text   NOT NULL DEFAULT '',
    filename           text   NOT NULL,
    mime_type          text   NOT NULL,
    size_bytes         bigint,
    lang               text,
    public_url         text   NOT NULL,
    download_url       text   NOT NULL,
    source_updated_at  timestamptz,
    document_date      timestamptz,
    PRIMARY KEY (page_version_id, position)
);
CREATE INDEX page_document_asset ON corpus.page_document (asset_key);
CREATE INDEX page_document_media ON corpus.page_document (media_id);

-- ---------------------------------------------------------------- documents (PDF, …)
CREATE TABLE corpus.document (
    id                 bigserial PRIMARY KEY,
    media_id           text        NOT NULL UNIQUE,      -- stable across uploads
    lang               text,
    first_seen_at      timestamptz NOT NULL DEFAULT now(),
    last_seen_at       timestamptz NOT NULL DEFAULT now(),
    removed_at         timestamptz,                      -- no current page links to it any more
    current_version_id bigint
);

CREATE TABLE corpus.document_version (
    id                 bigserial PRIMARY KEY,
    document_id        bigint      NOT NULL REFERENCES corpus.document (id),
    version_no         int         NOT NULL,
    asset_key          text        NOT NULL UNIQUE,      -- the site's per-upload key: one row per upload
    sha256             text        NOT NULL,
    size_bytes         bigint      NOT NULL,
    mime_type          text        NOT NULL,
    filename           text        NOT NULL,
    title              text        NOT NULL DEFAULT '',
    lang               text,
    public_url         text        NOT NULL,
    download_url       text        NOT NULL,
    etag               text,
    last_modified      text,
    source_updated_at  timestamptz,
    document_date      timestamptz,
    fetched_at         timestamptz NOT NULL DEFAULT now(),
    run_id             bigint REFERENCES corpus.crawl_run (id),
    blob_path          text        NOT NULL,
    extraction_status  text        NOT NULL CHECK (extraction_status IN ('ok', 'empty', 'unsupported', 'failed')),
    extractor          text,
    page_count         int,
    markdown           text        NOT NULL DEFAULT '',
    search             tsvector GENERATED ALWAYS AS (
                           setweight(to_tsvector(corpus.ts_config(lang), coalesce(title, '')), 'A') ||
                           setweight(to_tsvector(corpus.ts_config(lang), coalesce(markdown, '')), 'C')) STORED,
    UNIQUE (document_id, version_no)
);
CREATE INDEX document_version_search ON corpus.document_version USING gin (search);
CREATE INDEX document_version_sha ON corpus.document_version (sha256);
ALTER TABLE corpus.document ADD CONSTRAINT document_current_version
    FOREIGN KEY (current_version_id) REFERENCES corpus.document_version (id) DEFERRABLE INITIALLY DEFERRED;

-- every asset key the site has published for a document, and the version holding its bytes: a re-upload with
-- identical bytes maps to the existing version instead of making a new one
CREATE TABLE corpus.document_asset (
    asset_key            text PRIMARY KEY,
    media_id             text        NOT NULL,
    document_version_id  bigint      NOT NULL REFERENCES corpus.document_version (id),
    first_seen_at        timestamptz NOT NULL DEFAULT now()
);

-- an asset that could not be stored (error, too big, type not collected): retried a bounded number of times
CREATE TABLE corpus.document_skip (
    asset_key        text PRIMARY KEY,
    media_id         text        NOT NULL,
    reason           text        NOT NULL,             -- error | not_found | too_large | mime_not_collected | disallowed (robots.txt)
    detail           text,
    attempts         int         NOT NULL DEFAULT 1,
    last_attempt_at  timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- retrieval layer
-- The chunks currently retrievable (replaced when their owner gets a new version). Qdrant mirrors this table:
-- chunk.id is the Qdrant point id, so Postgres full-text / exact search and vector search return the same ids.
CREATE TABLE corpus.chunk (
    id              uuid PRIMARY KEY,
    owner_key       text        NOT NULL,              -- page:ld_10585 | press_release:bag_24833 | document:CkcF…
    owner_kind      text        NOT NULL CHECK (owner_kind IN ('page', 'press_release', 'document')),
    version_id      bigint      NOT NULL,              -- page_version.id or document_version.id
    ordinal         int         NOT NULL,
    lang            text        NOT NULL,
    title           text        NOT NULL,
    url             text        NOT NULL,
    heading_path    text[]      NOT NULL DEFAULT '{}',
    text            text        NOT NULL,
    sha256          text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    search          tsvector GENERATED ALWAYS AS (
                        setweight(to_tsvector(corpus.ts_config(lang), corpus.join_path(heading_path)), 'B') ||
                        setweight(to_tsvector(corpus.ts_config(lang), text), 'C')) STORED,
    UNIQUE (owner_key, ordinal)
);
CREATE INDEX chunk_search ON corpus.chunk USING gin (search);
CREATE INDEX chunk_text_trgm ON corpus.chunk USING gin (text gin_trgm_ops);   -- exact / substring matching
CREATE INDEX chunk_lang ON corpus.chunk (lang);

-- what is in the vector index, with which model: an owner is re-embedded when its version or the model changes
CREATE TABLE corpus.index_state (
    owner_key     text PRIMARY KEY,
    version_id    bigint      NOT NULL,
    model         text        NOT NULL,
    chunk_count   int         NOT NULL,
    indexed_at    timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- read models
CREATE VIEW corpus.current_page AS
SELECT p.id AS page_id, p.source, p.external_id, p.lang, p.slug, p.url, p.group_id, p.content_type, p.indexable,
       p.first_seen_at, p.last_seen_at, v.id AS version_id, v.version_no, v.title, v.description, v.markdown,
       v.metadata, v.translations, v.published_at, v.source_updated_at, v.fetched_at, v.fingerprint
FROM corpus.page p JOIN corpus.page_version v ON v.id = p.current_version_id
WHERE p.removed_at IS NULL;

CREATE VIEW corpus.current_document AS
SELECT d.id AS document_id, d.media_id, v.id AS version_id, v.version_no, v.asset_key, v.title, v.lang, v.filename,
       v.mime_type, v.size_bytes, v.public_url, v.document_date, v.source_updated_at, v.fetched_at,
       v.extraction_status, v.page_count, v.markdown, v.sha256
FROM corpus.document d JOIN corpus.document_version v ON v.id = d.current_version_id
WHERE d.removed_at IS NULL;

-- Translations of a page: every live page in the same translation group
CREATE VIEW corpus.translation_group AS
SELECT group_id, source, jsonb_object_agg(lang, jsonb_build_object('url', url, 'page_id', id)) AS pages
FROM corpus.page WHERE removed_at IS NULL AND group_id IS NOT NULL
GROUP BY group_id, source;

-- ---------------------------------------------------------------- read-only login (created by Ansible)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bag_corpus_reader') THEN
        GRANT USAGE ON SCHEMA corpus TO bag_corpus_reader;
        GRANT SELECT ON ALL TABLES IN SCHEMA corpus TO bag_corpus_reader;
        ALTER DEFAULT PRIVILEGES IN SCHEMA corpus GRANT SELECT ON TABLES TO bag_corpus_reader;
        GRANT EXECUTE ON FUNCTION corpus.ts_config(text), corpus.join_path(text[]) TO bag_corpus_reader;
    END IF;
END $$;
