# bag-corpus

A repeatable, polite pipeline that turns **www.bag.admin.ch** (Swiss Federal Office of Public Health, FOPH/BAG)
into a **versioned, multilingual Markdown corpus** for retrieval-augmented generation:

- every page in **de / fr / it / en** (about 6,300), every BAG **press release** (about 3,350 per language),
  and every **document** (PDF, DOCX) those pages link to, with the text extracted;
- **Postgres** as the system of record: append-only versions, tombstones, full-text search per language, exact
  substring matching, and an audit log of every HTTP request;
- **Qdrant** for vector search, with embeddings computed **locally** (`multilingual-e5-large`, int8-quantized: one
  vector space for all four languages, and no text leaves the server);
- a **Markdown export** with governance front matter, for any other loader;
- a small **dashboard** showing what was collected, how often, how politely, and what changed.

Deployed on the VPS by the Ansible role `bag_corpus` in `vps-contabo` (runbook: `docs/runbooks/bag-corpus.md` there).

## Quick start (local)

```sh
uv sync --all-extras                       # Python 3.14; extras: embed (fastembed), pdf (pymupdf4llm)
cp .env.example .env
# Postgres 18 + Qdrant, same versions as the server (or `podman compose up -d` with compose.yaml)
make dev-up
uv run bagcorpus migrate
uv run bagcorpus run --limit 5 --since 2026-11-15     # a sample: 5 pages and 5 press releases per language
uv run bagcorpus serve                                # dashboard on http://127.0.0.1:4300
uv run bagcorpus search "Franchise Selbstbehalt" --mode vector
```

A complete run is `uv run bagcorpus run` (what the nightly timer runs). `uv run bagcorpus --help` lists everything.

| Command | What it does |
|---|---|
| `run [--steps …] [--langs de,fr] [--limit N] [--force] [--since DATE] [--no-vectors]` | The pipeline, or some of its steps: `pages,press_releases,documents,export,index` |
| `index [--rebuild]` | Chunk and embed what changed; `--rebuild` drops the collection and re-embeds everything (after a model change) |
| `migrate` | Create or upgrade the schema; prints `applied …` only when something changed |
| `status [--json] [--out FILE]` | Totals, freshness checks, last run per step |
| `doctor` | Postgres, Qdrant and the site answer? Exit 1 otherwise |
| `search QUERY [--mode fts\|exact\|vector] [--lang de]` | Query like a retriever would |
| `serve [--host] [--port]` | The dashboard |

## How it collects (and why it is gentle)

The site is a Nuxt front end over the Livingdocs CMS. The pipeline does not scrape the HTML. It reads the
same JSON the site renders from, which is about 20× smaller and carries ids, dates and translation links:

| What | Source | Cost per run |
|---|---|---|
| "has anything been published?" | `/api/collector/lastPublish.json` | 1 request. If it is unchanged since the last complete sweep, the page sweep stops here |
| page inventory | `/sitemap.xml` → one sitemap per language, merged with `/api/collector/index/pagesToLanguageMap.json` | 6 requests |
| a page | `/api/collector/{lang}/{slug}.json`; on 404, the page's own `__NUXT_DATA__` | 1 request (2 on fallback) |
| press releases | federal news service `d-nsbc-p.admin.ch/v1/search?publisherIDs=20` (BAG), 50 per request, from the last run minus 14 days | 1 per 50, plus 1 per new or edited release (legacy `ONSB` releases carry their text inline: no extra request) |
| documents | the public `/dam/{lang}/sd-web/{id}/{file}` link. Fetched **only for an asset key never stored before**: the site gives every upload a new key, so an unchanged document costs nothing | 0–1 |

Politeness is enforced in one place (`infrastructure/http.py`). Callers cannot bypass it:

- one request at a time, **at most 1 request/s per host** (`BAGCORPUS_REQUESTS_PER_SECOND`), with ±25 % jitter;
- **robots.txt** is honoured, including `Crawl-delay`. The file-service host `backend.bag.admin.ch` says
  `Disallow: /`, so documents are fetched through the public `/dam/` links, and anything disallowed is recorded
  as skipped, never retried;
- 429/5xx are retried with exponential backoff and `Retry-After` (capped at 2 min);
- a **circuit breaker** stops the run after 25 failures in a row, instead of hammering a site that is down. Later
  network steps are skipped, while export and index still run on what is stored;
- a descriptive User-Agent (`BAGCORPUS_CONTACT` adds a contact URL for the site's operators);
- runs are scheduled at night (02:30 Europe/Zurich), plus a light press-release check every 2 h by day.

A complete page sweep is about 6,300 requests, so roughly 2 hours at 1 request/s. On days with no publication it is 1 request.

## Architecture (DDD, ports and adapters)

```
src/bag_corpus/
  domain/            pure: no I/O, no framework
    model.py           identities (PageKey, media id), PageSnapshot, DocumentRef, fingerprint, change rules
    chunking.py        heading-aware chunks with their section path; stable chunk ids
    ports.py           what the use cases need: SiteGateway, repositories, BlobStore, Embedder, VectorIndex…
  application/       use cases, depend on ports only
    harvest.py         pages (sweep, skip-if-unchanged, tombstones) and press releases (incremental)
    documents.py       download once per upload, extract text in worker processes, time-budgeted
    indexing.py        chunks → Postgres (FTS, exact) and Qdrant (vectors), same ids in both
    export.py          Markdown tree + manifest with governance front matter
    pipeline.py        steps in order, one crawl_run each, advisory locks, failure isolation
  infrastructure/    adapters
    http.py            PoliteClient (rate limit, robots, retries, circuit breaker, audit hook)
    bag_site.py        SiteGateway for bag.admin.ch and the news service
    livingdocs.py      anti-corruption layer: CMS components → Markdown and domain objects
    nuxt.py            __NUXT_DATA__ (devalue) decoder
    postgres.py        every repository port + migrations (migrations/*.sql)
    vectors.py         fastembed (local) + Qdrant; HashEmbedder for tests
    extract.py         PDF/DOCX → Markdown (pymupdf4llm)
    storage.py         raw layer on disk, content-addressed
    queries.py         read model for the dashboard and status
  interfaces/
    cli.py, container.py (composition root), web/ (Starlette + Jinja dashboard)
```

The domain decides what counts as "the same page" and "a new version". The site's format is translated in one
module (`livingdocs.py`). A CMS component the renderer does not know is counted per page
(`pages_with_unknown_components` in the run stats), so a site redesign shows up on the dashboard instead of
silently losing text.

## Second source: www.css.ch (step `css_pages`)

The insurer's public pages (by default the private-customer section in de/fr/it/en, ≈ 5,200 pages; setting
`BAGCORPUS_CSS_SECTIONS`) are collected as source `css_page` next to the BAG pages, through the same use case
(`harvest_pages`) and the same polite client.

- **Inventory**: the four language sitemaps named in css.ch's robots.txt. Author profiles, search, error and
  newsletter pages are skipped. Insurance pages come first, then services, then the health magazine.
- **Incremental**: every sitemap entry has a `lastmod`. A page whose stored version carries the same date is not
  fetched again, so after the first sweep (≈ 1.5 h at 1 request/s) a run costs 4 sitemap requests plus the
  changed pages. `--force` re-fetches everything.
- **Parsing** (`infrastructure/css_pages.py`): server-rendered AEM HTML, no browser needed. The content modules
  of `main#l-main` become Markdown: text, FAQ accordions (one `###` heading per question), product
  comparison tables (one column per tier, ✓ / – / the amount) and download lists. Teasers, navigation, forms,
  calculators and service cards are dropped; an unknown module is kept and counted in `unknown_components`.
- **Identity**: the language path (`en/private-customers/…/telmed`); the German path is the translation group.
  Linked PDFs under `/content/dam/` become documents (`css_…` media ids), re-checked when their page changes.
- **Indexing order**: German, then French, Italian, English; within a language css.ch pages first.

## Data model and versioning

Three layers:

1. **Raw** (`data/raw/`): every payload and file as received, content-addressed (`sha256`). A version row
   points at its exact bytes, so any Markdown can be re-derived later with a better renderer.
2. **Normalised** (Postgres schema `corpus`): pages, versions, documents, links between them.
3. **Retrieval** (`corpus.chunk` + Qdrant): chunks of the current versions only.

| Table | Holds | Rule |
|---|---|---|
| `crawl_run` | one row per step per run: trigger, status, params, stats, code revision, site marker | parent run `pipeline` groups the steps |
| `fetch_log` | every HTTP request: url, purpose, status, outcome, bytes, ms, attempt | audit and politeness reporting |
| `page` | identity: `source` + `external_id` (`ld_10585`, `bag_24833`), lang, slug, url, **translation `group_id`**, `indexable` (robots noindex), first/last seen, `removed_at` | a slug rename keeps the identity |
| `page_version` | title, description, Markdown, metadata, translations, publish/updated dates, fingerprint, raw pointer, per-language `tsvector` | **append-only**; a new row only when the fingerprint changes |
| `page_document` | the documents a page version links to, in order | |
| `document`, `document_version`, `document_asset` | a file by media id; one version per distinct content; every asset key the site published mapped to its version | identical bytes under a new key make no new version |
| `document_skip` | assets not stored and why (`too_large`, `mime_not_collected`, `disallowed`, `not_found`, `error`) | errors retried 3× at most |
| `chunk`, `index_state` | current chunks (FTS + trigram) and what is in Qdrant with which model | point id = chunk id |
| views `current_page`, `current_document`, `translation_group` | the live corpus | |

**Change detection.** The fingerprint is the SHA-256 of the normalised Markdown, title, description and the
document asset keys. Cosmetic payload churn (teaser dates, ids) makes no new version.
**Removal.** A page missing from `removed_after_missing_runs` (2) consecutive *complete* sweeps gets
`removed_at`. It is never deleted, it leaves the vector index, and it is resurrected if it comes back. A sample
run (`--limit`) never tombstones.
**Translations.** Every page carries its translation group id and the URLs of its translations, so an answer
can switch language or cite the user's language version.

## Governance metadata

Every exported Markdown file starts with front matter like this (abridged):

```yaml
id: page:ld_10585
kind: page
title: Chikungunya
lang: en
url: https://www.bag.admin.ch/en/chikungunya
translation_group: Wgpq8hXvEsqm
translations: {it: …/it/febbre-chikungunya, fr: …/fr/fievre-de-chikungunya, de: …}
published_at: '2024-09-11T11:35:34+00:00'
source_updated_at: '2026-11-23T10:40:58.372000+00:00'
version: 1
content_sha256: 3f1c…
first_seen_at: …
fetched_at: …
run_id: 2
documents: [{media_id: yKCWkzW3Nx2M, title: …, url: …/dam/en/sd-web/…pdf}]
related: [{title: …, url: …}]
governance:
  publisher: Federal Office of Public Health FOPH (BAG)
  terms_url: https://www.admin.ch/gov/en/start/terms-and-conditions.html
  attribution: 'Source: Federal Office of Public Health FOPH (BAG), https://www.bag.admin.ch'
  collected_by: bag-corpus 0.1.0 (<git revision>)
```

The same fields are in Postgres (`page_version.metadata`, `crawl_run`), and the Qdrant payload carries
`owner_key`, `lang`, `url`, `title`, `heading_path`, `version_id`, `published_at`, `content_type`, `group_id` and
the embedding model, so every retrieved chunk can be cited and traced back to a run and its raw bytes.

## Querying (for the RAG side)

Both sites are in Postgres, query-ready, as soon as a page is collected (no need to wait for embedding).
Connect as the read-only role `bag_corpus_reader` (or the owner) and use the query layer below; the storage tables
underneath may change, these names will not.

| Object | One row per | Use |
|---|---|---|
| `corpus.content` | live page of bag.admin.ch or css.ch: `id`, `site`, `kind`, `lang`, `url`, `title`, `description`, `markdown`, `content_type`, `translation_group`, `translations`, `published_at`, `source_updated_at`, `collected_at`, `version`, `keywords`, `breadcrumb`, `author` | whole pages, filters, joins |
| `corpus.content_chunk` | passage: `id` (= Qdrant point id), `content_id`, `site`, `lang`, `title`, `url`, `heading_path`, `text` | fetch the passages a vector search returned |
| `corpus.search_content(q, lang, site, lim)` | ranked full-text hit with a `«highlighted»` snippet; without `lang`, all four languages, each page with its own stemming | keyword search |
| `corpus.find_exact(q, lang, site, lim)` | case-insensitive substring hit (trigram index) with the text around it | amounts, article numbers, phone numbers, product names |

```sql
SELECT id, url, snippet FROM corpus.search_content('Franchise ändern', lang => 'de', lim => 5);
SELECT id, url, snippet FROM corpus.search_content('assurance complémentaire', site => 'css.ch');
SELECT id, url, snippet FROM corpus.find_exact('Art. 64a KVG');
SELECT title, url, markdown FROM corpus.content WHERE site = 'css.ch' AND content_type = 'insurance' AND lang = 'fr';
SELECT c.lang, c.url FROM corpus.content c WHERE c.translation_group = (
    SELECT translation_group FROM corpus.content WHERE url = 'https://www.css.ch/de/privatkunden/richtig-versichert.html');
SELECT * FROM corpus.content_chunk WHERE id = ANY('{…point ids from Qdrant…}'::uuid[]);
```

`site` is `bag.admin.ch` or `css.ch`; `kind` is `page`, `press_release` or `css_page`; for css.ch pages
`content_type` is the section (`insurance`, `service`, `health`).

Vector search: collection `bag_corpus`, cosine distance, filter on `lang` / `owner_kind` / `content_type`.
Embed the query with the same model and the `query: ` prefix (`bagcorpus search --mode vector` shows how).
Chunk ids are the same in both stores, so hybrid retrieval (vector + full text, then rank fusion) joins on `id`.

## Operations

| | |
|---|---|
| Schedule (server) | `bagcorpus-pipeline.timer` nightly 02:30; `bagcorpus-news.timer` every 2 h 07:10–21:10 (press releases, documents, export, index) |
| Overlap | each step takes a Postgres advisory lock; a second run skips a busy step |
| Documents backlog | extraction runs in `BAGCORPUS_EXTRACT_WORKERS` processes; each run stops downloading after `BAGCORPUS_DOCUMENTS_TIME_BUDGET_MINUTES` (150) and the rest stays pending |
| Embedding backlog | the index step stops after `BAGCORPUS_INDEX_TIME_BUDGET_MINUTES` (240); the first full embedding on CPU takes several nightly runs, the rest stays queued |
| Logs | structured (JSON on the server, `journalctl -u 'bagcorpus-*'`); every request in `corpus.fetch_log` |
| Dashboard | `bagcorpus serve` (server: `make tunnel ONLY=corpus`, http://localhost:4300): overview, runs with request rate, changes and diffs between versions, documents, errors, search |
| Status file | `BAGCORPUS_STATUS_FILE` (JSON) after every run, for the Observatory |

Settings are environment variables with the prefix `BAGCORPUS_`; see `src/bag_corpus/config.py` for all of
them with their defaults.

## Tests

```sh
uv run pytest -q                                        # unit + use cases with in-memory fakes, no network
BAGCORPUS_TEST_DATABASE_URL=postgresql://bag_corpus:bag_corpus@127.0.0.1:25432/bag_corpus_test \
  uv run pytest -q -m integration                       # against real Postgres (make dev-up)
uv run ruff check src tests
```

Fixtures in `tests/fixtures/` are real payloads from the site (pages, a press release page, a news-service
response), so a change in the site's format shows up as a failing renderer test.

## Licences and limits

- PDF extraction uses PyMuPDF / pymupdf4llm (AGPL-3.0), an optional extra (`pdf`).
- OCR is off: scanned PDFs without a text layer are stored but recorded as `empty`.
- The legacy press releases (`ONSB`, before about 2025) link to admin.ch, where they were published.
- No backup yet: Postgres and the raw layer exist once, on the server. Everything can be fetched again, but the
  version history from before a loss cannot.
