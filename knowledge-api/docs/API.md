# knowledge-api — API reference

Base URL: `http://127.0.0.1:8030` (callers: env `KNOWLEDGE_API_URL`). JSON in, JSON out, UTF-8. The interactive
OpenAPI page is at `/docs`, the schema at `/openapi.json`.

| Method | Path | What |
|---|---|---|
| `POST` | [`/v1/search`](#post-v1search) | Find the most relevant passages for a question (the main tool) |
| `GET` | [`/v1/documents/{content_id}`](#get-v1documentscontent_id) | Read more of one page (or one section), in the answer language |
| `GET` | [`/v1/tools`](#get-v1tools) | OpenAI-format tool schemas for `search` and `read_document` |
| `GET` | [`/health`](#get-health) | Liveness and dependency status |

This is the fixed contract with answer-engine. Fields may be **added** (optional) in later versions, never renamed or
removed: clients must ignore unknown fields. Fields marked *addition* are optional extras of this implementation.

**Authentication.** When the server has `KNOWLEDGE_API_KEY` set, every `/v1/*` request needs the header
`X-API-Key: <key>` (else `401`). Without it, no auth. `/health` is always open.

**Headers on every response.** `Server-Timing: app;dur=<ms>` and `X-Response-Time-Ms`.

**Privacy.** Queries are masked transcripts. The server never logs query text at INFO (only lengths, counts and
timings). Do not put personal data in queries anyway.

---

## POST /v1/search

Find the passages that best answer `query`, from bag.admin.ch (BAG) and css.ch (CSS).

### Request body

| Field | Type | Default | Meaning |
|---|---|---|---|
| `query` | string, 1–500 chars, **required** | | The question or a search phrase, in de / fr / it / en. Standard German for Swiss German users. Short keyword-rich phrases work best ("Franchise wechseln Frist"). |
| `lang` | `"de"` \| `"fr"` \| `"it"` \| `"en"` \| null | null | Language the answer will be written in. Passages in it get a small boost; others are still found (one vector space, multilingual lexicon). `url_in_lang` points to the page's translation in this language. Locale codes are accepted and reduced (`"fr-CH"` → `fr`, `"gsw-BE"` → `de`). |
| `top_k` | int 1–15 | 5 | Passages to return (at most). |
| `max_chars` | int 500–20000 | 6000 | Budget for the sum of all returned `text`. Passages are trimmed at sentence boundaries, the lowest-ranked dropped rather than returned shorter than 250 chars. |
| `sites` | list of `"css.ch"`, `"bag.admin.ch"` \| null | null | Only these sites. |
| `content_types` | list of string \| null | null | Only these content types: css.ch sections `insurance`, `service`, `health`, `other`; BAG `content-page`, `news-page`, `overview-page`, `article-glossary`, … |
| `mode` | `"hybrid"` \| `"semantic"` \| `"keyword"` \| `"exact"` | `"hybrid"` | Retrieval strategy. `semantic`: vectors only. `keyword`: Postgres full text only. `exact`: case-insensitive substring / pattern (amounts, article numbers, product names; the whole query is the pattern when it holds no amount or article). |
| `insurance_focus` | bool | true | Boost basic health-insurance content (BAG health-insurance pages, css.ch insurance and service), demote the CSS health magazine, news, press releases, sign-language / easy-language variants and error pages. |
| `expand_context` | bool | true | Passages shorter than 500 chars get the neighbouring chunk(s) of the same page section. |
| `exclude_ids` | list of string | [] | Passage `id`s already given to the model in this conversation: they are skipped. |
| `published_after` | date (`YYYY-MM-DD`) \| null | null | Only content published or updated after this date (content without a date is excluded). |
| `expand_query` | bool | true | *Addition.* Multilingual insurance-lexicon expansion of the keyword query. |
| `rerank` | bool \| null | null | *Addition.* Cross-encoder rerank. null = server default (`rerank.enabled`, off). `true` when the server has no reranker loaded adds a warning and ranks without it. |
| `trace_id` | string \| null (≤ 128, `[A-Za-z0-9._:-]`) | null | *Addition.* The caller's turn id (the orchestrator's `trace_id`, passed on by answer-engine). Echoed in the response and in the `X-Trace-Id` header, written to the log lines of this request; changes nothing else. The `X-Trace-Id` request header does the same on every endpoint (the body field wins). The query itself is never logged. |

### Response 200

| Field | Type | Meaning |
|---|---|---|
| `query` | string | The query as received (trimmed). |
| `lang` | string \| null | The normalised answer language. |
| `expanded_queries` | list of string | The query, then the keyword query run in each language (query words + lexicon terms). |
| `results` | list of [Passage](#passage) | Best first. **An empty list is a valid answer**: nothing relevant; the caller must say it does not know. |
| `total_chars` | int | Sum of `len(text)` over the results (≤ `max_chars`). |
| `took_ms` | int | Server time for the search. |
| `warnings` | list of string | Degradations, e.g. `"vector store unavailable: keyword only"`, `"reranker not loaded: ranking without it"`, `"page_keyword search timed out"`. |
| `mode` | string | *Addition.* The mode used. |
| `analysis` | object | *Addition.* `query_lang` (guessed language of the query), `exact_terms` (amounts / articles detected), `concepts` (lexicon concept ids, e.g. `deductible`, `copayment`), `keyword_langs`. |
| `timings_ms` | object | *Addition.* Per step: `semantic`, `keyword`, `page_keyword`, `exact`, `retrieve`, `hydrate`, `rerank`, `finish`, `total`. |
| `trace_id` | string \| null | *Addition.* The request's `trace_id` (or `X-Trace-Id` header), echoed. |

#### Passage

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Passage id. For a chunk: the chunk UUID (= Qdrant point id, stable while the page does not change). For a window of a page that has no chunks yet: `<content_id>#w<n>`. Use it in `exclude_ids`. |
| `content_id` | string | The page / document id (`page:ld_5565`, `css_page:de/privatkunden/…`, `press_release:…`, `document:…`). Use with `GET /v1/documents/{content_id}`. |
| `title` | string | Page title. |
| `section` | string | Heading path of the passage joined with `" > "` (`""` if none). Use as `section` of `read_document`. |
| `url` | string | URL of the page the passage was taken from. |
| `url_in_lang` | string | The same page in the requested `lang` when a translation exists, else `url`. **Cite this one.** |
| `site` | string | `"bag.admin.ch"` or `"css.ch"`. |
| `publisher` | string | `"BAG"` (Federal Office of Public Health: official rules) or `"CSS"` (the insurer's own pages). |
| `kind` | string | `page` (BAG page), `press_release`, `css_page`, `document`. |
| `content_type` | string \| null | BAG page type (`content-page`, `news-page`, …) or css.ch section (`insurance`, `service`, `health`, `other`). |
| `lang` | string | Language of `text`. |
| `text` | string | The passage, Markdown (tables kept). Possibly trimmed (ends with ` …`) or extended with neighbours. |
| `score` | float 0–1 | Final relevance; higher is better; comparable within one response only. |
| `published_at` | datetime \| null | Publication date (BAG news, press releases). |
| `updated_at` | datetime \| null | Last update by the site. |
| `signals` | object | Why it ranks here: `semantic_rank`, `keyword_rank` (rank in the vector / full-text list, null when absent), `exact` (matched an exact token), `domain_boost` (product of the insurance-prior factors), `rerank` (cross-encoder probability or null). *Additions:* `semantic_score` (cosine), `page_keyword` (found as a whole page), `lang_match`, `expanded` (ordinals / windows appended as neighbours). |
| `translation_group` | string \| null | *Addition.* Id shared by the translations of a page (de/fr/it/en). |
| `source` | `"chunk"` \| `"page"` | *Addition.* `page` = a window of a page that has no chunks yet. |

### Example

```bash
curl -s localhost:8030/v1/search -H 'content-type: application/json' -d '{
  "query": "Was ist der Unterschied zwischen Franchise und Selbstbehalt?", "lang": "fr", "top_k": 2, "max_chars": 1500}'
```

```json
{
  "query": "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
  "lang": "fr",
  "expanded_queries": [
    "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
    "Franchise Jahresfranchise ordentliche Franchise wählbare Franchise Wahlfranchise Selbstbehalt Kostenbeteiligung Höchstbetrag Selbstbehalt Unterschied zwischen",
    "franchise franchise annuelle franchise ordinaire franchise à option quote-part participation aux coûts participation aux frais"
  ],
  "results": [
    {
      "id": "0f0bd38e-7839-5a6d-87eb-4f3daf4452fc",
      "content_id": "page:ld_5565",
      "title": "Krankenversicherung: Prämien und Kostenbeteiligung",
      "section": "Krankenversicherung: Prämien und Kostenbeteiligung > FAQ Kostenbeteiligung > Wie hoch ist die minimale Kostenbeteiligung?",
      "url": "https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung",
      "url_in_lang": "https://www.bag.admin.ch/fr/assurance-maladie-primes-et-participation-aux-couts",
      "site": "bag.admin.ch",
      "publisher": "BAG",
      "kind": "page",
      "content_type": "content-page",
      "lang": "de",
      "text": "Die ordentliche Franchise beträgt 300 Franken je Kalenderjahr und der jährliche Höchstbetrag des Selbstbehaltes 700 Franken für Erwachsene. Somit ergibt sich für eine versicherte Person mit einer Jahresfranchise von 300 Franken eine maximale Kostenbeteiligung  …(trimmed for this doc)",
      "score": 0.8665,
      "published_at": "2025-02-21T09:51:26Z",
      "updated_at": "2025-11-27T08:45:29.047000Z",
      "signals": {
        "semantic_rank": 8,
        "keyword_rank": 5,
        "exact": false,
        "domain_boost": 1.35,
        "rerank": null,
        "semantic_score": 0.8465,
        "page_keyword": false,
        "lang_match": false,
        "expanded": [
          5
        ]
      },
      "translation_group": "gdMX-OD8nOt4",
      "source": "chunk"
    },
    {
      "id": "0cdb08bd-7545-5dfc-bfa4-e035f739275f",
      "content_id": "css_page:de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/selbstbehalt-reduzieren",
      "title": "Selbstbehalt reduzieren und Kosten sparen",
      "section": "Selbstbehalt reduzieren und Kosten sparen > Kostenbeteiligung Krankenkasse",
      "url": "https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/selbstbehalt-reduzieren.html",
      "url_in_lang": "https://www.css.ch/fr/clients-prives/bien-assure/bon-a-savoir/conseils-assurance/reduction-quote-part.html",
      "site": "css.ch",
      "publisher": "CSS",
      "kind": "css_page",
      "content_type": "insurance",
      "lang": "de",
      "text": "Oft wird die Franchise mit dem Selbstbehalt verwechselt. Versicherte Personen beteiligen sich grundsätzlich an den erbrachten Leistungen ihrer Krankenkasse. Diese [Kostenbeteiligung](https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbet …(trimmed for this doc)",
      "score": 0.7948,
      "published_at": "2025-09-23T01:00:00Z",
      "updated_at": "2026-08-06T00:00:00Z",
      "signals": {
        "semantic_rank": 2,
        "keyword_rank": 14,
        "exact": false,
        "domain_boost": 1.25,
        "rerank": null,
        "semantic_score": 0.8593,
        "page_keyword": false,
        "lang_match": false,
        "expanded": []
      },
      "translation_group": "css:de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/selbstbehalt-reduzieren",
      "source": "chunk"
    }
  ],
  "total_chars": 1476,
  "took_ms": 428,
  "warnings": [],
  "mode": "hybrid",
  "analysis": {
    "query_lang": "de",
    "exact_terms": [],
    "concepts": [
      "deductible",
      "copayment"
    ],
    "keyword_langs": [
      "de",
      "fr"
    ]
  },
  "timings_ms": {
    "semantic": 215,
    "keyword": 269,
    "page_keyword": 260,
    "retrieve": 269,
    "hydrate": 108,
    "finish": 46,
    "total": 428
  }
}
```

Exact lookup (first of the 3 results shown):

```bash
curl -s localhost:8030/v1/search -H 'content-type: application/json' -d '{"query": "Art. 64a KVG", "top_k": 3}'
```

```json
{
  "query": "Art. 64a KVG",
  "lang": null,
  "expanded_queries": [
    "Art. 64a KVG",
    "Grundversicherung obligatorische Krankenpflegeversicherung OKP KVG Krankenversicherungsgesetz Krankenversicherung Krankenkasse Grundversicherer Art 64a"
  ],
  "results": [
    {
      "id": "370206b2-3dcc-5762-a9bb-3b9759b7d764",
      "content_id": "page:ld_5615",
      "title": "Krankenversicherung: Datenaustausch zwischen Versicherern und Kantonen betreffend die Nichtbezahlung von Prämien und Kostenbeteiligungen sowie die Prämienverbilligung",
      "section": "Krankenversicherung: Datenaustausch zwischen Versicherern und Kantonen betreffend die Nichtbezahlung von Prämien und Kostenbeteiligungen sowie die Prämienverbilligung > Weitere Informationen > Zeitraum ab dem 1. Juli 2025",
      "url": "https://www.bag.admin.ch/de/krankenversicherung-datenaustausch-fuer-die-praemienverbilligung-zwischen-versicherern-und-kantonen",
      "url_in_lang": "https://www.bag.admin.ch/de/krankenversicherung-datenaustausch-fuer-die-praemienverbilligung-zwischen-versicherern-und-kantonen",
      "site": "bag.admin.ch",
      "publisher": "BAG",
      "kind": "page",
      "content_type": "content-page",
      "lang": "de",
      "text": "Gestützt auf das KVG, die KVV und die Verordnung des EDI über den Datenaustausch betreffend die Nichtbezahlung von Prämien und Kostenbeteiligungen sowie betreffend die Prämienverbi …(trimmed for this doc)",
      "score": 0.6605,
      "published_at": "2025-01-15T10:41:22Z",
      "updated_at": "2025-10-29T10:37:30.958000Z",
      "signals": {
        "semantic_rank": null,
        "keyword_rank": 1,
        "exact": true,
        "domain_boost": 1.35,
        "rerank": null,
        "semantic_score": null,
        "page_keyword": false,
        "lang_match": false,
        "expanded": [
          0
        ]
      },
      "translation_group": "mHFoYGZ5aT1g",
      "source": "chunk"
    }
  ],
  "total_chars": 2736,
  "took_ms": 255,
  "warnings": [],
  "mode": "hybrid",
  "analysis": {
    "query_lang": "de",
    "exact_terms": [
      "Art. 64a KVG"
    ],
    "concepts": [
      "basic_insurance"
    ],
    "keyword_langs": [
      "de"
    ]
  },
  "timings_ms": {
    "semantic": 75,
    "keyword": 56,
    "page_keyword": 55,
    "exact": 120,
    "retrieve": 121,
    "hydrate": 105,
    "finish": 24,
    "total": 255
  }
}
```

Nothing relevant (off-topic):

```json
{"query": "Rezept für Tiramisu", "lang": "de", "expanded_queries": ["Rezept für Tiramisu", "Rezept Tiramisu"],
 "results": [], "total_chars": 0, "took_ms": 212, "warnings": [], "mode": "hybrid", "...": "..."}
```

---

## GET /v1/documents/{content_id}

Read one page (or one section of it): when a passage is cut off, refers to a table, or the model needs the
conditions and exceptions around it.

| Parameter | In | Type | Default | Meaning |
|---|---|---|---|---|
| `content_id` | path | string | | `content_id` of a search result (it contains `:` and `/`; send it as is). |
| `lang` | query | `de`\|`fr`\|`it`\|`en` (or a locale code) | | Return the translation of the page in this language if one exists (else the page as is). |
| `section` | query | string ≤ 500 | | Only the part under this heading path: the full `section` of a result (`"Kostenbeteiligung > Franchise"`), a unique end of it, or a single heading. Matching ignores case. |
| `max_chars` | query | int 500–20000 | 6000 | Cut `text` to this length (at a sentence boundary) and set `truncated`. |

Response 200:

| Field | Type | Meaning |
|---|---|---|
| `content_id` | string | The page returned (the translation's id when `lang` switched it). |
| `title`, `url`, `site`, `publisher`, `lang` | string | As in a passage. |
| `updated_at` | datetime \| null | Last update by the site. |
| `text` | string | Markdown of the page or section. |
| `truncated` | bool | `text` was cut to `max_chars`. |
| `sections` | list of string | Every heading path of the page (`" > "`-joined), to read another section. |
| `kind`, `content_type`, `published_at`, `translation_group` | | *Additions.* |
| `translations` | object | *Addition.* `{lang: url}` of every language version. |
| `section` | string \| null | *Addition.* The heading path actually returned. |

Documents (PDFs, `document:…`) are rebuilt from their chunks.

```bash
curl -s 'localhost:8030/v1/documents/page:ld_5565?lang=fr&max_chars=800'
```

```json
{
  "content_id": "page:ld_7561",
  "title": "Assurance-maladie : Primes et participation aux coûts",
  "url": "https://www.bag.admin.ch/fr/assurance-maladie-primes-et-participation-aux-couts",
  "site": "bag.admin.ch",
  "publisher": "BAG",
  "lang": "fr",
  "updated_at": "2025-11-27T08:43:51.217000Z",
  "text": "# Assurance-maladie : Primes et participation aux coûts\n\nL’assureur fixe le montant des primes à payer par ses assurés. Il prélève en principe des primes égales auprès de ses assurés. Les assurés participent aux coûts des prestations dont ils bénéficient. Leur participation comprend une franchise, u …(trimmed for this doc)",
  "truncated": true,
  "sections": [
    "Assurance-maladie : Primes et participation aux coûts",
    "Assurance-maladie : Primes et participation aux coûts > Primes",
    "Assurance-maladie : Primes et participation aux coûts > Participation aux coûts",
    "Assurance-maladie : Primes et participation aux coûts > FAQ participation aux coûts",
    "…"
  ],
  "kind": "page",
  "content_type": "content-page",
  "published_at": "2025-02-21T09:51:26Z",
  "translation_group": "gdMX-OD8nOt4",
  "translations": {
    "de": "https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung",
    "en": "https://www.bag.admin.ch/en/health-insurance-premiums-and-co-payment",
    "fr": "https://www.bag.admin.ch/fr/assurance-maladie-primes-et-participation-aux-couts",
    "it": "https://www.bag.admin.ch/it/assicurazione-malattie-premi-e-partecipazione-ai-costi"
  },
  "section": null
}
```

Errors: `404` unknown `content_id` (`title: "Not found"`) or section (`title: "Section not found"`), `422` bad
`lang` / `max_chars`.

---

## GET /v1/tools

The two tools in the OpenAI `tools=[...]` format (a JSON **list**), ready to pass to the LLM (Apertus via an
OpenAI-compatible API). Mapping: `search` → `POST /v1/search` (the arguments are the request body),
`read_document` → `GET /v1/documents/{content_id}` (the other arguments are query parameters).
`KnowledgeClient.call_tool(name, arguments)` does this dispatch.

```json
[
  {
    "type": "function",
    "function": {
      "name": "search",
      "description": "Search the official knowledge base for Swiss basic health insurance (KVG/LAMal): the pages of the Federal Office of Public Health (BAG/OFSP/UFSP, bag.admin.ch) and of the insurer CSS (css.ch). Returns short, citable passages with their title, section, URL and publisher.\n\nWhen to call: before answering ANY question about health insurance facts (deductible/Franchise, co-payment/Selbstbehalt, premiums, premium subsidies, what basic insurance covers, insurance models, switching insurer, accidents, abroad, CSS products and services). Do not answer such facts from memory. Not needed for greetings, small talk or when you only ask the user a clarifying question.\n\nHow to write `query`:\n- Short and keyword-rich, one topic per call: \"Franchise Selbstbehalt Unterschied\", \"Physiotherapie Grundversicherung Kostenübernahme\", \"Franchise wechseln Frist\".\n- Standard German works best (most passages are German); French, Italian and English queries also work. Keep domain words (Franchise, Selbstbehalt, Prämienverbilligung, LAMal…) and exact references (\"Art. 64a KVG\", \"CHF 2500\") as they are.\n- Two topics in one question = two calls. Rephrase and call again if the passages do not answer the question.\n- Never put personal data (names, insurance numbers, addresses) in the query.\n\nResults: `results[]` best first, each with `text` (Markdown), `title`, `section`, `url_in_lang` (the page in the answer language: cite this URL), `publisher` (BAG = official federal information, CSS = the insurer's own pages), `content_id` and `id`. An empty list means nothing relevant was found: say you do not know and point to bag.admin.ch or the CSS customer service; never invent. To read more of a page, call `read_document` with its `content_id` (and `section`).",
      "parameters": {
        "type": "object",
        "properties": {
          "query": {
            "type": "string",
            "minLength": 1,
            "maxLength": 500,
            "description": "Short, keyword-rich search phrase for ONE topic, preferably Standard German, e.g. 'Franchise wechseln Frist' or 'Art. 64a KVG'."
          },
          "lang": {
            "type": "string",
            "enum": [
              "de",
              "fr",
              "it",
              "en"
            ],
            "description": "Language your answer will be written in (results in it are preferred and url_in_lang points to that translation)."
          },
          "top_k": {
            "type": "integer",
            "minimum": 1,
            "maximum": 15,
            "default": 5,
            "description": "Number of passages (5 is usually right; up to 8 for broad questions)."
          },
          "sites": {
            "type": "array",
            "items": {
              "type": "string",
              "enum": [
                "css.ch",
                "bag.admin.ch"
              ]
            },
            "description": "Only these sources. Omit for both. Use ['css.ch'] for CSS products, services and contact; ['bag.admin.ch'] for the legal rules."
          }
        },
        "required": [
          "query"
        ],
        "additionalProperties": false
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "read_document",
      "description": "Read more of one page found by `search`: the whole page or one section of it, as Markdown, in the answer language when a translation exists. Use it when a passage is cut off, refers to a table or list you need, or you need the surrounding rules (conditions, exceptions, amounts). Pass the `content_id` of a search result, optionally its `section` (the heading path, e.g. \"Kostenbeteiligung > Franchise\"). The response lists the page's `sections` so you can read another one. Cite the returned `url`.",
      "parameters": {
        "type": "object",
        "properties": {
          "content_id": {
            "type": "string",
            "description": "The content_id of a search result, e.g. 'page:ld_10585'."
          },
          "section": {
            "type": "string",
            "description": "Optional heading path to read only that part, as given in a result's `section` or the document's `sections`."
          },
          "lang": {
            "type": "string",
            "enum": [
              "de",
              "fr",
              "it",
              "en"
            ],
            "description": "Read the page's translation in this language if it exists."
          },
          "max_chars": {
            "type": "integer",
            "minimum": 500,
            "maximum": 20000,
            "default": 6000,
            "description": "Maximum characters of text to return."
          }
        },
        "required": [
          "content_id"
        ],
        "additionalProperties": false
      }
    }
  }
]
```

---

## GET /health

```json
{"status": "ok", "postgres": true, "qdrant": true, "embedder": "Xenova/multilingual-e5-large-q8",
 "reranker": null, "version": "0.1.0"}
```

`status` is `"ok"` when Postgres, Qdrant and the embedding model are all up, else `"degraded"` (HTTP 200 either
way; search still answers keyword-only without Qdrant, and answers 503 without Postgres).

---

## Errors

Every error is an [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) `application/problem+json` body:

```json
{"type": "about:blank", "title": "Invalid request", "status": 422,
 "detail": "body.top_k: Input should be less than or equal to 15", "instance": "/v1/search",
 "errors": [{"loc": ["body", "top_k"], "msg": "Input should be less than or equal to 15", "type": "less_than_equal"}]}
```

| Status | When |
|---|---|
| 401 | `KNOWLEDGE_API_KEY` is set on the server and `X-API-Key` is missing or wrong |
| 404 | Unknown `content_id` or `section` |
| 422 | Invalid input (`errors[]` lists each field) |
| 503 | The corpus database is unreachable (`title: "Knowledge store unavailable"`): retry later |
| 500 | Unexpected error (`detail` is the exception class only) |

Degradations that are **not** errors (the search still answers, see `warnings`): Qdrant down or not configured,
embedding model not loaded → keyword only; reranker missing; one retriever timed out.

---

## Using it as an LLM tool

### Loop

1. Get the schemas once at startup: `tools = GET /v1/tools`.
2. Give them to the model with the user question (and the answer language).
3. When the model calls `search` / `read_document`, execute it (`KnowledgeClient.call_tool`) and return the JSON as
   the tool result. Pass the conversation's already-seen passage ids as `exclude_ids` on follow-up searches if you
   want only new material.
4. The model answers from the passages only and cites `url_in_lang`.

### Guidance to put in the system prompt (or rely on the tool descriptions)

- Call `search` before stating any health-insurance fact (amounts, rules, deadlines, what is covered). Not for small
  talk or for a clarifying question.
- **Query phrasing**: short, keyword-rich, one topic per call, Standard German preferred: `"Franchise wechseln
  Frist"`, `"Physiotherapie Grundversicherung Kostenübernahme"`, `"Prämienverbilligung Anspruch Kanton"`. Keep
  domain words and exact references (`"Art. 64a KVG"`, `"CHF 2500"`) as they are. French / Italian / English
  queries also work.
- Two topics = two calls. If the passages do not answer, rephrase once (other words, German) before giving up.
- `results: []` means the knowledge base has nothing: say so, point to bag.admin.ch or CSS customer service; never
  invent.
- `publisher: "BAG"` is the official federal rule; `"CSS"` is the insurer's own information (products, services,
  contact). Prefer BAG for legal rules, CSS for "how do I do this at CSS".
- Use `read_document(content_id, section, lang)` when a passage is cut (` …`), mentions a table/list you need, or
  the answer needs the surrounding conditions.
- Never put personal data (names, insured numbers, addresses) in a query.

### Tool call example

```json
{"name": "search", "arguments": {"query": "Franchise wechseln Frist", "lang": "fr"}}
```
→ `POST /v1/search {"query": "Franchise wechseln Frist", "lang": "fr"}` → the search response above as tool result.

```json
{"name": "read_document", "arguments": {"content_id": "page:ld_5565", "section": "Franchise", "lang": "fr"}}
```
→ `GET /v1/documents/page:ld_5565?section=Franchise&lang=fr`.
