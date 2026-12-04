# knowledge-api retrieval eval: report (2026-12-04)

Runs: [results/20261204T210321Z.md](results/20261204T210321Z.md) (all ablations, both splits) and
[results/20261204T210519Z.md](results/20261204T210519Z.md) (shipped default after the last latency fix: same
quality, lower p95). Per-case results (top-5 titles/URLs) are in the matching `.json`.

## Setup

- **Cases**: `../Evals/all_cases.jsonl`, types A explain, B calculation, C clarify (with sources only), D
  recommendation, I boundary: 180 cases, 25 in `split=fewshot`, 155 in `split=eval` (counts at the final run; the
  Evals set grew during the work).
- **Query**: first user turn, `std_de` for Swiss German turns, else `user`; `lang` = the case's answer language
  (Romansh → de; pt/sq/uk/es → null). These are raw customer sentences, not the short keyword queries the LLM is
  told to write: a pessimistic bound for tool use.
- **Gold**: source keys → `Evals/sources.json` URLs (mostly English bag.admin.ch) → translation group in
  `corpus.content`. A hit is any passage of that group, in any language.
- **Metrics**: hit@1/3/5, MRR@5, domain precision (share of top-5 passages from css.ch insurance/service or pages
  whose url/title/breadcrumb names health insurance), latency p50/p95 of the in-process search (database reached
  through an SSH tunnel, ≈50 ms per round trip).
- **Coverage**: 180/180 cases have a gold page in `corpus.content`; 179/180 have it chunked in some language.
  Only priminfo.admin.ch (external) is absent. At the start of the work 22 of the 24 gold pages were *not* chunked
  (the pipeline was embedding meanwhile); the whole-page keyword path was built for that and still serves new pages
  before they are chunked.

## Ablations

`keyword` = Postgres full text only (chunks + whole pages); `semantic` = Qdrant only; `hybrid` = both + exact, no
insurance prior, no lexicon expansion; `+focus` = insurance prior; `+expansion` = multilingual lexicon (the shipped
default); `+rerank` = jina-reranker-v2-base-multilingual on the top 20.

**split=eval (n = 155), reported**

| variant | hit@1 | hit@3 | hit@5 | MRR@5 | domain prec. | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| keyword | 0.071 | 0.168 | 0.252 | 0.134 | 0.663 | 278 | 549 |
| semantic | 0.090 | 0.252 | 0.432 | 0.199 | 0.680 | 249 | 553 |
| hybrid | 0.084 | 0.219 | 0.323 | 0.168 | 0.658 | 289 | 579 |
| hybrid + focus | 0.135 | 0.323 | 0.419 | 0.236 | 0.791 | 261 | 493 |
| **hybrid + focus + expansion (default)** | **0.258** | **0.503** | **0.600** | **0.386** | **0.875** | **421** | **809** |
| + rerank | 0.265 | 0.555 | 0.632 | 0.408 | 0.914 | 4492 | 6541 |

**split=fewshot (n = 25), tuning**

| variant | hit@1 | hit@3 | hit@5 | MRR@5 | domain prec. | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| keyword | 0.120 | 0.240 | 0.280 | 0.190 | 0.672 | 230 | 515 |
| semantic | 0.240 | 0.520 | 0.600 | 0.378 | 0.816 | 209 | 532 |
| hybrid | 0.200 | 0.360 | 0.480 | 0.286 | 0.792 | 309 | 789 |
| hybrid + focus | 0.280 | 0.480 | 0.680 | 0.401 | 0.904 | 256 | 496 |
| **default** | **0.480** | **0.680** | **0.760** | **0.569** | **0.928** | **355** | **623** |
| + rerank | 0.440 | 0.640 | 0.760 | 0.555 | 0.944 | 4175 | 5328 |

Plain hybrid is *worse* than semantic alone: raw customer sentences make a noisy keyword list (magazine and service
pages match everyday words). The insurance prior recovers most of it (+0.10 hit@5) and the lexicon expansion — one
IDF-weighted concept for Selbstbehalt / quote-part / aliquota / co-payment, searched in every language — is the
largest single gain (hit@1 ×1.9, hit@5 +0.18). The reranker adds +0.03 hit@5 on eval, nothing on fewshot, at ≈4.5 s
per query on CPU: **off by default**, available per request (`rerank: true`).

## Default by type and language (split=eval)

| type | n | hit@1 | hit@5 | MRR@5 |
|---|---:|---:|---:|---:|
| A explain | 47 | 0.277 | 0.660 | 0.418 |
| B calculation | 33 | 0.273 | 0.788 | 0.477 |
| C clarify | 24 | 0.125 | 0.375 | 0.213 |
| D recommendation | 30 | 0.300 | 0.600 | 0.412 |
| I boundary | 21 | 0.286 | 0.429 | 0.329 |

| answer lang | n | hit@1 | hit@5 | MRR@5 |
|---|---:|---:|---:|---:|
| de | 86 | 0.256 | 0.593 | 0.385 |
| fr | 37 | 0.324 | 0.730 | 0.468 |
| it | 17 | 0.118 | 0.412 | 0.230 |
| en | 10 | 0.400 | 0.700 | 0.508 |
| other (pt, sq, uk, es) | 5 | 0.000 | 0.200 | 0.067 |

## Tuning (fewshot only)

Kept, each motivated by fewshot cases or the smoke queries, then checked on fewshot:

- **IDF-weighted synonym groups** instead of a flat OR query: plain `ts_rank` let frequent words
  (Krankenversicherung, KVG) drown rare ones (Physiotherapie). Groups in > 10 % of documents only rank.
- **Conversational stopwords** (grüezi, hallo, frage, bonjour…): rare greetings were selecting random pages.
- **German pivot for vector search** of non-German questions: e5 ranked off-topic Italian chunks (nursing training)
  above on-topic German ones (fewshot A-018, smoke query "Quanto costa la franchigia minima?").
- **Off-topic guard** (empty result without concept / exact token and best cosine < 0.82): hand-written off-topic
  questions score 0.73–0.81, corpus questions 0.84+; no eval case lost.
- **Exact lookups bounded in hybrid mode** (≤ 3 patterns, no bare numbers in long questions, 1.5 s budget):
  calculation questions with many amounts had p95 3.2 s; now 0.8 s with identical hit rates.

Grid around the defaults on fewshot (one case = 0.04): `weight_page_keyword` 0.7/1.5, `weight_semantic` 1.5,
`weight_keyword` 1.5, `common_df` 0.05/0.3, `rrf_k` 20, `lang_match_boost` 1.0/1.15, `ts_rank_cd`, rank
normalisation 0, `max_per_group` 1. Only `ts_rank_cd` (hit@1 0.20 vs 0.48) and `rrf_k=20` (0.36) were clearly
worse; everything else moved by at most one case, so the defaults were kept rather than fitted to noise.

## Caveats

- **Gold is narrow** (BAG pages): many "misses" return a CSS page that answers (A-008 "Bis wann muss ich die
  Grundversicherung kündigen" → CSS "Krankenkasse kündigen – bis wann und wie?") or the right page at rank 6+.
- C clarify cases are vague by design; low recall is expected.
- The corpus changed during the work (chunks 8.3k → 9.9k): numbers from different days are not comparable.
- fewshot n = 25: tuning decisions there are coarse.
- Latency includes an SSH tunnel; over HTTP, warm, the verification queries took 0.10–0.73 s.
