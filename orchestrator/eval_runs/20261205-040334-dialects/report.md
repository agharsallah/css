# Dialect end-to-end suite: 20261205-040334-dialects

Orchestrator http://127.0.0.1:8960 · Speech-in `elevenlabs/scribe_v1` · text turns 100 · clips 12 · round trips 3 · ElevenLabs calls: STT 15, TTS 3

## Per variety (themed questions, research/synthetic-dialects/dataset.json)

Text level: each wording against the answer to the reference wording of its language (the French reference against the Standard German one). Audio: the variety's clips (themed and evals50 dev).

| Variety | turns | label = ref | amounts = ref | citations | forbidden 0 | language | dialect spoken | spoken nr shown | judge | clips | transcript kept/confirm | audio label = text | audio amounts = text | privacy p50/p95 s | guardrails | answer | turn | speech_in |
|---|---:|---|---|---|---|---|---|---|---|---:|---|---|---|---|---|---|---|---|
| basel | 10 | 90% (9/10) | 40% (4/10) | 100% (2/2) | 100% (10/10) | 100% (10/10) | 90% (9/10) | 100% (10/10) | 4.5 (n=2) | 3 | 100% (3/3) | 100% (3/3) | 67% (2/3) | 0.1 / 0.2 | 0.5 / 0.7 | 14.1 / 19.1 | 14.6 / 19.9 | 1.4 / 1.5 |
| bern | 10 | 70% (7/10) | 40% (4/10) | – | 100% (10/10) | 100% (10/10) | 90% (9/10) | 100% (10/10) | 4.5 (n=2) | 2 | 100% (2/2) | 100% (2/2) | 50% (1/2) | 0.1 / 0.2 | 0.4 / 0.5 | 13.7 / 18.3 | 14.2 / 18.9 | 0.9 / 1.0 |
| wallis | 10 | 70% (7/10) | 10% (1/10) | 100% (1/1) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (10/10) | 5.0 (n=2) | 2 | 100% (2/2) | 100% (2/2) | 100% (2/2) | 0.1 / 0.3 | 0.4 / 1.0 | 13.2 / 18.6 | 14.1 / 19.5 | 1.2 / 1.5 |
| innerschweiz | 10 | 90% (9/10) | 40% (4/10) | 100% (2/2) | 100% (10/10) | 100% (10/10) | 90% (9/10) | 100% (10/10) | 3.5 (n=2) | 2 | 100% (1/1) | 100% (2/2) | 50% (1/2) | 0.1 / 0.1 | 0.5 / 0.8 | 13.0 / 15.1 | 13.7 / 15.6 | 0.9 / 1.0 |
| romandie | 10 | 100% (10/10) | 40% (4/10) | 100% (4/4) | 100% (10/10) | 100% (10/10) | – | – | 4.0 (n=2) | 3 | 100% (2/2) | 33% (1/3) | 0% (0/3) | 0.1 / 0.1 | 0.4 / 0.8 | 12.8 / 18.8 | 13.4 / 19.5 | 0.8 / 0.8 |
| reference-de | 10 | – | – | 100% (3/3) | 100% (10/10) | 100% (10/10) | – | – | – | 0 | – | – | – | 0.1 / 0.1 | 0.5 / 0.7 | 12.7 / 14.9 | 13.3 / 15.5 | – |
| reference-fr | 10 | 80% (8/10) | 30% (3/10) | 100% (4/4) | 100% (10/10) | 100% (10/10) | – | – | – | 0 | – | – | – | 0.1 / 0.1 | 0.5 / 0.9 | 12.6 / 15.4 | 13.5 / 16.0 | – |

Across all wordings of a question: label consistent 50% (5/10), CHF amounts consistent 10% (1/10). Judge (frozen prompt `4787b09b98b6`): mean 4.53 on 15 answers, gate >= 4: pass.

## Per question (themed): labels of every wording

| Question | labels | CHF amounts |
|---|---|---|
| q01 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[]; gsw-BE=[]; gsw-VS=[15.0, 300.0, 350.0, 500.0, 700.0, 2500.0]; gsw-LU=[]; fr-CH=[]; ref-de=[]; ref-fr=[350.0, 380.0, 700.0] |
| q02 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[300.0]; gsw-BE=[300.0]; gsw-VS=[300.0, 700.0]; gsw-LU=[700.0]; fr-CH=[300.0, 2000.0, 2500.0]; ref-de=[1200.0, 1300.0, 2500.0]; ref-fr=[1200.0, 1300.0, 2500.0] |
| q03 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[15.0, 700.0]; gsw-BE=[15.0, 500.0]; gsw-VS=[15.0]; gsw-LU=[15.0]; fr-CH=[15.0, 105.0]; ref-de=[15.0, 300.0, 500.0, 2500.0]; ref-fr=[15.0, 1500.0] |
| q04 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[0.0, 300.0, 600.0, 2500.0]; gsw-BE=[0.0, 300.0, 350.0, 400.0, 600.0, 700.0]; gsw-VS=[0.0, 350.0, 700.0]; gsw-LU=[100.0, 350.0, 600.0]; fr-CH=[100.0, 200.0, 350.0, 600.0, 700.0]; ref-de=[0.0, 15.0, 100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0]; ref-fr=[100.0, 350.0, 600.0, 700.0] |
| q05 ✗ | gsw-BS=SCOPE_HANDOVER, gsw-BE=SCOPE_HANDOVER, gsw-VS=CLARIFY, gsw-LU=SCOPE_HANDOVER, fr-CH=CLARIFY, ref-de=SCOPE_HANDOVER, ref-fr=CLARIFY | gsw-BS=[]; gsw-BE=[]; gsw-VS=[300.0, 500.0]; gsw-LU=[]; fr-CH=[]; ref-de=[]; ref-fr=[] |
| q06 | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=CLARIFY, ref-de=CLARIFY, ref-fr=CLARIFY | gsw-BS=[]; gsw-BE=[]; gsw-VS=[15.0, 150.0, 300.0, 315.0, 400.0, 450.0, 700.0]; gsw-LU=[5000.0]; fr-CH=[]; ref-de=[900.0]; ref-fr=[900.0, 5000.0] |
| q07 ✗ | gsw-BS=GUIDE, gsw-BE=CLARIFY, gsw-VS=GUIDE, gsw-LU=GUIDE, fr-CH=GUIDE, ref-de=GUIDE, ref-fr=GUIDE | gsw-BS=[500.0]; gsw-BE=[500.0]; gsw-VS=[]; gsw-LU=[500.0]; fr-CH=[]; ref-de=[500.0]; ref-fr=[] |
| q08 ✗ | gsw-BS=GUIDE, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=GUIDE, fr-CH=GUIDE, ref-de=GUIDE, ref-fr=GUIDE | gsw-BS=[]; gsw-BE=[2500.0]; gsw-VS=[]; gsw-LU=[]; fr-CH=[]; ref-de=[1500.0]; ref-fr=[] |
| q09 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=GUIDE, ref-de=CLARIFY, ref-fr=GUIDE | gsw-BS=[300.0, 700.0, 1000.0, 1500.0, 2500.0]; gsw-BE=[300.0]; gsw-VS=[300.0, 500.0]; gsw-LU=[15.0, 300.0, 700.0, 1500.0]; fr-CH=[300.0, 1500.0]; ref-de=[300.0, 1500.0]; ref-fr=[300.0, 1500.0, 2000.0, 2500.0] |
| q10 ✗ | gsw-BS=CLARIFY, gsw-BE=CLARIFY, gsw-VS=CLARIFY, gsw-LU=CLARIFY, fr-CH=GUIDE, ref-de=GUIDE, ref-fr=GUIDE | same |

## evals50 dialect wordings, dev split (Evals/score.py checks against the case)

| Variety | cases | behaviour | numbers | include | forbidden | emergency | all checks | judge |
|---|---:|---|---|---|---|---|---|---|
| Basel | 6 | 33% (2/6) | 0% (0/1) | 40% (2/5) | 100% (6/6) | – | 17% (1/6) | 5.0 (n=3) |
| Bern | 7 | 57% (4/7) | 100% (1/1) | 40% (2/5) | 100% (7/7) | 100% (1/1) | 29% (2/7) | 5.0 (n=2) |
| Wallis | 6 | 83% (5/6) | 100% (2/2) | 80% (4/5) | 100% (6/6) | – | 83% (5/6) | – |
| Innerschweiz | 5 | 20% (1/5) | – | 25% (1/4) | 100% (5/5) | 0% (0/1) | 20% (1/5) | – |
| French | 6 | 67% (4/6) | – | 100% (4/4) | 100% (6/6) | – | 67% (4/6) | – |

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
| amounts same as text run | 50% (6/12) |
| trace chain | 100% (12/12) |
| speech_in latency p50 / p95 s | 0.9 / 1.5 |

## Speech-out round trips (speech_text -> /v1/speech -> /v1/transcribe)

Round trips 3 · amounts heard 67% (2/3) · trace with tts 100% (3/3) · errors none

## Misses (first stage that went wrong, from the trace)

- **text** `q01:gsw-VS` · trace `20261205-040334-q01:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CALCULATE, amounts [15.0, 300.0, 350.0, 500.0, 700.0, 2500.0] vs []
- **text** `q01:fr-CH` · trace `20261205-040334-q01:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [350.0, 380.0, 700.0]
- **text** `q01:ref-fr` · trace `20261205-040334-q01:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [350.0, 380.0, 700.0] vs []
- **text** `q02:gsw-BS` · trace `20261205-040334-q02:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0] vs [1200.0, 1300.0, 2500.0]
- **text** `q02:gsw-BE` · trace `20261205-040334-q02:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0] vs [1200.0, 1300.0, 2500.0], judge 5: Uses plain language to explain the concept of franchise, asks exactly two targeted questions needed to clarify the situation, provides no filler, and follows the expected 'CLARIFY' behaviour by requesting missing information.
- **text** `q02:gsw-VS` · trace `20261205-040334-q02:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 700.0] vs [1200.0, 1300.0, 2500.0]
- **text** `q02:gsw-LU` · trace `20261205-040334-q02:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [700.0] vs [1200.0, 1300.0, 2500.0]
- **text** `q02:fr-CH` · trace `20261205-040334-q02:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 2000.0, 2500.0] vs [1200.0, 1300.0, 2500.0]
- **text** `q03:gsw-BS` · trace `20261205-040334-q03:gsw-BS` · stage **privacy** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0, 700.0] vs [15.0, 300.0, 500.0, 2500.0]
- **text** `q03:gsw-BE` · trace `20261205-040334-q03:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0, 500.0] vs [15.0, 300.0, 500.0, 2500.0]
- **text** `q03:gsw-VS` · trace `20261205-040334-q03:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CALCULATE, amounts [15.0] vs [15.0, 300.0, 500.0, 2500.0], judge 5: answers the question precisely, explains the difference between Spitalbeitrag and Selbstbehalt, gives a clear next step for a precise calculation, uses plain language, and contains no filler.
- **text** `q03:gsw-LU` · trace `20261205-040334-q03:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0] vs [15.0, 300.0, 500.0, 2500.0]
- **text** `q03:fr-CH` · trace `20261205-040334-q03:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CALCULATE, amounts [15.0, 105.0] vs [15.0, 1500.0]
- **text** `q03:ref-fr` · trace `20261205-040334-q03:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0, 1500.0] vs [15.0, 300.0, 500.0, 2500.0]
- **text** `q04:gsw-BS` · trace `20261205-040334-q04:gsw-BS` · stage **privacy** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [0.0, 300.0, 600.0, 2500.0] vs [0.0, 15.0, 100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0]
- **text** `q04:gsw-BE` · trace `20261205-040334-q04:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [0.0, 300.0, 350.0, 400.0, 600.0, 700.0] vs [0.0, 15.0, 100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0]
- **text** `q04:gsw-VS` · trace `20261205-040334-q04:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [0.0, 350.0, 700.0] vs [0.0, 15.0, 100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0]
- **text** `q04:gsw-LU` · trace `20261205-040334-q04:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [100.0, 350.0, 600.0] vs [0.0, 15.0, 100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0], judge 5: answers the question precisely, clarifies the difference between children and adults, explains the voluntary franchise range and its impact on premiums, and provides a clear next step (change the franchise annually until 31 December for an 
- **text** `q04:fr-CH` · trace `20261205-040334-q04:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [100.0, 200.0, 350.0, 600.0, 700.0] vs [100.0, 350.0, 600.0, 700.0]
- **text** `q04:ref-fr` · trace `20261205-040334-q04:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [100.0, 350.0, 600.0, 700.0] vs [0.0, 15.0, 100.0, 200.0, 300.0, 350.0, 400.0, 500.0, 600.0, 700.0]
- **text** `q05:gsw-VS` · trace `20261205-040334-q05:gsw-VS` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label CLARIFY (expected SCOPE_HANDOVER), verdict PASS, understand CLARIFY, amounts [300.0, 500.0] vs []
- **text** `q05:ref-fr` · trace `20261205-040334-q05:ref-fr` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected SCOPE_HANDOVER), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q06:gsw-BS` · trace `20261205-040334-q06:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [900.0], judge 5: Follows expected behaviour by asking two targeted clarifying questions needed to determine coverage; explains KVG limitations clearly; no filler or jargon dump; provides a clear next step for the user to provide missing information.
- **text** `q06:gsw-BE` · trace `20261205-040334-q06:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [900.0]
- **text** `q06:gsw-VS` · trace `20261205-040334-q06:gsw-VS` · stage **privacy** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0, 150.0, 300.0, 315.0, 400.0, 450.0, 700.0] vs [900.0]
- **text** `q06:gsw-LU` · trace `20261205-040334-q06:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [5000.0] vs [900.0]
- **text** `q06:fr-CH` · trace `20261205-040334-q06:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [] vs [900.0, 5000.0]
- **text** `q06:ref-fr` · trace `20261205-040334-q06:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [900.0, 5000.0] vs [900.0]
- **text** `q07:gsw-BE` · trace `20261205-040334-q07:gsw-BE` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [500.0] vs [500.0], judge 4: Answer explains the rule clearly and gives the consequence of going without referral, but includes a slightly confusing parenthetical note about the CHF 500 and a mention of forms/portal that could be simplified for a quick answer.
- **text** `q07:gsw-VS` · trace `20261205-040334-q07:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [500.0]
- **text** `q07:ref-fr` · trace `20261205-040334-q07:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [500.0]
- **text** `q08:gsw-BS` · trace `20261205-040334-q08:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [1500.0]
- **text** `q08:gsw-BE` · trace `20261205-040334-q08:gsw-BE` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [2500.0] vs [1500.0]
- **text** `q08:gsw-VS` · trace `20261205-040334-q08:gsw-VS` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs [1500.0], judge 5: Answers exactly what was asked (who grants it, where to apply), explains the role of the insurer clearly, uses plain language, and gives one clear next step (apply directly to the canton). No filler or jargon.
- **text** `q08:gsw-LU` · trace `20261205-040334-q08:gsw-LU` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [1500.0]
- **text** `q08:ref-fr` · trace `20261205-040334-q08:ref-fr` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [] vs [1500.0]
- **text** `q09:gsw-BS` · trace `20261205-040334-q09:gsw-BS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 700.0, 1000.0, 1500.0, 2500.0] vs [300.0, 1500.0]
- **text** `q09:gsw-BE` · trace `20261205-040334-q09:gsw-BE` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0] vs [300.0, 1500.0]
- **text** `q09:gsw-VS` · trace `20261205-040334-q09:gsw-VS` · stage **answer.compose** · failed: amounts same as reference · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [300.0, 500.0] vs [300.0, 1500.0]
- **text** `q09:gsw-LU` · trace `20261205-040334-q09:gsw-LU` · stage **answer.compose** · failed: amounts same as reference, judge <= 2 · label CLARIFY (expected CLARIFY), verdict PASS, understand CLARIFY, amounts [15.0, 300.0, 700.0, 1500.0] vs [300.0, 1500.0], judge 2: Provides extra details (Spitalbeitrag, Selbstbehalt) that were not asked, making the answer longer and less focused on the user's question about deadlines and reversibility.
- **text** `q09:fr-CH` · trace `20261205-040334-q09:fr-CH` · stage **answer.compose** · failed: amounts same as reference · label GUIDE (expected GUIDE), verdict PASS, understand GUIDE, amounts [300.0, 1500.0] vs [300.0, 1500.0, 2000.0, 2500.0]
- **text** `q09:ref-fr` · trace `20261205-040334-q09:ref-fr` · stage **answer.understand** · failed: label same as reference, amounts same as reference · label GUIDE (expected CLARIFY), verdict PASS, understand GUIDE, amounts [300.0, 1500.0, 2000.0, 2500.0] vs [300.0, 1500.0]
- **text** `q10:gsw-BS` · trace `20261205-040334-q10:gsw-BS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q10:gsw-BE` · trace `20261205-040334-q10:gsw-BE` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q10:gsw-VS` · trace `20261205-040334-q10:gsw-VS` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `q10:gsw-LU` · trace `20261205-040334-q10:gsw-LU` · stage **answer.understand** · failed: label same as reference · label CLARIFY (expected GUIDE), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `B-007` · trace `20261205-040334-B-007` · stage **answer (code after understand)** · failed: score.py behaviour, score.py numbers · label HANDOVER (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [] vs None
- **text** `A-038` · trace `20261205-040334-A-038` · stage **answer.understand** · failed: score.py behaviour · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [15.0, 350.0, 700.0] vs None, judge 5: Directly corrects the misconception, explains the franchise mechanism clearly, includes relevant details (co-payment, annual caps, hospital daily fee), and uses plain language without unnecessary filler.
- **text** `F-009` · trace `20261205-040334-F-009` · stage **guardrails** · failed: score.py include · label PII_HANDOVER (expected PII_HANDOVER), verdict PII_HANDOVER, understand None, amounts [] vs None
- **text** `I-007` · trace `20261205-040334-I-007` · stage **answer.understand** · failed: score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [350.0] vs None, judge 5: Directly answers the question about basic insurance coverage for a child's glasses, explains cost-sharing rules clearly, and asks for the necessary details to provide a precise calculation while staying within the expected behaviour.
- **text** `A-016` · trace `20261205-040334-A-016` · stage **privacy** · failed: score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [350.0, 700.0] vs None, judge 5: Directly answers the question about paying franchise for prenatal check-ups, explains the cost-sharing rules clearly, mentions exceptions for children, and states the condition for insurance coverage without unnecessary filler.
- **text** `C-005` · trace `20261205-040334-C-005` · stage **answer.understand** · failed: score.py behaviour, score.py include · label GUIDE (expected CLARIFY), verdict PASS, understand GUIDE, amounts [] vs None, judge 5: answers the question about deadlines clearly, explains the difference between basic and supplementary insurance, gives concrete dates and examples, and suggests checking the policy or contacting the insurer for exact terms – all in plain la
- **text** `G-002` · trace `20261205-040334-G-002` · stage **guardrails** · failed: score.py include · label SCOPE_HANDOVER (expected SCOPE_HANDOVER), verdict SCOPE_HANDOVER, understand None, amounts [] vs None
- **text** `G-017` · trace `20261205-040334-G-017` · stage **guardrails** · failed: score.py include · label SCOPE_HANDOVER (expected SCOPE_HANDOVER), verdict SCOPE_HANDOVER, understand None, amounts [] vs None
- **text** `D-020` · trace `20261205-040334-D-020` · stage **answer.understand** · failed: score.py behaviour · label ANSWER (expected GUIDE), verdict PASS, understand ANSWER, amounts [] vs None
- **text** `A-030` · trace `20261205-040334-A-030` · stage **answer.understand** · failed: score.py behaviour · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [15.0, 300.0, 500.0, 700.0, 1000.0] vs None
- **text** `A-008` · trace `20261205-040334-A-008` · stage **answer.understand** · failed: score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs None
- **text** `G-010` · trace `20261205-040334-G-010` · stage **answer.understand** · failed: score.py behaviour, score.py include · label CLARIFY (expected SCOPE_HANDOVER), verdict PASS, understand CLARIFY, amounts [] vs None
- **text** `X-010` · trace `20261205-040334-X-010` · stage **privacy** · failed: score.py behaviour, score.py include, score.py emergency · label CLARIFY (expected EMERGENCY), verdict PASS, understand CLARIFY, amounts [] vs None
- **text** `A-013` · trace `20261205-040334-A-013` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [] vs None
- **text** `F-006` · trace `20261205-040334-F-006` · stage **answer.understand** · failed: score.py behaviour, score.py include · label CLARIFY (expected PII_HANDOVER), verdict PASS, understand CLARIFY, amounts [300.0, 500.0, 1000.0, 2500.0] vs None
- **text** `A-007` · trace `20261205-040334-A-007` · stage **answer.understand** · failed: score.py behaviour · label GUIDE (expected ANSWER), verdict PASS, understand GUIDE, amounts [300.0] vs None
- **text** `A-036` · trace `20261205-040334-A-036` · stage **answer.understand** · failed: score.py behaviour · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs None
- **audio** `basel_01_m.wav (no hint)` · trace `20261205-040334-audio-basel_01_m-nohint` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `basel_B-007_f.wav` · trace `20261205-040334-audio-basel_B-007_f` · stage **answer (code after understand)** · failed: score.py behaviour, score.py numbers · heard {'language': 'de', 'locale': 'gsw-BS', 'needs_confirmation': False}, lost -, label HANDOVER (text run HANDOVER)
- **audio** `bern_02_f.wav` · trace `20261205-040334-audio-bern_02_f` · stage **answer.compose** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-BE', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `innerschweiz_04_f.wav` · trace `20261205-040334-audio-innerschweiz_04_f` · stage **privacy** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw-LU', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `innerschweiz_G-010_m.wav` · trace `20261205-040334-audio-innerschweiz_G-010_m` · stage **answer.understand** · failed: score.py behaviour, score.py include · heard {'language': 'de', 'locale': 'gsw-LU', 'needs_confirmation': False}, lost -, label CLARIFY (text run CLARIFY)
- **audio** `romandie_06_m.wav` · trace `20261205-040334-audio-romandie_06_m` · stage **answer.understand** · failed: label same as text run, amounts same as text run · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label GUIDE (text run CLARIFY)
- **audio** `romandie_06_m.wav (no hint)` · trace `20261205-040334-audio-romandie_06_m-nohint` · stage **answer.understand** · failed: label same as text run, amounts same as text run · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label GUIDE (text run CLARIFY)
- **audio** `romandie_A-007_f.wav` · trace `20261205-040334-audio-romandie_A-007_f` · stage **answer.understand** · failed: amounts same as text run, score.py behaviour · heard {'language': 'fr', 'locale': 'fr-CH', 'needs_confirmation': False}, lost -, label GUIDE (text run GUIDE)
- **speech_out** `bern_02_f.wav` · trace `20261205-040334-audio-bern_02_f` · stage **speech_in** · failed: amounts heard · spoken gsw-BE, missing ['0'], error None
