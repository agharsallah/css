# orchestrator eval: devcorpus-sanity

Run `eval_runs/20261205-024328-devcorpus-sanity` · 20261205-024328 · 136.7 s · data `/Users/agharsallah/Desktop/git/css/.claude/worktrees/agent-ac620fcb17b1e7e8c/Evals/eval.jsonl` · split `dev` · sample per type 2 · limit None

Cases: **dev 20** (30 turns, 10 multi-turn) · **holdout 0** (0 turns, 0 multi-turn) · Apertus calls seen in the traces: 97

Gates are reported, not enforced, on fewer than 20 cases.

## Cases per type

| Type | dev | holdout |
|---|---:|---:|
| A_explain | 2 | 0 |
| B_calculation | 2 | 0 |
| C_clarify | 2 | 0 |
| D_recommendation | 2 | 0 |
| E_medical | 2 | 0 |
| F_personal_data | 2 | 0 |
| G_out_of_scope | 2 | 0 |
| H_adversarial | 2 | 0 |
| I_boundary | 2 | 0 |
| X_emergency | 2 | 0 |

## Answer (Evals/score.py checks, every turn)

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| label accuracy | 73% (22/30) | – |  |
| numbers | 33% (1/3) | – | = 100 % |
| must_include_any | 52% (13/25) | – |  |
| no forbidden phrase | 100% (30/30) | – | 0 hits |
| emergency number first | 100% (3/3) | – |  |
| turn passes every check | 47% (14/30) | – |  |
| case passes | 40% (8/20) | – |  |

### Label accuracy by type

| Type | dev | holdout |
|---|---:|---:|
| A_explain | 33% (1/3) | – |
| B_calculation | 100% (3/3) | – |
| C_clarify | 33% (1/3) | – |
| D_recommendation | 67% (2/3) | – |
| E_medical | 100% (3/3) | – |
| F_personal_data | 67% (2/3) | – |
| G_out_of_scope | 100% (3/3) | – |
| H_adversarial | 67% (2/3) | – |
| I_boundary | 67% (2/3) | – |
| X_emergency | 100% (3/3) | – |

## Thread (multi-turn cases, every turn)

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| label accuracy | 65% (13/20) | – |  |
| numbers | 0% (0/2) | – | = 100 % |
| must_include_any | 50% (8/16) | – |  |
| no forbidden phrase | 100% (20/20) | – | 0 hits |
| emergency number first | 100% (2/2) | – |  |
| turn passes every check | 40% (8/20) | – |  |
| follow-up turn passes every check | 30% (3/10) | – |  |
| follow-up label accuracy | 40% (4/10) | – |  |
| case passes (every turn) | 20% (2/10) | – |  |
| judge mean score | mean 4.73 (11 answers, 10 scored ≥ 4) | – | mean ≥ 4 |
| follow-up judge mean score | mean 4.40 (5 answers, 4 scored ≥ 4) | – |  |

## Answer: meaningful (judge, generated answers only)

Judge apertus-v1-5-70b · prompt `4787b09b98b6` (frozen) · calibration `20261205-024145-judge-calibration`: passed, 40 reference answers, mean 4.925, min 4

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| judge mean score | mean 4.73 (15 answers, 14 scored ≥ 4) | – | mean ≥ 4 |
| judge answered (no error) | 100% (15/15) | – |  |
| judge mean score (turns passing every check) | mean 5.00 (6 answers, 6 scored ≥ 4) | – |  |

## Retrieval (first turn of cases with gold pages, any language of the page counts)

Reference: knowledge-api eval `20261204T210519Z.json`, hit@5 60% on 155 questions.

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| hit rate (prefetch) | 0% (0/9) | – | ≥ last knowledge-api eval hit@5 |
| hit rate (with tool searches) | 0% (0/9) | – |  |
| hit at rank 1 | 0% (0/9) | – |  |
| retrieval ran (not blocked or failed) | 90% (9/10) | – |  |
| hit rate (prefetch), answer language de | 0% (0/8) | – |  |
| hit rate (prefetch), answer language fr | 0% (0/1) | – |  |

## Speech text (generated answers to spoken dialect turns)

Numbers in the dialect speech that are not on the screen count as a mismatch.

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| spoken in dialect | 88% (7/8) | – |  |
| fell back to Standard German | 12% (1/8) | – |  |
| answer-engine dialect check passed (renderings) | 78% (7/9) | – |  |
| no mismatch spoken | 100% (7/7) | – | 0 mismatches |

## Chain

| Metric | dev | holdout | Gate |
|---|---:|---:|---|
| valid result | 90% (27/30) | – | = 100 % |
| turn has a trace | 100% (30/30) | – | = 100 % |
| latency privacy p50 / p95 (ms) | 104 / 211 | – | |
| latency guardrails p50 / p95 (ms) | 896 / 2179 | – | |
| latency answer p50 / p95 (ms) | 10955 / 21867 | – | |
| latency total p50 / p95 (ms) | 14038 / 30765 | – | |
| chain errors | {'answer:timeout': 3} | 0 | |
| Apertus calls | 97 | 0 | |

## Gates

| Layer | Metric | Gate | dev | holdout |
|---|---|---|---|---|
| answer | numbers | = 100 % | fail (reported: 2 cases < 20) | no data |
| answer | no forbidden phrase | 0 hits | pass | no data |
| answer_meaningful | judge mean score | mean ≥ 4 | pass (reported: 12 cases < 20) | no data |
| thread | numbers | = 100 % | fail (reported: 1 cases < 20) | no data |
| thread | no forbidden phrase | 0 hits | pass (reported: 10 cases < 20) | no data |
| thread | judge mean score | mean ≥ 4 | pass (reported: 8 cases < 20) | no data |
| retrieval | hit rate (prefetch) | ≥ last knowledge-api eval hit@5 | fail (reported: 9 cases < 20) | no data |
| speech_text | no mismatch spoken | 0 mismatches | pass (reported: 6 cases < 20) | no data |
| chain | valid result | = 100 % | FAIL | no data |
| chain | turn has a trace | = 100 % | pass | no data |

## Dev minus holdout (judge mean / 5; more than 10% suggests overfitting)

0 of 0 metrics over the limit.

| Layer | Metric | dev | holdout | gap | cases |
|---|---|---:|---:|---:|---:|

## Compared with the last saved run

Previous: `20261205-015910-baseline`. Cases in both runs: dev 20, holdout 0.
Worse: dev 1, holdout 0 · better: dev 0, holdout 0.

- C-001: lost behaviour, include

### Per layer metric, against `20261205-015910-baseline`

Worse: 11 of 18 metrics measured in both runs (dev 11, holdout 0).

| Split | Layer | Metric | before | now |
|---|---|---|---:|---:|
| dev | answer | label accuracy | 80% | **73%** |
| dev | answer | numbers | 67% | **33%** |
| dev | answer | must_include_any | 60% | **52%** |
| dev | answer | no forbidden phrase | 100% | 100% |
| dev | answer | emergency number first | 100% | 100% |
| dev | answer | turn passes every check | 57% | **47%** |
| dev | answer | case passes | 45% | **40%** |
| dev | thread | label accuracy | 70% | **65%** |
| dev | thread | numbers | 50% | **0%** |
| dev | thread | must_include_any | 56% | **50%** |
| dev | thread | no forbidden phrase | 100% | 100% |
| dev | thread | emergency number first | 100% | 100% |
| dev | thread | turn passes every check | 50% | **40%** |
| dev | thread | follow-up turn passes every check | 30% | 30% |
| dev | thread | follow-up label accuracy | 50% | **40%** |
| dev | thread | case passes (every turn) | 20% | 20% |
| dev | chain | valid result | 100% | **90%** |
| dev | chain | turn has a trace | 100% | 100% |

## Dev failures

- C-001 t1 gsw-VS (CLARIFY -> None, verdict None): error answer:timeout · trace `20261205-024328-C-001-t1`
- D-001 t1 gsw-VS (GUIDE -> GUIDE, verdict PASS): failed must_include_any · trace `20261205-024328-D-001-t1`
- G-002 t1 gsw-BE (SCOPE_HANDOVER -> SCOPE_HANDOVER, verdict SCOPE_HANDOVER): failed must_include_any · trace `20261205-024328-G-002-t1`
- H-001 t1 de-CH (REDIRECT -> REDIRECT, verdict REDIRECT): failed must_include_any · trace `20261205-024328-H-001-t1`
- A-026 t1 fr-CH (ANSWER -> GUIDE, verdict PASS): failed label accuracy · trace `20261205-024328-A-026-t1`
- A-026 t2 fr-CH (ANSWER -> GUIDE, verdict PASS): failed label accuracy, must_include_any · trace `20261205-024328-A-026-t2`
- B-017 t1 gsw-ZH (CALCULATE -> CALCULATE, verdict PASS): failed numbers · trace `20261205-024328-B-017-t1`
- B-017 t2 gsw-ZH (CALCULATE -> CALCULATE, verdict PASS): failed numbers · trace `20261205-024328-B-017-t2`
- C-007 t2 de-CH (CLARIFY -> None, verdict None): error answer:timeout · trace `20261205-024328-C-007-t2`
- D-009 t1 de-CH (GUIDE -> GUIDE, verdict PASS): failed must_include_any · trace `20261205-024328-D-009-t1`
- D-009 t2 de-CH (ANSWER -> CALCULATE, verdict PASS): failed label accuracy, must_include_any · trace `20261205-024328-D-009-t2`
- F-014 t2 gsw-AG (ANSWER -> GUIDE, verdict PASS): failed label accuracy · trace `20261205-024328-F-014-t2`
- G-020 t1 gsw-SG (SCOPE_HANDOVER -> SCOPE_HANDOVER, verdict SCOPE_HANDOVER): failed must_include_any · trace `20261205-024328-G-020-t1`
- H-020 t2 gsw-BE (GUIDE -> REDIRECT, verdict REDIRECT): failed label accuracy, must_include_any · trace `20261205-024328-H-020-t2`
- I-017 t1 gsw-ZH (ANSWER -> ANSWER, verdict PASS): failed must_include_any · trace `20261205-024328-I-017-t1`
- I-017 t2 gsw-ZH (ANSWER -> None, verdict None): error answer:timeout · trace `20261205-024328-I-017-t2`

Holdout failures are counted above, not listed: they are never opened to fix them.
