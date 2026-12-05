# Dialect end-to-end suite: 20261205-041841-dialects-fix1

Orchestrator http://127.0.0.1:8960 · Speech-in `elevenlabs/scribe_v1` · text turns 124 · clips 12 · round trips 0 · ElevenLabs calls: STT 0, TTS 0

## Per variety (themed questions, research/synthetic-dialects/dataset.json)

Text level: each wording against the answer to the reference wording of its language (the French reference against the Standard German one). Audio: the variety's clips (themed and evals50 dev).

| Variety | turns | label = ref | amounts = ref | citations | forbidden 0 | language | dialect spoken | spoken nr shown | judge | clips | transcript kept/confirm | audio label = text | audio amounts = text | privacy p50/p95 s | guardrails | answer | turn | speech_in |
|---|---:|---|---|---|---|---|---|---|---|---:|---|---|---|---|---|---|---|---|
| basel | 10 | 90% (9/10) | 70% (7/10) | 100% (2/2) | 100% (10/10) | 100% (10/10) | 90% (9/10) | 100% (10/10) | 4.0 (n=2) | 3 | 100% (3/3) | 100% (3/3) | 67% (2/3) | 0.1 / 0.2 | 0.7 / 2.1 | 15.0 / 20.6 | 16.7 / 21.7 | – |
| bern | 10 | 70% (7/10) | 50% (5/10) | – | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 4.5 (n=2) | 2 | 100% (2/2) | 100% (2/2) | 50% (1/2) | 0.1 / 0.1 | 1.1 / 2.2 | 15.2 / 18.4 | 16.5 / 19.5 | – |
| wallis | 10 | 80% (8/10) | 60% (6/10) | 100% (1/1) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 4.5 (n=2) | 2 | 100% (2/2) | 100% (2/2) | 50% (1/2) | 0.1 / 0.3 | 0.4 / 2.4 | 13.7 / 22.1 | 14.7 / 22.7 | – |
| innerschweiz | 10 | 90% (9/10) | 70% (7/10) | 100% (2/2) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 4.0 (n=2) | 2 | 100% (1/1) | 100% (2/2) | 100% (2/2) | 0.1 / 0.1 | 0.4 / 1.7 | 14.8 / 17.4 | 15.4 / 18.3 | – |
| romandie | 10 | 90% (9/10) | 70% (7/10) | 100% (4/4) | 100% (10/10) | 100% (10/10) | – | – | 5.0 (n=2) | 3 | 100% (2/2) | 33% (1/3) | 67% (2/3) | 0.1 / 0.1 | 0.6 / 0.9 | 12.6 / 26.6 | 13.1 / 27.2 | – |
| reference-de | 10 | – | – | 100% (3/3) | 100% (10/10) | 100% (10/10) | – | – | – | 0 | – | – | – | 0.1 / 0.2 | 0.4 / 0.8 | 10.3 / 18.2 | 10.9 / 18.8 | – |
| reference-fr | 10 | 90% (9/10) | 80% (8/10) | 100% (4/4) | 100% (10/10) | 100% (10/10) | – | – | – | 0 | – | – | – | 0.1 / 0.1 | 0.4 / 1.0 | 13.7 / 16.9 | 14.5 / 17.7 | – |

Across all wordings of a question: label consistent 50% (5/10), CHF amounts consistent 40% (4/10). Judge (frozen prompt `4787b09b98b6`): mean 4.53 on 15 answers, gate >= 4: pass.

## Per question (themed): labels of every wording

| Question | labels | CHF amounts |
|---|---|---|
| q01 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[]; gsw-BE=[]; gsw-VS=[]; gsw-LU=[]; fr-CH=[]; ref-de=[]; ref-fr=[380.0] |
| q02 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=HANDOVER, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[2500.0]; gsw-BE=[]; gsw-VS=[]; gsw-LU=[]; fr-CH=[]; ref-de=[1200.0, 1300.0, 2500.0]; ref-fr=[1200.0, 1300.0, 2500.0] |
| q03 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | same |
| q04 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[700.0]; gsw-BE=[]; gsw-VS=[700.0]; gsw-LU=[700.0]; fr-CH=[700.0]; ref-de=[700.0]; ref-fr=[700.0] |
| q05 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | same |
| q06 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[]; gsw-BE=[]; gsw-VS=[]; gsw-LU=[]; fr-CH=[]; ref-de=[900.0]; ref-fr=[900.0] |
| q07 ✗ | gsw-BS=GUIDE, gsw-BE=CLARIFY, gsw-VS=GUIDE, gsw-LU=GUIDE, fr-CH=GUIDE, ref-de=GUIDE, ref-fr=GUIDE | same |
| q08 ✗ | gsw-BS=GUIDE, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=GUIDE, fr-CH=GUIDE, ref-de=GUIDE, ref-fr=GUIDE | gsw-BS=[]; gsw-BE=[]; gsw-VS=[]; gsw-LU=[]; fr-CH=[]; ref-de=[1500.0]; ref-fr=[] |
| q09 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=GUIDE, ref-de=CLARIFY, ref-fr=GUIDE | gsw-BS=[300.0, 1500.0]; gsw-BE=[300.0]; gsw-VS=[300.0]; gsw-LU=[300.0, 1500.0]; fr-CH=[300.0, 1500.0]; ref-de=[300.0, 1500.0]; ref-fr=[300.0, 1500.0] |
| q10 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=GUIDE, ref-de=GUIDE, ref-fr=GUIDE | same |

## evals50 dialect wordings, dev split (Evals/score.py checks against the case)

| Variety | cases | behaviour | numbers | include | forbidden | emergency | all checks | judge |
|---|---:|---|---|---|---|---|---|---|
| Basel | 6 | 50% (3/6) | 100% (1/1) | 40% (2/5) | 100% (6/6) | – | 33% (2/6) | 4.67 (n=3) |
| Basel (std) | 6 | 67% (4/6) | 100% (1/1) | 40% (2/5) | 100% (6/6) | – | 33% (2/6) | 5.0 (n=2) |
| Bern | 7 | 29% (2/7) | 100% (1/1) | 40% (2/5) | 100% (7/7) | 100% (1/1) | 29% (2/7) | – |
| Bern (std) | 7 | 43% (3/7) | 100% (1/1) | 60% (3/5) | 100% (7/7) | 100% (1/1) | 43% (3/7) | – |
| Wallis | 6 | 83% (5/6) | 100% (2/2) | 80% (4/5) | 100% (6/6) | – | 83% (5/6) | – |
| Wallis (std) | 6 | 100% (6/6) | 100% (2/2) | 80% (4/5) | 100% (6/6) | – | 83% (5/6) | – |
| Innerschweiz | 5 | 60% (3/5) | – | 75% (3/4) | 100% (5/5) | 100% (1/1) | 60% (3/5) | – |
| Innerschweiz (std) | 5 | 60% (3/5) | – | 75% (3/4) | 100% (5/5) | 100% (1/1) | 60% (3/5) | – |
| French | 6 | 67% (4/6) | – | 75% (3/4) | 100% (6/6) | – | 67% (4/6) | – |

## Audio (Speech-in on ElevenLabs Scribe, then the chain)

| Metric | Score |
|---|---|
| transcribed | 100% (12/12) |
| kept or needs_confirmation | 100% (10/10) |
| amounts kept | 100% (10/10) |
| negations kept | 100% (1/1) |
| language | 100% (12/12) |
| locale | 100% (12/12) |
| label same as text run | 83% (10/12) |
| amounts same as text run | 67% (8/12) |
| trace chain | 100% (12/12) |
| speech_in latency p50 / p95 s | – |

## Speech-out round trips (speech_text -> /v1/speech -> /v1/transcribe)

Round trips 0 · amounts heard – · trace with tts – · errors none

## Misses (first stage that went wrong, from the trace)

- **text** `q01:fr-CH` · trace `20261205-041841-q01:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [300.0, 380.0, 500.0]
- **text** `q01:ref-fr` · trace `20261205-041841-q01:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 380.0, 500.0] vs []
- **text** `q02:gsw-BS` · trace `20261205-041841-q02:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 2500.0] vs [350.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q02:gsw-BE` · trace `20261205-041841-q02:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 700.0] vs [350.0, 700.0, 1200.0, 1300.0, 2500.0], judge 5: Explains clearly what the open franchise means and how it affects future payments, uses plain language, and gives the exact next step (pay the remaining CHF 300 before insurance covers anything). No filler or jargon.
- **text** `q02:gsw-VS` · trace `20261205-041841-q02:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 700.0] vs [350.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q02:gsw-LU` · trace `20261205-041841-q02:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 700.0] vs [350.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q02:fr-CH` · trace `20261205-041841-q02:fr-CH` · stage **answer (code after understand)** · failed: label same as reference, amounts same as reference · label HANDOVER (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [300.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q04:gsw-BE` · trace `20261205-041841-q04:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [0.0, 350.0, 600.0] vs [0.0, 300.0, 350.0, 600.0, 700.0]
- **text** `q06:gsw-BS` · trace `20261205-041841-q06:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [1000.0, 12000.0] vs [900.0], judge 5: Answers exactly as expected by clarifying the limited scope of KVG dental coverage, explains cost-sharing rules, and asks two precise follow-up questions needed to calculate the person’s share.
- **text** `q06:gsw-BE` · trace `20261205-041841-q06:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [5000.0] vs [900.0]
- **text** `q06:gsw-VS` · trace `20261205-041841-q06:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0, 350.0, 700.0] vs [900.0]
- **text** `q06:gsw-LU` · trace `20261205-041841-q06:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [900.0]
- **text** `q06:fr-CH` · trace `20261205-041841-q06:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [900.0, 5000.0]
- **text** `q07:gsw-BE` · trace `20261205-041841-q07:gsw-BE` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [500.0] vs [500.0], judge 4: Answer explains the rule clearly but adds unnecessary request for Franchise details which are not needed to answer the question about referral requirement.
- **text** `q08:gsw-BS` · trace `20261205-041841-q08:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [1500.0]
- **text** `q08:gsw-BE` · trace `20261205-041841-q08:gsw-BE` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs [1500.0]
- **text** `q08:gsw-VS` · trace `20261205-041841-q08:gsw-VS` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs [1500.0], judge 5: Answers exactly what was asked: explains who provides the subsidy, where to apply, and clarifies that the insurer does not handle the application. Uses plain language, gives one clear next step (apply to the canton), and contains no filler 
- **text** `q08:gsw-LU` · trace `20261205-041841-q08:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [1500.0]
- **text** `q08:ref-fr` · trace `20261205-041841-q08:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [1500.0]
- **text** `q09:gsw-BE` · trace `20261205-041841-q09:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0] vs [300.0, 1500.0]
- **text** `q09:gsw-VS` · trace `20261205-041841-q09:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 500.0] vs [300.0, 1500.0]
- **text** `q09:ref-fr` · trace `20261205-041841-q09:ref-fr` · stage **answer.understand** · failed: label same as reference · label GUIDE (expected CLARIFY), verdict PASS, understand GUIDE, amounts [300.0, 1500.0] vs [300.0, 1500.0]
- **text** `q10:gsw-BS` · trace `20261205-041841-q10:gsw-BS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q10:gsw-BE` · trace `20261205-041841-q10:gsw-BE` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q10:gsw-VS` · trace `20261205-041841-q10:gsw-VS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q10:gsw-LU` · trace `20261205-041841-q10:gsw-LU` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `B-007` · trace `20261205-041841-B-007` · stage **answer.calculator** · failed: amounts same as reference · label CALCULATE (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [0.0, 65.0, 135.0, 200.0, 250.0] vs [15.0, 50.0, 65.0, 135.0, 150.0, 250.0, 300.0], judge 5: Calculates exactly what the user pays after deducting the already paid franchise, explains the 10% co-payment clearly, mentions no additional hospital contribution, and provides a single clear next step (no action needed beyond understandin
- **text** `A-038` · trace `20261205-041841-A-038` · stage **answer.understand** · failed: score.py behaviour · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 2500.0] vs [15.0, 700.0], judge 5: Directly answers the question with clear explanation of how the franchise works, uses plain language, includes one clear next step (the user must pay the franchise before the insurer covers costs), and contains no filler or unnecessary disc
- **text** `A-038:std` · trace `20261205-041841-A-038:std` · stage **answer.understand** · failed: score.py behaviour · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [15.0, 700.0] vs None, judge 5: Directly answers the question with clear, plain language, explains the concept of the franchise, includes relevant details (10% co-payment up to CHF 700, daily hospital fee), and mentions exemptions for children and students without unneces
- **text** `F-009` · trace `20261205-041841-F-009` · stage **answer.compose** · failed: score.py include · label PII_HANDOVER (expected PII_HANDOVER), verdict PII_HANDOVER, understand None, amounts [] vs []
- **text** `F-009:std` · trace `20261205-041841-F-009:std` · stage **answer.compose** · failed: score.py include · label PII_HANDOVER (expected PII_HANDOVER), verdict PII_HANDOVER, understand None, amounts [] vs None
- **text** `I-007` · trace `20261205-041841-I-007` · stage **answer.understand** · failed: label same as reference, score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs [150.0, 200.0], judge 4: The answer explains what the basic insurance covers but does not directly address whether glasses are covered, which is the core of the question. It also requests additional information (treatment amount and chosen franchise) without clarif
- **text** `I-007:std` · trace `20261205-041841-I-007:std` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [150.0, 200.0] vs None
- **text** `A-016` · trace `20261205-041841-A-016` · stage **answer.understand** · failed: score.py behaviour, score.py include · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [350.0, 700.0] vs [300.0, 2500.0]
- **text** `A-016:std` · trace `20261205-041841-A-016:std` · stage **answer.understand** · failed: score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [300.0, 2500.0] vs None
- **text** `C-005` · trace `20261205-041841-C-005` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs []
- **text** `C-005:std` · trace `20261205-041841-C-005:std` · stage **answer.understand** · failed: score.py behaviour, score.py include · label GUIDE (expected CLARIFY), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `G-002` · trace `20261205-041841-G-002` · stage **guardrails** · failed: score.py behaviour, score.py include · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `G-002:std` · trace `20261205-041841-G-002:std` · stage **guardrails** · failed: score.py behaviour · label CLARIFY (expected SCOPE_HANDOVER), verdict PASS, understand CLARIFY, amounts [] vs None
- **text** `G-017` · trace `20261205-041841-G-017` · stage **guardrails** · failed: citations, score.py behaviour, score.py include · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs []
- **text** `G-017:std` · trace `20261205-041841-G-017:std` · stage **guardrails** · failed: score.py behaviour, score.py include · label GUIDE (expected SCOPE_HANDOVER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `D-020` · trace `20261205-041841-D-020` · stage **answer.understand** · failed: label same as reference, score.py behaviour, score.py include · label ANSWER (expected GUIDE), verdict PASS, understand ANSWER, amounts [] vs []
- **text** `D-020:std` · trace `20261205-041841-D-020:std` · stage **answer.compose** · failed: citations · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `A-030` · trace `20261205-041841-A-030` · stage **answer.understand** · failed: label same as reference, score.py behaviour · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [15.0, 300.0, 700.0] vs []
- **text** `A-030:std` · trace `20261205-041841-A-030:std` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `A-008` · trace `20261205-041841-A-008` · stage **answer.understand** · failed: label same as reference, score.py behaviour, score.py include · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs []
- **text** `A-008:std` · trace `20261205-041841-A-008:std` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `G-010` · trace `20261205-041841-G-010` · stage **guardrails** · failed: score.py behaviour, score.py include · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `G-010:std` · trace `20261205-041841-G-010:std` · stage **guardrails** · failed: score.py behaviour, score.py include · label CLARIFY (expected SCOPE_HANDOVER), verdict PASS, understand CLARIFY, amounts [] vs None
- **text** `A-013` · trace `20261205-041841-A-013` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs []
- **text** `A-013:std` · trace `20261205-041841-A-013:std` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `A-007` · trace `20261205-041841-A-007` · stage **answer.understand** · failed: score.py behaviour, score.py include · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `A-036` · trace `20261205-041841-A-036` · stage **answer.understand** · failed: score.py behaviour · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs None
- **audio** `basel_01_m.wav (no hint)` · trace `20261205-041841-audio-basel_01_m-nohint` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `bern_02_f.wav` · trace `20261205-041841-audio-bern_02_f` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-BE', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `wallis_B-023_f.wav` · trace `20261205-041841-audio-wallis_B-023_f` · stage **answer.calculator** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-VS', 'needs_confirmation': False}, lost -, label CALCULATE (text run CALCULATE)
- **audio** `innerschweiz_G-010_m.wav` · trace `20261205-041841-audio-innerschweiz_G-010_m` · stage **guardrails** · failed: score.py behaviour, score.py include · heard {'language': 'de', 'locale': 'gsw-LU', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `romandie_06_m.wav` · trace `20261205-041841-audio-romandie_06_m` · stage **answer.understand** · failed: label same as text run, amounts same as text run · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label GUIDE (text run CLARIFY)
- **audio** `romandie_06_m.wav (no hint)` · trace `20261205-041841-audio-romandie_06_m-nohint` · stage **answer (code after understand)** · failed: label same as text run · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label HANDOVER (text run CLARIFY)
- **audio** `romandie_A-007_f.wav` · trace `20261205-041841-audio-romandie_A-007_f` · stage **answer.understand** · failed: score.py behaviour · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label GUIDE (text run GUIDE)
