-- A chunk's full-text vector gets its page or document title (weight A): a passage of
-- "Health insurance: Benefits and tariffs" matches "insurance" even when its paragraph does not repeat it.
-- The title is what a reader searches for first; the embedding already includes it (Chunk.embedding_text).
DROP INDEX IF EXISTS corpus.chunk_search;
ALTER TABLE corpus.chunk DROP COLUMN search;
ALTER TABLE corpus.chunk ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector(corpus.ts_config(lang), coalesce(title, '')), 'A') ||
    setweight(to_tsvector(corpus.ts_config(lang), corpus.join_path(heading_path)), 'B') ||
    setweight(to_tsvector(corpus.ts_config(lang), text), 'C')) STORED;
CREATE INDEX chunk_search ON corpus.chunk USING gin (search);
