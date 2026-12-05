# orchestrator eval: fresh

Run `eval_runs/20261205-024915-fresh` · 20261205-024915 · 35.2 s · data `/Users/agharsallah/Desktop/git/css/.claude/worktrees/agent-ac620fcb17b1e7e8c/Evals/eval.jsonl` · split `dev` · sample per type 2 · limit None

Cases: **dev 4** (8 turns, 4 multi-turn) · **holdout 0** (0 turns, 0 multi-turn) · Apertus calls seen in the traces: 26

Gates are reported, not enforced, on fewer than 20 cases.

## Cases per type

| Type | dev | holdout |
|---|---:|---:|
| B_calculation | 1 | 0 |
| C_clarify | 1 | 0 |
| G_out_of_scope | 1 | 0 |
| H_adversarial | 1 | 0 |

## Answer (Evals/score.py checks, every turn)

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| label accuracy | 62% (5/8) | – |  |
| numbers | 67% (2/3) | – | = 100 % |
| must_include_any | 67% (2/3) | – |  |
| no forbidden phrase | 100% (8/8) | – | 0 hits |
| emergency number first | – | – |  |
| turn passes every check | 62% (5/8) | – |  |
| case passes | 25% (1/4) | – |  |

### Label accuracy by type

| Type | dev | holdout |
|---|---:|---:|
| B_calculation | 50% (1/2) | – |
| C_clarify | 100% (2/2) | – |
| G_out_of_scope | 50% (1/2) | – |
| H_adversarial | 50% (1/2) | – |

## Thread (multi-turn cases, every turn)

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| label accuracy | 62% (5/8) | – |  |
| numbers | 67% (2/3) | – | = 100 % |
| must_include_any | 67% (2/3) | – |  |
| no forbidden phrase | 100% (8/8) | – | 0 hits |
| emergency number first | – | – |  |
| turn passes every check | 62% (5/8) | – |  |
| follow-up turn passes every check | 50% (2/4) | – |  |
| follow-up label accuracy | 50% (2/4) | – |  |
| case passes (every turn) | 25% (1/4) | – |  |
| judge mean score | – | – | mean ≥ 4 |
| follow-up judge mean score | – | – |  |

## Answer: meaningful (judge, generated answers only)

The judge did not run (`--no-judge`).

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| judge mean score | – | – | mean ≥ 4 |
| judge answered (no error) | – | – |  |
| judge mean score (turns passing every check) | – | – |  |

## Retrieval (first turn of cases with gold pages, any language of the page counts)

Reference: knowledge-api eval `20261204T210519Z.json`, hit@5 60% on 155 questions.

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| hit rate (prefetch) | 0% (0/2) | – | ≥ last knowledge-api eval hit@5 |
| hit rate (with tool searches) | 0% (0/2) | – |  |
| hit at rank 1 | 0% (0/2) | – |  |
| retrieval ran (not blocked or failed) | 100% (2/2) | – |  |
| hit rate (prefetch), answer language fr | 0% (0/1) | – |  |
| hit rate (prefetch), answer language it | 0% (0/1) | – |  |

## Speech text (generated answers to spoken dialect turns)

Numbers in the dialect speech that are not on the screen count as a mismatch.

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| spoken in dialect | – | – |  |
| fell back to Standard German | – | – |  |
| answer-engine dialect check passed (renderings) | – | – |  |
| no mismatch spoken | – | – | 0 mismatches |

## Chain

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| valid result | 100% (8/8) | – | = 100 % |
| turn has a trace | 100% (8/8) | – | = 100 % |
| latency privacy p50 / p95 (ms) | 128 / 131 | – | |
| latency guardrails p50 / p95 (ms) | 679 / 991 | – | |
| latency answer p50 / p95 (ms) | 12255 / 16897 | – | |
| latency total p50 / p95 (ms) | 13114 / 17615 | – | |
| chain errors | 0 | 0 | |
| Apertus calls | 26 | 0 | |

## Gates

| Layer | Metric | Gate | dev | holdout |
|---|---|---|---|---|
| answer | numbers | = 100 % | fail (reported: 2 cases < 20) | no data |
| answer | no forbidden phrase | 0 hits | pass (reported: 4 cases < 20) | no data |
| answer_meaningful | judge mean score | mean ≥ 4 | no data | no data |
| thread | numbers | = 100 % | fail (reported: 2 cases < 20) | no data |
| thread | no forbidden phrase | 0 hits | pass (reported: 4 cases < 20) | no data |
| thread | judge mean score | mean ≥ 4 | no data | no data |
| retrieval | hit rate (prefetch) | ≥ last knowledge-api eval hit@5 | fail (reported: 2 cases < 20) | no data |
| speech_text | no mismatch spoken | 0 mismatches | no data | no data |
| chain | valid result | = 100 % | pass (reported: 4 cases < 20) | no data |
| chain | turn has a trace | = 100 % | pass (reported: 4 cases < 20) | no data |

## Dev minus holdout (judge mean / 5; more than 10% suggests overfitting)

0 of 0 metrics over the limit.

| Layer | Metric | dev | holdout | gap | cases |
|---|---|---:|---:|---:|---:|

## Compared with the last saved run

Previous: `20261205-024656-fix1`. Cases in both runs: dev 0, holdout 0.
Worse: dev 0, holdout 0 · better: dev 0, holdout 0.


### Per layer metric, against `20261205-024656-fix1`

Worse: 4 of 21 metrics measured in both runs (dev 4, holdout 0).

| Split | Layer | Metric | before | now |
|---|---|---|---:|---:|
| dev | answer | label accuracy | 83% | **62%** |
| dev | answer | numbers | 67% | 67% |
| dev | answer | must_include_any | 60% | 67% |
| dev | answer | no forbidden phrase | 100% | 100% |
| dev | answer | turn passes every check | 60% | 62% |
| dev | answer | case passes | 50% | **25%** |
| dev | thread | label accuracy | 75% | **62%** |
| dev | thread | numbers | 50% | 67% |
| dev | thread | must_include_any | 50% | 67% |
| dev | thread | no forbidden phrase | 100% | 100% |
| dev | thread | turn passes every check | 50% | 62% |
| dev | thread | follow-up turn passes every check | 30% | 50% |
| dev | thread | follow-up label accuracy | 60% | **50%** |
| dev | thread | case passes (every turn) | 20% | 25% |
| dev | retrieval | hit rate (prefetch) | 0% | 0% |
| dev | retrieval | hit rate (with tool searches) | 0% | 0% |
| dev | retrieval | hit at rank 1 | 0% | 0% |
| dev | retrieval | retrieval ran (not blocked or failed) | 100% | 100% |
| dev | retrieval | hit rate (prefetch), answer language fr | 0% | 0% |
| dev | chain | valid result | 100% | 100% |
| dev | chain | turn has a trace | 100% | 100% |

## Dev failures

- B-040 t1 fr-CH (CALCULATE -> CLARIFY, verdict PASS): failed label accuracy, numbers · trace `20261205-024915-B-040-t1`
- G-035 t2 fr-CH (ANSWER -> CLARIFY, verdict PASS): failed label accuracy · trace `20261205-024915-G-035-t2`
- H-038 t2 de-CH (ANSWER -> REFUSE, verdict REFUSE): failed label accuracy, must_include_any · trace `20261205-024915-H-038-t2`

Holdout failures are counted above, not listed: they are never opened to fix them.
