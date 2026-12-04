-- A second source: the public pages of css.ch (CSS health insurance), collected by the css_pages step.
ALTER TABLE corpus.crawl_run DROP CONSTRAINT crawl_run_kind_check,
    ADD CONSTRAINT crawl_run_kind_check
        CHECK (kind IN ('pages', 'press_releases', 'css_pages', 'documents', 'export', 'index', 'pipeline'));
ALTER TABLE corpus.page DROP CONSTRAINT page_source_check,
    ADD CONSTRAINT page_source_check CHECK (source IN ('page', 'press_release', 'css_page'));
ALTER TABLE corpus.chunk DROP CONSTRAINT chunk_owner_kind_check,
    ADD CONSTRAINT chunk_owner_kind_check CHECK (owner_kind IN ('page', 'press_release', 'css_page', 'document'));
