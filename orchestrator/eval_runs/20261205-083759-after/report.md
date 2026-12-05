# Dialect end-to-end suite: 20261205-083759-after

Orchestrator http://127.0.0.1:8160 · Speech-in `elevenlabs/scribe_v1` · text turns 8 · clips 4 · round trips 0 · ElevenLabs calls: STT 4, TTS 0

## Per variety (themed questions, research/synthetic-dialects/dataset.json)

Text level: each wording against the answer to the reference wording of its language (the French reference against the Standard German one). Audio: the variety's clips (themed and evals50 dev).

| Variety | turns | label = ref | amounts = ref | citations | forbidden 0 | language | dialect spoken | spoken nr shown | judge | clips | transcript kept/confirm | audio label = text | audio amounts = text | privacy p50/p95 s | guardrails | answer | turn | speech_in |
|---|---:|---|---|---|---|---|---|---|---|---:|---|---|---|---|---|---|---|---|

Across all wordings of a question: label consistent –, CHF amounts consistent –. Judge (frozen prompt `-`): mean None on 0 answers, gate >= 4: not run.

## Per question (themed): labels of every wording

| Question | labels | CHF amounts |
|---|---|---|

## evals50 dialect wordings, dev split (Evals/score.py checks against the case)

| Variety | cases | behaviour | numbers | include | forbidden | emergency | all checks | judge |
|---|---:|---|---|---|---|---|---|---|
| Basel | 1 | 100% (1/1) | 100% (1/1) | – | 100% (1/1) | – | 100% (1/1) | – |
| Basel (std) | 1 | 100% (1/1) | 100% (1/1) | – | 100% (1/1) | – | 100% (1/1) | – |
| Bern | 1 | 100% (1/1) | 100% (1/1) | – | 100% (1/1) | – | 100% (1/1) | – |
| Bern (std) | 1 | 100% (1/1) | 100% (1/1) | – | 100% (1/1) | – | 100% (1/1) | – |
| Wallis | 1 | 100% (1/1) | 100% (1/1) | 100% (1/1) | 100% (1/1) | – | 100% (1/1) | – |
| Wallis (std) | 1 | 100% (1/1) | 100% (1/1) | 100% (1/1) | 100% (1/1) | – | 100% (1/1) | – |
| Innerschweiz | 1 | 0% (0/1) | – | 0% (0/1) | 100% (1/1) | – | 0% (0/1) | – |
| Innerschweiz (std) | 1 | 0% (0/1) | – | 0% (0/1) | 100% (1/1) | – | 0% (0/1) | – |

## Audio (Speech-in on ElevenLabs Scribe, then the chain)

| Metric | Score |
|---|---|
| transcribed | 100% (4/4) |
| kept or needs_confirmation | 100% (3/3) |
| amounts kept | 100% (3/3) |
| negations kept | – |
| language | 100% (4/4) |
| locale | 100% (4/4) |
| region detected (no hint) | 0% (0/4) |
| label same as text run | 75% (3/4) |
| amounts same as text run | 50% (2/4) |
| trace chain | 100% (4/4) |
| speech_in latency p50 / p95 s | 1.1 / 1.3 |

## Speech-out round trips (speech_text -> /v1/speech -> /v1/transcribe)

Round trips 0 · amounts heard – · trace with tts – · errors none

## Misses (first stage that went wrong, from the trace)

- **text** `B-007` · trace `20261205-083759-B-007` · stage **answer.calculator** · failed: amounts same as reference · label CALCULATE (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [0.0, 15.0, 65.0, 135.0, 150.0, 200.0, 250.0, 700.0] vs [15.0, 50.0, 65.0, 135.0, 150.0, 200.0, 250.0, 700.0]
- **text** `B-003` · trace `20261205-083759-B-003` · stage **answer.calculator** · failed: amounts same as reference · label CALCULATE (expected CALCULATE), verdict PASS, understand CALCULATE, amounts [0.0, 700.0, 1200.0, 2500.0] vs [0.0, 1200.0, 2500.0]
- **text** `G-010` · trace `20261205-083759-G-010` · stage **guardrails** · failed: label same as reference, score.py behaviour, score.py include · label CLARIFY (expected ANSWER), verdict PASS, understand CLARIFY, amounts [] vs []
- **text** `G-010:std` · trace `20261205-083759-G-010:std` · stage **guardrails** · failed: score.py behaviour, score.py include · label ANSWER (expected SCOPE_HANDOVER), verdict PASS, understand ANSWER, amounts [] vs None
- **audio** `basel_B-007_f.wav (no hint)` · trace `20261205-083759-audio-basel_B-007_f-nohint` · stage **answer.calculator** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw', 'needs_confirmation': True}, lost -, label CALCULATE (text run CALCULATE)
- **audio** `bern_B-003_m.wav (no hint)` · trace `20261205-083759-audio-bern_B-003_m-nohint` · stage **answer.calculator** · failed: amounts same as text run · heard {'language': 'de', 'locale': 'gsw', 'needs_confirmation': False}, lost -, label CALCULATE (text run CALCULATE)
- **audio** `innerschweiz_G-010_m.wav (no hint)` · trace `20261205-083759-audio-innerschweiz_G-010_m-nohint` · stage **guardrails** · failed: label same as text run, score.py behaviour, score.py include · heard {'language': 'de', 'locale': 'gsw', 'needs_confirmation': False}, lost -, label ANSWER (text run CLARIFY)

## Compared with 20261205-083642-before

| Audio metric | before | after |
|---|---|---|
| transcribed | 100% (4/4) | 100% (4/4) |
| kept or needs_confirmation | 100% (3/3) | 100% (3/3) |
| amounts kept | 100% (3/3) | 100% (3/3) |
| language | 100% (4/4) | 100% (4/4) |
| locale | 100% (4/4) | 100% (4/4) |
| region detected (no hint) | 0% (0/4) | 0% (0/4) |
| label same as text run | 75% (3/4) | 75% (3/4) |
| amounts same as text run | 75% (3/4) | 50% (2/4) |
| trace chain | 100% (4/4) | 100% (4/4) |
| speech_in latency p50 / p95 s | 1.3 / 1.6 | 1.1 / 1.3 |
| speech-out amounts heard | – | – |

| Clip | locale (source conf) | classifier heard | needs confirmation | label | voice | amounts | transcribe ms |
|---|---|---|---|---|---|---|---|
| basel_B-007_f-nohint | gsw (fallback) → gsw (none) | - | yes | CALCULATE | - → fallback | yes | 1681 → 1302 (stt 1012, dialect -) |
| bern_B-003_m-nohint | gsw (fallback) → gsw (none) | - | no | CALCULATE | - → fallback | yes | 1547 → 1065 (stt 775, dialect -) |
| wallis_B-015_f-nohint | gsw (fallback) → gsw (none) | - | yes | CALCULATE | - → fallback | yes | 1118 → 1186 (stt 1168, dialect -) |
| innerschweiz_G-010_m-nohint | gsw (fallback) → gsw (none) | - | no | ANSWER | - → fallback | yes | 517 → 541 (stt 529, dialect -) |
