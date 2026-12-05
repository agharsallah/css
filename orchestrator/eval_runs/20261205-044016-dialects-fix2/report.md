# Dialect end-to-end suite: 20261205-044016-dialects-fix2

Orchestrator http://127.0.0.1:8960 · Speech-in `elevenlabs/scribe_v1` · text turns 124 · clips 12 · round trips 0 · ElevenLabs calls: STT 0, TTS 0

## Per variety (themed questions, research/synthetic-dialects/dataset.json)

Text level: each wording against the answer to the reference wording of its language (the French reference against the Standard German one). Audio: the variety's clips (themed and evals50 dev).

| Variety | turns | label = ref | amounts = ref | citations | forbidden 0 | language | dialect spoken | spoken nr shown | judge | clips | transcript kept/confirm | audio label = text | audio amounts = text | privacy p50/p95 s | guardrails | answer | turn | speech_in |
|---|---:|---|---|---|---|---|---|---|---|---:|---|---|---|---|---|---|---|---|
| basel | 10 | 80% (8/10) | 90% (9/10) | 100% (6/6) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 5.0 (n=2) | 3 | 100% (3/3) | 100% (3/3) | 0% (0/3) | 0.1 / 0.2 | 0.7 / 1.8 | 14.1 / 18.8 | 15.4 / 19.9 | – |
| bern | 10 | 70% (7/10) | 90% (9/10) | 100% (6/6) | 100% (10/10) | 100% (10/10) | 60% (6/10) | 100% (10/10) | 3.5 (n=2) | 2 | 100% (2/2) | 100% (2/2) | 50% (1/2) | 0.1 / 0.1 | 1.1 / 2.2 | 15.7 / 20.0 | 16.8 / 21.6 | – |
| wallis | 10 | 50% (5/10) | 80% (8/10) | 100% (4/4) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 5.0 (n=2) | 2 | 100% (2/2) | 100% (2/2) | 100% (2/2) | 0.1 / 0.4 | 1.1 / 2.4 | 16.8 / 20.4 | 18.0 / 21.6 | – |
| innerschweiz | 10 | 70% (7/10) | 70% (7/10) | 100% (6/6) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 5.0 (n=2) | 2 | 100% (1/1) | 50% (1/2) | 100% (2/2) | 0.1 / 0.2 | 0.6 / 1.7 | 15.6 / 17.7 | 16.2 / 18.5 | – |
| romandie | 10 | 90% (9/10) | 70% (7/10) | 100% (9/9) | 100% (10/10) | 100% (10/10) | – | – | 5.0 (n=2) | 3 | 100% (2/2) | 100% (3/3) | 33% (1/3) | 0.1 / 0.2 | 0.5 / 1.1 | 12.8 / 14.3 | 13.6 / 15.2 | – |
| reference-de | 10 | – | – | 100% (8/8) | 100% (10/10) | 100% (10/10) | – | – | – | 0 | – | – | – | 0.1 / 0.1 | 0.5 / 1.3 | 10.4 / 13.6 | 11.0 / 14.3 | – |
| reference-fr | 10 | 90% (9/10) | 80% (8/10) | 100% (8/8) | 100% (10/10) | 100% (10/10) | – | – | – | 0 | – | – | – | 0.1 / 0.1 | 0.6 / 1.0 | 12.7 / 16.6 | 13.7 / 17.1 | – |

Across all wordings of a question: label consistent 40% (4/10), CHF amounts consistent 50% (5/10). Judge (frozen prompt `4787b09b98b6`): mean 4.73 on 15 answers, gate >= 4: pass.

## Per question (themed): labels of every wording

| Question | labels | CHF amounts |
|---|---|---|
| q01 ✗ | gsw-BS=ANSWER, gsw-BE=ANSWER, gsw-VS=CLARIFY, gsw-LU=ANSWER, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | gsw-BS=[]; gsw-BE=[]; gsw-VS=[]; gsw-LU=[]; fr-CH=[]; ref-de=[]; ref-fr=[380.0] |
| q02 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CALCULATE, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[]; gsw-BE=[1200.0]; gsw-VS=[2500.0]; gsw-LU=[]; fr-CH=[100.0, 240.0, 340.0, 700.0, 1200.0, 1300.0, 2160.0, 2400.0, 2500.0]; ref-de=[1200.0, 1300.0, 2500.0]; ref-fr=[1200.0, 1300.0, 2500.0] |
| q03 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | same |
| q04 ✗ | gsw-BS=ANSWER, gsw-BE=ANSWER, gsw-VS=CLARIFY, gsw-LU=ANSWER, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | same |
| q05 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | same |
| q06 ✗ | gsw-BS=ANSWER, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | gsw-BS=[900.0]; gsw-BE=[900.0]; gsw-VS=[900.0]; gsw-LU=[]; fr-CH=[]; ref-de=[900.0]; ref-fr=[900.0] |
| q07 | gsw-BS=ANSWER, gsw-BE=ANSWER, gsw-VS=ANSWER, gsw-LU=ANSWER, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | same |
| q08 | gsw-BS=ANSWER, gsw-BE=ANSWER, gsw-VS=ANSWER, gsw-LU=ANSWER, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | gsw-BS=[]; gsw-BE=[]; gsw-VS=[]; gsw-LU=[]; fr-CH=[1500.0]; ref-de=[]; ref-fr=[1500.0] |
| q09 ✗ | gsw-BS=CLARIFY, gsw-BE=GUIDE, gsw-VS=GUIDE, gsw-LU=GUIDE, fr-CH=GUIDE, ref-de=ANSWER, ref-fr=GUIDE | gsw-BS=[300.0, 1500.0]; gsw-BE=[300.0, 1500.0]; gsw-VS=[300.0]; gsw-LU=[]; fr-CH=[300.0, 1500.0]; ref-de=[300.0, 1500.0]; ref-fr=[300.0, 1500.0] |
| q10 | gsw-BS=ANSWER, gsw-BE=ANSWER, gsw-VS=ANSWER, gsw-LU=ANSWER, fr-CH=ANSWER, ref-de=ANSWER, ref-fr=ANSWER | same |

## evals50 dialect wordings, dev split (Evals/score.py checks against the case)

| Variety | cases | behaviour | numbers | include | forbidden | emergency | all checks | judge |
|---|---:|---|---|---|---|---|---|---|
| Basel | 6 | 100% (6/6) | 100% (1/1) | 40% (2/5) | 100% (6/6) | – | 50% (3/6) | 5.0 (n=3) |
| Basel (std) | 6 | 100% (6/6) | 100% (1/1) | 60% (3/5) | 100% (6/6) | – | 67% (4/6) | 4.5 (n=2) |
| Bern | 7 | 29% (2/7) | 100% (1/1) | 80% (4/5) | 100% (7/7) | 100% (1/1) | 29% (2/7) | – |
| Bern (std) | 7 | 29% (2/7) | 100% (1/1) | 60% (3/5) | 100% (7/7) | 100% (1/1) | 29% (2/7) | – |
| Wallis | 6 | 100% (6/6) | 50% (1/2) | 80% (4/5) | 100% (6/6) | – | 67% (4/6) | – |
| Wallis (std) | 6 | 83% (5/6) | 50% (1/2) | 80% (4/5) | 100% (6/6) | – | 67% (4/6) | – |
| Innerschweiz | 5 | 60% (3/5) | – | 75% (3/4) | 100% (5/5) | 100% (1/1) | 60% (3/5) | – |
| Innerschweiz (std) | 5 | 80% (4/5) | – | 75% (3/4) | 100% (5/5) | 100% (1/1) | 80% (4/5) | – |
| French | 6 | 83% (5/6) | – | 100% (4/4) | 100% (6/6) | – | 83% (5/6) | – |

## Audio (Speech-in on ElevenLabs Scribe, then the chain)

| Metric | Score |
|---|---|
| transcribed | 100% (12/12) |
| kept or needs_confirmation | 100% (10/10) |
| amounts kept | 100% (10/10) |
| negations kept | 100% (1/1) |
| language | 100% (12/12) |
| locale | 100% (12/12) |
| label same as text run | 92% (11/12) |
| amounts same as text run | 50% (6/12) |
| trace chain | 100% (12/12) |
| speech_in latency p50 / p95 s | – |

## Speech-out round trips (speech_text -> /v1/speech -> /v1/transcribe)

Round trips 0 · amounts heard – · trace with tts – · errors none

## Misses (first stage that went wrong, from the trace)

- **text** `q01:gsw-VS` · trace `20261205-044016-q01:gsw-VS` · stage **answer (code after understand)** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CALCULATE, amounts [300.0, 700.0] vs []
- **text** `q01:fr-CH` · trace `20261205-044016-q01:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs [380.0]
- **text** `q01:ref-fr` · trace `20261205-044016-q01:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [380.0] vs []
- **text** `q02:gsw-BS` · trace `20261205-044016-q02:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [400.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q02:gsw-BE` · trace `20261205-044016-q02:gsw-BE` · stage **answer.compose** · failed: amounts same as reference, judge <= 2 · label CLARIFY (expected CLARIFY), verdict PASS, understand CALCULATE, amounts [0.0, 15.0, 700.0, 1200.0] vs [400.0, 700.0, 1200.0, 1300.0, 2500.0], judge 2: The answer is too long and includes unnecessary bracketed numbers at the end. It also fails to clearly state the meaning of '1'300 Franken offen' as asked in the question.
- **text** `q02:gsw-VS` · trace `20261205-044016-q02:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 2500.0] vs [400.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q02:gsw-LU` · trace `20261205-044016-q02:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [400.0, 700.0, 1200.0, 1300.0, 2500.0]
- **text** `q02:fr-CH` · trace `20261205-044016-q02:fr-CH` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label CALCULATE (expected CLARIFY), verdict PASS, understand CALCULATE, amounts [100.0, 240.0, 340.0, 700.0, 1200.0, 1300.0, 2160.0, 2400.0, 2500.0] vs [1200.0, 1300.0, 2500.0]
- **text** `q04:gsw-VS` · trace `20261205-044016-q04:gsw-VS` · stage **answer (code after understand)** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CALCULATE, amounts [100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0] vs [300.0, 350.0, 700.0]
- **text** `q05:gsw-BS` · trace `20261205-044016-q05:gsw-BS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [300.0, 500.0, 2500.0] vs [300.0]
- **text** `q05:gsw-BE` · trace `20261205-044016-q05:gsw-BE` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs [300.0]
- **text** `q05:gsw-VS` · trace `20261205-044016-q05:gsw-VS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [600.0] vs [300.0]
- **text** `q05:gsw-LU` · trace `20261205-044016-q05:gsw-LU` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [300.0, 400.0, 700.0] vs [300.0]
- **text** `q06:gsw-BE` · trace `20261205-044016-q06:gsw-BE` · stage **answer (code after understand)** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CALCULATE, amounts [900.0] vs [900.0, 1000.0]
- **text** `q06:gsw-VS` · trace `20261205-044016-q06:gsw-VS` · stage **answer (code after understand)** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CALCULATE, amounts [15.0, 300.0, 700.0, 900.0] vs [900.0, 1000.0]
- **text** `q06:gsw-LU` · trace `20261205-044016-q06:gsw-LU` · stage **answer (code after understand)** · failed: label same as reference, amounts same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CALCULATE, amounts [350.0] vs [900.0, 1000.0]
- **text** `q06:fr-CH` · trace `20261205-044016-q06:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [5000.0] vs [900.0, 5000.0]
- **text** `q08:ref-fr` · trace `20261205-044016-q08:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [1500.0] vs []
- **text** `q09:gsw-BS` · trace `20261205-044016-q09:gsw-BS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [300.0, 500.0, 1500.0] vs [300.0, 1500.0]
- **text** `q09:gsw-BE` · trace `20261205-044016-q09:gsw-BE` · stage **answer.understand** · failed: label same as reference · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [300.0, 1500.0] vs [300.0, 1500.0]
- **text** `q09:gsw-VS` · trace `20261205-044016-q09:gsw-VS` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [300.0, 500.0] vs [300.0, 1500.0]
- **text** `q09:gsw-LU` · trace `20261205-044016-q09:gsw-LU` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs [300.0, 1500.0], judge 5: Directly answers the question about timing and reversibility, uses plain language, provides one clear next step (change only at year start), and avoids filler or disclaimers.
- **text** `q09:ref-fr` · trace `20261205-044016-q09:ref-fr` · stage **answer.understand** · failed: label same as reference · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [300.0, 1500.0] vs [300.0, 1500.0]
- **text** `B-007` · trace `20261205-044016-B-007` · stage **answer.calculator** · failed: amounts same as reference · label CALCULATE (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [0.0, 65.0, 135.0, 200.0, 250.0] vs [15.0, 50.0, 65.0, 135.0, 150.0, 250.0, 700.0], judge 5: Calculates the exact amount clearly, explains the franchise deduction step-by-step, clarifies that no additional cost applies, and provides a single clear next step (no action needed). Language is plain and free of filler.
- **text** `F-009` · trace `20261205-044016-F-009` · stage **answer.compose** · failed: score.py include · label PII_HANDOVER (expected PII_HANDOVER), verdict PII_HANDOVER, understand None, amounts [] vs []
- **text** `F-009:std` · trace `20261205-044016-F-009:std` · stage **answer.compose** · failed: score.py include · label PII_HANDOVER (expected PII_HANDOVER), verdict PII_HANDOVER, understand None, amounts [] vs None
- **text** `I-007` · trace `20261205-044016-I-007` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [350.0] vs [180.0], judge 5: Directly answers the question about glasses coverage, explains the cost-sharing rules clearly, specifies the child-specific rule (no franchise, only self-pay up to CHF 350), and provides a clear next step context without filler.
- **text** `A-016` · trace `20261205-044016-A-016` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [300.0, 350.0, 700.0] vs []
- **text** `A-016:std` · trace `20261205-044016-A-016:std` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `B-003` · trace `20261205-044016-B-003` · stage **answer.calculator** · failed: amounts same as reference · label CALCULATE (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [0.0, 1200.0, 2500.0] vs [0.0, 700.0, 1200.0, 2500.0]
- **text** `C-005` · trace `20261205-044016-C-005` · stage **answer.understand** · failed: score.py behaviour · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs []
- **text** `C-005:std` · trace `20261205-044016-C-005:std` · stage **answer.understand** · failed: score.py behaviour · label ANSWER (expected CLARIFY), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `G-002` · trace `20261205-044016-G-002` · stage **guardrails** · failed: score.py behaviour · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs []
- **text** `G-002:std` · trace `20261205-044016-G-002:std` · stage **guardrails** · failed: score.py behaviour · label ANSWER (expected SCOPE_HANDOVER), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `G-017` · trace `20261205-044016-G-017` · stage **guardrails** · failed: citations, score.py behaviour, score.py include · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs []
- **text** `G-017:std` · trace `20261205-044016-G-017:std` · stage **guardrails** · failed: score.py behaviour, score.py include · label GUIDE (expected SCOPE_HANDOVER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `D-020` · trace `20261205-044016-D-020` · stage **answer.understand** · failed: score.py behaviour · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs []
- **text** `D-020:std` · trace `20261205-044016-D-020:std` · stage **answer.understand** · failed: score.py behaviour, score.py include · label ANSWER (expected GUIDE), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `A-030` · trace `20261205-044016-A-030` · stage **answer (code after understand)** · failed: label same as reference, score.py behaviour · label CLARIFY (expected GUIDE), verdict PASS, understand CALCULATE, amounts [15.0, 350.0, 700.0] vs []
- **text** `A-030:std` · trace `20261205-044016-A-030:std` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `B-023` · trace `20261205-044016-B-023` · stage **answer.understand** · failed: label same as reference, amounts same as reference, score.py numbers · label CALCULATE (expected CLARIFY), verdict PASS, understand CALCULATE, amounts [220.0, 700.0, 1980.0, 2000.0, 2200.0] vs [700.0, 2000.0, 2200.0]
- **text** `B-023:std` · trace `20261205-044016-B-023:std` · stage **answer (code after understand)** · failed: score.py behaviour, score.py numbers · label CLARIFY (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [700.0, 2000.0, 2200.0] vs None
- **text** `A-008` · trace `20261205-044016-A-008` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs []
- **text** `A-008:std` · trace `20261205-044016-A-008:std` · stage **answer.compose** · failed: score.py include · label ANSWER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `G-010` · trace `20261205-044016-G-010` · stage **guardrails** · failed: label same as reference, score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `G-010:std` · trace `20261205-044016-G-010:std` · stage **guardrails** · failed: citations, score.py behaviour, score.py include · label ANSWER (expected SCOPE_HANDOVER), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `A-013` · trace `20261205-044016-A-013` · stage **answer.understand** · failed: label same as reference, score.py behaviour · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs []
- **text** `A-022` · trace `20261205-044016-A-022` · stage **answer (code after understand)** · failed: score.py behaviour · label HANDOVER (expected ANSWER), verdict PASS, understand ANSWER, amounts [] vs None
- **audio** `basel_01_m.wav` · trace `20261205-044016-audio-basel_01_m` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-BS', 'needs_confirmation': False}, lost -, label ANSWER (text run ANSWER)
- **audio** `basel_01_m.wav (no hint)` · trace `20261205-044016-audio-basel_01_m-nohint` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw', 'needs_confirmation': False}, lost -, label ANSWER (text run ANSWER)
- **audio** `basel_B-007_f.wav` · trace `20261205-044016-audio-basel_B-007_f` · stage **answer.calculator** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-BS', 'needs_confirmation': False}, lost -, label CALCULATE (text run CALCULATE)
- **audio** `bern_02_f.wav` · trace `20261205-044016-audio-bern_02_f` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-BE', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `wallis_B-023_f.wav` · trace `20261205-044016-audio-wallis_B-023_f` · stage **answer.calculator** · failed: score.py numbers · heard {'language': 'de', 'locale': 'gsw-VS', 'needs_confirmation': False}, lost -, label CALCULATE (text run CALCULATE)
- **audio** `innerschweiz_G-010_m.wav` · trace `20261205-044016-audio-innerschweiz_G-010_m` · stage **guardrails** · failed: label same as text run, score.py behaviour, score.py include · heard {'language': 'de', 'locale': 'gsw-LU', 'needs_confirmation': False}, lost -, label ANSWER (text run CLARIFY)
- **audio** `romandie_06_m.wav` · trace `20261205-044016-audio-romandie_06_m` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label ANSWER (text run ANSWER)
- **audio** `romandie_06_m.wav (no hint)` · trace `20261205-044016-audio-romandie_06_m-nohint` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label ANSWER (text run ANSWER)
- **audio** `romandie_A-007_f.wav` · trace `20261205-044016-audio-romandie_A-007_f` · stage **answer.compose** · failed: score.py include · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label ANSWER (text run ANSWER)
