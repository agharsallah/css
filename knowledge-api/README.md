# knowledge-api — the voicebot's retrieval tool

The LLM that answers CSS customers ("answer-engine") must never state a health-insurance fact from memory. It calls
this service instead: **`POST /v1/search`** returns a handful of short, citable passages from the official pages of
the Federal Office of Public Health (**BAG**, bag.admin.ch) and of the insurer (**CSS**, css.ch), with the URL to
cite in the user's language. **`GET /v1/documents/{content_id}`** reads more of one page.

It runs on top of the corpus the [scrapping pipeline](../scrapping-pipeline/README.md) keeps in Postgres (≈12,000
pages in de/fr/it/en, full Markdown) and Qdrant (≈10,000 passages embedded with multilingual-e5-large). It only reads
(read-only database role) and runs every model locally: no question leaves the machine.

- **Hybrid retrieval**: vector search (one multilingual space) + Postgres full text (per-language stemming,
  IDF-weighted synonym groups) + exact lookups (`CHF 300`, `Art. 64a KVG`), fused by reciprocal rank.
- **Works across languages**: a French or Italian question finds German passages (vector search, plus a multilingual
  insurance lexicon for the keyword side), and gets `url_in_lang` pointing to the French/Italian page.
- **Insurance focus**: basic health-insurance pages of the BAG and the CSS insurance/service sections are boosted;
  the CSS health magazine, press releases and sign-language / easy-language variants are demoted.
- **Fits a context budget**: de-duplicated, at most two passages per page, short passages extended with their
  neighbours, everything trimmed at sentence boundaries to `max_chars`.
- **Honest when it has nothing**: an off-topic question gets an empty list, not five random passages.
- **Degrades instead of failing**: Qdrant or the model down → keyword only, with a warning; Postgres down → 503.

Contract with answer-engine: [docs/API.md](docs/API.md) (every endpoint and field, errors, and the LLM tool schemas).

## Quick start

```bash
cd knowledge-api
cp .env.example .env            # database URL (read-only role), Qdrant URL + key; the SSH tunnel must be up
uv sync
uv run knowledge-api search "Was ist der Unterschied zwischen Franchise und Selbstbehalt?" --lang de
uv run knowledge-api serve      # http://127.0.0.1:8030  (OpenAPI UI at /docs)
```

```bash
curl -s localhost:8030/v1/search -H 'content-type: application/json' \
     -d '{"query": "Comment changer de franchise ?", "lang": "fr", "top_k": 3}' | jq '.results[] | {title, url_in_lang, score}'
curl -s 'localhost:8030/v1/documents/page:ld_5565?lang=fr&section=Franchise' | jq .text
curl -s localhost:8030/v1/tools        # OpenAI tool schemas to hand to the LLM
curl -s localhost:8030/health
```

From Python (another module):

```python
from knowledge_api.client import KnowledgeClient

with KnowledgeClient() as kc:                       # KNOWLEDGE_API_URL / KNOWLEDGE_API_KEY from the env
    res = kc.search("Prämienverbilligung Anspruch", lang="it")
    tools = kc.tools()                               # pass to the LLM as tools=[...]
    out = kc.call_tool("search", {"query": "Franchise wechseln Frist"})   # execute a tool call
```

The first start downloads the int8 e5 model (≈560 MB) into `.cache/models` unless the scrapping pipeline's
cache already holds it; loading then takes ≈1 s, the term statistics (IDF) load in the background in ≈5 s.

### Commands

| Command | What |
|---|---|
| `uv run knowledge-api serve [--host --port --reload]` | HTTP API (default `127.0.0.1:8030`) |
| `uv run knowledge-api search "…" [--lang fr] [--mode keyword] [--site css.ch] [--rerank] [--json]` | One search in the terminal, no server |
| `uv run knowledge-api eval [--split eval\|fewshot\|all] [--variants …] [--config other.yaml]` | Retrieval eval on `../Evals` (writes `eval/results/`) |
| `uv run pytest -q` | Offline tests (fakes, no network) |
| `uv run pytest -q -m live` | Against the real corpus (tunnel + `.env`) |
| `uv run ruff check src tests` | Lint |

## Hosted on the VPS

Teammates without an SSH key do not run knowledge-api: answer-engine calls the hosted one.

| | |
|---|---|
| URL | `https://knowledge.38-242-217-131.sslip.io` (`/v1/*` needs `X-API-Key`; `/health` is open: status, dependency booleans, model name; everything else 404) |
| Key | `KNOWLEDGE_API_KEY` in `answer-engine/.env`. Its source of truth is `vault_knowledge_api_key` in the vps-contabo Ansible vault (written to `/etc/knowledge-api/knowledge-api.env` on the server). Ask the server's owner; it is handed over privately |
| Deployed by | Ansible role `knowledge_api` in the vps-contabo repository ([runbook](https://github.com/agharsallah/vps-contabo/blob/main/docs/runbooks/knowledge-api.md)): code synced from a css checkout next to vps-contabo (`knowledge-api/` + `config/`), `uv sync --frozen`, systemd unit `knowledge-api` (user `knowledgeapi`, `127.0.0.1:8030`, `MemoryMax=3G`, `CPUQuota=200%`), nginx with a Let's Encrypt certificate, 10 req/s per IP (burst 30), 16 KB bodies |
| Corpus credentials | not copied: the role's launcher takes the read-only login and Qdrant from the bag corpus env file on the server |

Redeploy (from vps-contabo's `ansible/`, with this repo checked out next to it):

    make check TAGS=knowledge_api    # dry run: the diff, and whether it would restart
    make apply TAGS=knowledge_api    # sync this checkout, uv sync, settings, unit, nginx, smoke checks

A restart is a ~12 s gap while the model loads, so the role restarts only when the code, dependencies or settings
changed, and only after the new release answered `/health` and a keyed search on a second port. Rotate the key:
new key into the vault (`make vault-edit`), `make apply TAGS=knowledge_runtime`, then give the new key to every
teammate. Logs: `ssh -p 3333 root@38.242.217.131 journalctl -u knowledge-api -f` (lengths and timings, never queries).

## How ranking works

```mermaid
flowchart TD
    Q["query + lang"] --> A["1 · Query analysis<br/>language guess · exact tokens (CHF 300, Art. 64a)<br/>lexicon concepts → terms in de/fr/it/en"]
    A --> S["Semantic<br/>e5 query embedding → Qdrant chunks<br/>(+ German hits interleaved for fr/it/en)"]
    A --> K["Keyword · chunks<br/>Postgres FTS per language,<br/>IDF-weighted synonym groups"]
    A --> P["Keyword · whole pages<br/>pages not chunked yet,<br/>same query"]
    A --> E["Exact<br/>trigram regex on chunks + pages<br/>(only when the query has exact tokens)"]
    S --> F["3 · Weighted reciprocal-rank fusion (k = 60)"]
    K --> F
    P --> F
    E --> F
    F --> H["4 · Page metadata (one query) · whole pages cut into<br/>windows, best window kept"]
    H --> D["5 · Insurance prior × answer-language boost × recency tie-break"]
    D --> R["6 · Cross-encoder rerank (optional, off by default)"]
    R --> V["7 · Diversity: ≤ 2 per page, ≤ 2 per translation group,<br/>near-duplicates dropped, same-page penalty"]
    V --> N["8 · Neighbour expansion: short passages get the adjacent<br/>chunk of the same section"]
    N --> B["9 · Budget packing to max_chars (sentence-boundary trims)<br/>url_in_lang via translation groups"]
    B --> O["results[]"]
```

1. **Query analysis** (`domain/query.py`). The language is guessed from function words (the requested `lang` is the
   fallback). Concepts of the insurance lexicon ([config/lexicon.yaml](config/lexicon.yaml): Franchise / franchise /
   franchigia / deductible, Selbstbehalt / quote-part / aliquota, Grundversicherung / LAMal / assurance de base, …)
   turn into keyword terms in every language searched. Amounts, article numbers, quoted phrases and 3+ digit numbers
   become exact patterns (`2'500` = `2’500` = `2500`).
2. **Candidates in parallel** (`adapters/`). Semantic: the e5 query embedding against all chunks; for a non-German
   question the best German chunks are interleaved first, because e5 otherwise prefers off-topic passages in the
   question's language and most chunks are German. Keyword: per language, the query is a list of *synonym groups*
   (one per concept, one per other word); each group weighs its BM25 IDF from `ts_stat` statistics, and a group found
   in more than 10 % of documents only ranks, it does not select. Whole pages not chunked yet are searched the same
   way, so nothing collected is unfindable. Exact: case-insensitive regex on chunks and pages (trigram indexes).
3. **Fusion**: `Σ weight / (60 + rank)` over the lists; no score calibration between engines needed.
4. **Whole pages** are cut at their headings into ≈1,400-character windows; the window with the best weighted term
   overlap (headings count double, exact matches +3) becomes the passage (`id` = `<content_id>#w<n>`).
5. **Prior** (`domain/scoring.py`, rules in [config/knowledge.yaml](config/knowledge.yaml)): BAG pages whose url /
   title / breadcrumb say health insurance ×1.35, css.ch insurance/service ×1.25, css.ch health magazine ×0.55,
   news ×0.7, press releases ×0.8, sign-language / easy-language ×0.3, error pages ×0.1 (unless the question asks
   for that kind of page). Passages in the answer language ×1.05; up to +3 % for recent content.
6. **Rerank** (optional): a multilingual cross-encoder rescoring the top 20. Measured: slower and not better (see
   below), so it is off by default; `rerank: true` per request or `rerank.enabled` in the config turns it on.
7. **Diversity**: greedy selection with a same-page penalty, page and translation-group caps and a word-shingle
   near-duplicate filter (the same paragraph in two languages or on two pages).
8. **Neighbours**: a passage shorter than 500 characters gets the next (then previous) chunk of the same top-level
   section, up to 1,200 extra characters.
9. **Budget**: water-filling over the passages (short ones keep their length), trims at paragraph / sentence
   boundaries, and the lowest-ranked passage is dropped rather than returning one under 250 characters.
   `url_in_lang` comes from the page's translation group.

`score` is the final score scaled so that a passage ranked first by every retriever, on a boosted page, in the
answer language, is 1.0. Compare scores within one response, not across queries.

**Empty results**: when the question names no insurance concept and no exact token and even the best vector hit is
weak (cosine < 0.82; unrelated questions measure 0.73–0.81, corpus questions 0.84+), the answer is `results: []`.

## Configuration

### Environment (`.env`, prefix `KNOWLEDGE_`)

| Variable | Default | Meaning |
|---|---|---|
| `KNOWLEDGE_DATABASE_URL` | — (required) | Postgres of the corpus; use the read-only role (`BAGCORPUS_READ_DATABASE_URL`) |
| `KNOWLEDGE_DB_POOL_MIN` / `_MAX` | `1` / `8` | Connection pool size |
| `KNOWLEDGE_DB_STATEMENT_TIMEOUT_MS` | `8000` | Per-statement timeout |
| `KNOWLEDGE_QDRANT_URL` | — | Qdrant; unset = keyword only (with a warning) |
| `KNOWLEDGE_QDRANT_API_KEY` | — | Qdrant API key |
| `KNOWLEDGE_QDRANT_COLLECTION` | `bag_corpus` | Collection name |
| `KNOWLEDGE_QDRANT_TIMEOUT_S` | `5` | Qdrant request timeout |
| `KNOWLEDGE_EMBED_MODEL` | `Xenova/multilingual-e5-large-q8` | Must be the model the corpus was indexed with |
| `KNOWLEDGE_EMBED_CACHE_DIR` | `../scrapping-pipeline/data/models` if it holds the model, else `.cache/models` | fastembed cache |
| `KNOWLEDGE_EMBED_THREADS` | ONNX default | CPU threads for the models |
| `KNOWLEDGE_RERANK_CACHE_DIR` | `.cache/models` | Cache of the cross-encoder |
| `KNOWLEDGE_CONFIG` | `config/knowledge.yaml` | Ranking configuration file |
| `KNOWLEDGE_LEXICON` | `lexicon_file` of the config | Lexicon file |
| `KNOWLEDGE_API_KEY` | — | When set, every `/v1/*` call needs header `X-API-Key` (`/health` stays open) |
| `KNOWLEDGE_HOST` / `KNOWLEDGE_PORT` | `127.0.0.1` / `8030` | `serve` address |
| `KNOWLEDGE_CORS_ORIGINS` | empty (CORS off) | Comma-separated allowed origins |
| `KNOWLEDGE_LOG_LEVEL` | `INFO` | Logs carry lengths and timings, never the query text |
| `KNOWLEDGE_WARMUP` | `true` | Embed one query at startup so the first request is fast |
| `KNOWLEDGE_TERM_STATS` | `true` | Load IDF statistics at startup (background thread) |

Callers use `KNOWLEDGE_API_URL` (default `http://127.0.0.1:8030`) and `KNOWLEDGE_API_KEY`.

### `config/knowledge.yaml`

| Key | Default | Meaning |
|---|---|---|
| `retrieval.semantic_k` / `keyword_k` / `page_keyword_k` / `exact_k` | 40 / 40 / 25 / 20 | Candidates per retriever |
| `retrieval.rrf_k` | 60 | RRF constant |
| `retrieval.weight_semantic` / `weight_keyword` / `weight_page_keyword` / `weight_exact` | 1.0 each | RRF weights |
| `retrieval.keyword_rank_function` | `ts_rank` | or `ts_rank_cd` (measured worse) |
| `retrieval.keyword_rank_normalization` | 1 | Postgres rank normalisation (1 = ÷ 1+log(length)) |
| `retrieval.common_df` | 0.1 | A synonym group in more than this share of documents ranks but does not select |
| `retrieval.fused_pool` | 60 | Candidates kept after fusion |
| `retrieval.semantic_pivot_lang` | `de` | Non-German queries: interleave vector hits in this language first (`null` = off) |
| `retrieval.semantic_min_score` | 0.0 | Drop vector hits below this cosine |
| `retrieval.empty_below_semantic` | 0.82 | Off-topic guard (see above); 0 = never empty |
| `retrieval.search_unchunked_pages` | true | Also search pages that have no chunks yet |
| `retrieval.timeout_s` | 8 | Per-retriever timeout (a late retriever is skipped with a warning) |
| `query.expansion` / `query.lexicon_file` | true / `lexicon.yaml` | Lexicon expansion |
| `query.chunk_langs_always` | `[de]` | Always search German chunks by keyword (most chunks are German) |
| `query.max_terms_per_lang` / `min_token_len` | 24 / 2 | Keyword query size |
| `query.exact_detection` | true | Detect amounts / article numbers / quotes / numbers |
| `ranking.domain_rules[]` | see file | `name, factor, sites, kinds, content_types, keywords, not_keywords, unless_query` |
| `ranking.max_domain_boost` / `min_domain_boost` | 2.0 / 0.1 | Clamp of the product of rule factors |
| `ranking.lang_match_boost` | 1.05 | Passage in the answer language |
| `ranking.recency_weight` / `recency_half_life_days` | 0.03 / 730 | Recency tie-break |
| `ranking.insurance_keywords` | see file | What counts as insurance-relevant (eval domain precision) |
| `rerank.enabled` / `model` / `top_n` / `alpha` / `max_chars` | false / `jinaai/jina-reranker-v2-base-multilingual` / 20 / 0.7 / 1200 | Cross-encoder |
| `diversify.max_per_page` / `max_per_group` | 2 / 2 | Caps per page and per translation group |
| `diversify.same_page_penalty` / `near_duplicate_jaccard` | 0.85 / 0.6 | MMR-lite |
| `context.neighbour_min_chars` / `neighbour_max_add_chars` / `neighbour_window` | 500 / 1200 / 1 | Neighbour expansion |
| `context.page_window_chars` / `page_candidates` | 1400 / 12 | Whole-page windows |
| `packing.min_passage_chars` | 250 | Smallest passage worth returning |
| `supplements.enabled` / `dir` / `limit` / `min_score` / `max_chars` | true / `../corpus/supplements` / 2 / 4.0 / 1400 | Cantonal and international official pages (below) |

The **lexicon** ([config/lexicon.yaml](config/lexicon.yaml)) holds 35 concept groups; add a word or a concept there,
no code change. Vocabulary that other modules need too (privacy-filter, Speech-in) lives in
[../config/glossary.yaml](../config/glossary.yaml); this module reads locale codes through css-config
(`lang: "fr-CH"` or `"gsw-BE"` is accepted and reduced to `fr` / `de`).

## Cantons and other countries (supplements)

The federal corpus cannot say where to apply for a premium reduction in Zug, or how co-payments work in Germany.
[corpus/supplements/](corpus/supplements/README.md) holds 15 official pages for that: BAG premium reductions
(de/fr/it, EU/EFTA), the AHV/IV list of the 26 cantonal offices, the cantonal pages of Zürich, Basel-Stadt, Vaud
and Valais, and Germany (gesund.bund.de, BMG), France (service-public.fr) and Italy (Regione Lombardia). They are
searched in process (BM25) and merged into every `/v1/search`:

- A question that names a canton or a country (`"im Kanton Zug"`, `"en France"`, `"Grenzgänger"`) gets that
  region's passage first. Other regions' pages are never returned.
- Otherwise a federal supplement only fills a free place. `top_k` and `max_chars` hold as before.
- Supplement passages have `source: "supplement"`, the official `url`, `publisher` and `updated_at` = fetch date.
- `sites=[…]` or `mode: "exact"` leave them out. To add a page, see the folder README; no code change.

## Evaluation

`uv run knowledge-api eval` runs every case of `../Evals` that the answerer handles (types A explain, B calculation,
C clarify with sources, D recommendation, I boundary) through the pipeline: the first user turn (the Standard German
STT text `std_de` for Swiss German), `lang` = the case's answer language. A hit is a passage from the translation
group of a gold source page (any language of the page counts). Defaults were tuned on `split=fewshot` and are
reported on `split=eval`; full report: [eval/REPORT.md](eval/REPORT.md).

Split `eval` (155 cases; tuning split `fewshot` has 25):

| variant | hit@1 | hit@3 | hit@5 | MRR@5 | domain precision | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|
| keyword only | 0.071 | 0.168 | 0.252 | 0.134 | 0.663 | 278 / 549 |
| semantic only | 0.090 | 0.252 | 0.432 | 0.199 | 0.680 | 249 / 553 |
| hybrid | 0.084 | 0.219 | 0.323 | 0.168 | 0.658 | 289 / 579 |
| hybrid + insurance focus | 0.135 | 0.323 | 0.419 | 0.236 | 0.791 | 261 / 493 |
| **+ lexicon expansion (default)** | **0.258** | **0.503** | **0.600** | **0.386** | **0.875** | **421 / 809** |
| + cross-encoder rerank | 0.265 | 0.555 | 0.632 | 0.408 | 0.914 | 4492 / 6541 |

Coverage: all 180 cases have their gold page in the corpus, 179 have it chunked. Queries are raw customer sentences,
not the short keyword queries the LLM writes, and the gold labels are BAG pages only (an equally good CSS page
counts as a miss), so these numbers are a lower bound. Over HTTP the warm server answered the five verification
queries in 0.10–0.73 s (tunnelled database).

## Layout

```
src/knowledge_api/
  domain/        models (contract), query analysis, lexicon, scoring/fusion, packing, text utils, ports
  adapters/      postgres.py (keyword, exact, metadata), qdrant.py (semantic), models.py (e5, cross-encoder)
  application/   search.py (the pipeline), documents.py (read_document), container.py (wiring)
  interfaces/    api.py (FastAPI), tools.py (LLM tool schemas), cli.py
  client.py      KnowledgeClient for other modules
config/          knowledge.yaml (ranking), lexicon.yaml (multilingual insurance lexicon)
corpus/supplements/  official cantonal / international pages (Markdown + front matter)
eval/            run_eval.py, results/, REPORT.md
tests/           offline tests with fakes; test_live.py (-m live)
```

## Limits

- **Gold labels are BAG pages.** A CSS page that answers the question just as well (e.g. "Krankenkasse kündigen –
  bis wann und wie?") counts as a miss, so hit@k understates usefulness.
- **The corpus is still being chunked.** Pages without chunks are found by keyword only (no vector), and their
  passage is a window chosen by term overlap. As the pipeline indexes more pages, semantic recall improves without
  any change here.
- **Most chunks are German**; French/Italian answers usually cite German passages with a French/Italian
  `url_in_lang`. The page text in the user's language is one `read_document(…, lang=…)` away.
- **IDF statistics** are loaded at startup; restart (or wait for the next deploy) after a large corpus update.
- **Latency** is measured through an SSH tunnel to the database (≈50 ms per round trip); on the server it is lower.
- The cross-encoder is too slow on CPU for a voice turn (≈4 s for 20 passages) and did not help on this eval.
- Language guessing is word-list based: very short queries ("Franchise?") use the requested `lang`.
