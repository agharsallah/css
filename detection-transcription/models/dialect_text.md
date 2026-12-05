# Text dialect model `dialect_text.npz`

Trained 2026-12-05 by `python src/dialect_text.py train` (detection-transcription). No text is stored in the model: hashed features and their weights.

| | |
|---|---|
| Data | Alemannic Wikipedia (als.wikipedia.org, CC BY-SA 4.0), 'Artikel uf <dialect>' categories; German Wikipedia leads (CC BY-SA 4.0) for the Standard German class |
| Units | 3795 pieces of 12–40 words, at most 60 per writer |
| Writers per class | de-CH 406, gsw-AG 22, gsw-BE 36, gsw-BS 30, gsw-GR 1, gsw-LU 8, gsw-SG 10, gsw-VS 12, gsw-ZH 35 |
| Features | words + character 2–5-grams, the 40000 most region-telling (chi-square) |
| Evaluation | 5-fold cross-validation grouped by writer (no writer in train and test) |
| Temperature | 2.15; ECE 0.080 raw, 0.038 calibrated (cross-fitted) |
| Gate | regions Speech-in may report: **gsw-BS, gsw-VS, gsw-ZH** |

## Held-out writers

Accuracy 81.8%, balanced 57.3%. Confident (> 0.7): 65.7% of pieces, right 97.2% of those.

| Class | pieces | recall | precision | confident | confident precision | gate |
|---|---:|---:|---:|---:|---:|---|
| de-CH | 1650 | 99.9% | 98.9% | 1639 | 99.5% | Standard German class (not a region) |
| gsw-AG | 235 | 69.8% | 63.3% | 127 | 83.5% | confident precision 83.5% < 90% |
| gsw-BE | 363 | 73.6% | 66.9% | 131 | 96.2% | GDI/ArchiMob, 3 utterances: confident precision 84.6% < 90% |
| gsw-BS | 487 | 79.9% | 76.3% | 246 | 97.6% | pass |
| gsw-GR | 8 | 0.0% | n/a | 0 | n/a | 1 writers < 5; 0 confident held-out predictions < 20 |
| gsw-LU | 87 | 9.2% | 30.8% | 4 | 50.0% | 4 confident held-out predictions < 20 |
| gsw-SG | 252 | 37.7% | 64.6% | 16 | 75.0% | 16 confident held-out predictions < 20 |
| gsw-VS | 216 | 68.1% | 95.5% | 97 | 95.9% | pass |
| gsw-ZH | 497 | 77.7% | 61.1% | 232 | 91.0% | pass |

Confusion matrix (rows: true, columns: predicted):

| true \ predicted | de-CH | gsw-AG | gsw-BE | gsw-BS | gsw-GR | gsw-LU | gsw-SG | gsw-VS | gsw-ZH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| de-CH | 1649 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| gsw-AG | 1 | 164 | 4 | 18 | 0 | 5 | 8 | 5 | 30 |
| gsw-BE | 5 | 8 | 267 | 25 | 0 | 4 | 7 | 0 | 47 |
| gsw-BS | 6 | 16 | 41 | 389 | 0 | 1 | 5 | 0 | 29 |
| gsw-GR | 0 | 0 | 1 | 2 | 0 | 0 | 0 | 0 | 5 |
| gsw-LU | 0 | 12 | 20 | 7 | 0 | 8 | 9 | 0 | 31 |
| gsw-SG | 3 | 19 | 25 | 37 | 0 | 2 | 95 | 0 | 71 |
| gsw-VS | 0 | 14 | 13 | 6 | 0 | 4 | 0 | 147 | 32 |
| gsw-ZH | 4 | 26 | 28 | 26 | 0 | 2 | 23 | 2 | 386 |

Reliability (calibrated, held-out):

| confidence | pieces | mean confidence | accuracy |
|---|---:|---:|---:|
| 0.1-0.2 | 3 | 0.19 | 0.00 |
| 0.2-0.3 | 99 | 0.27 | 0.30 |
| 0.3-0.4 | 304 | 0.35 | 0.39 |
| 0.4-0.5 | 348 | 0.45 | 0.48 |
| 0.5-0.6 | 306 | 0.55 | 0.62 |
| 0.6-0.7 | 243 | 0.65 | 0.74 |
| 0.7-0.8 | 238 | 0.75 | 0.86 |
| 0.8-0.9 | 333 | 0.85 | 0.95 |
| 0.9-1.0 | 1921 | 0.98 | 0.99 |

## Check: GDI/ArchiMob, 3 utterances

1580 rows (GDI (VarDial) sentences from ArchiMob interviews, CC BY-NC-SA 4.0, evaluation only; 3 utterances of one region joined, ~27 words). Suggestion right 873 of 1580 (55%); a region reported for 363, right 340 (94%); read as Standard German (P > 0.5) 0 (0%); ECE 0.066.

| Region | n | suggestion right | confident (> 0.7) | confident right | reported | reported right |
|---|---:|---:|---:|---:|---:|---:|
| gsw-BE | 397 | 299 (75%) | 123 | 104 (85%) | 123 | 104 (85%) |
| gsw-BS | 399 | 227 (57%) | 45 | 44 (98%) | 45 | 44 (98%) |
| gsw-LU | 392 | 9 (2%) | 0 | 0 (n/a) | 0 | 0 (n/a) |
| gsw-ZH | 392 | 338 (86%) | 195 | 192 (98%) | 195 | 192 (98%) |

| true \ top region | gsw-AG | gsw-BE | gsw-BS | gsw-GR | gsw-LU | gsw-SG | gsw-VS | gsw-ZH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gsw-BE | 8 | 299 | 25 | 0 | 0 | 23 | 0 | 42 |
| gsw-BS | 5 | 8 | 227 | 0 | 2 | 119 | 0 | 38 |
| gsw-LU | 24 | 178 | 26 | 0 | 9 | 82 | 0 | 73 |
| gsw-ZH | 0 | 11 | 6 | 0 | 0 | 37 | 0 | 338 |

Gate: gsw-BE no longer reported (confident precision below 90% on this held-out set).

## Check: GDI/ArchiMob, 1 utterance

4261 rows (the same, single utterances of 5+ words). Suggestion right 1832 of 4261 (43%); a region reported for 234, right 223 (95%); read as Standard German (P > 0.5) 6 (0%); ECE 0.034.

| Region | n | suggestion right | confident (> 0.7) | confident right | reported | reported right |
|---|---:|---:|---:|---:|---:|---:|
| gsw-BE | 1106 | 629 (57%) | 107 | 73 (68%) | 0 | 0 (n/a) |
| gsw-BS | 1041 | 443 (43%) | 32 | 28 (88%) | 32 | 28 (88%) |
| gsw-LU | 1070 | 64 (6%) | 1 | 1 (100%) | 0 | 0 (n/a) |
| gsw-ZH | 1044 | 696 (67%) | 202 | 195 (97%) | 202 | 195 (97%) |

| true \ top region | gsw-AG | gsw-BE | gsw-BS | gsw-GR | gsw-LU | gsw-SG | gsw-VS | gsw-ZH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gsw-BE | 40 | 629 | 141 | 2 | 22 | 113 | 2 | 157 |
| gsw-BS | 38 | 97 | 443 | 1 | 21 | 274 | 5 | 162 |
| gsw-LU | 106 | 373 | 116 | 0 | 64 | 216 | 6 | 189 |
| gsw-ZH | 31 | 77 | 70 | 0 | 6 | 157 | 7 | 696 |

## Check: synthetic, indicative

160 rows (Scribe transcripts of the 160 Swiss German clips of research/synthetic-dialects (TTS voices reading Claude-written dialect text): test data only, never used to build anything). Suggestion right 29 of 160 (18%); a region reported for 0, right 0 (n/a); read as Standard German (P > 0.5) 77 (48%); ECE 0.535.

| Region | n | suggestion right | confident (> 0.7) | confident right | reported | reported right |
|---|---:|---:|---:|---:|---:|---:|
| gsw-BE | 40 | 21 (52%) | 1 | 1 (100%) | 0 | 0 (n/a) |
| gsw-BS | 40 | 8 (20%) | 0 | 0 (n/a) | 0 | 0 (n/a) |
| gsw-LU | 40 | 0 (0%) | 0 | 0 (n/a) | 0 | 0 (n/a) |
| gsw-VS | 40 | 0 (0%) | 0 | 0 (n/a) | 0 | 0 (n/a) |

| true \ top region | gsw-AG | gsw-BE | gsw-BS | gsw-GR | gsw-LU | gsw-SG | gsw-VS | gsw-ZH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gsw-BE | 1 | 21 | 3 | 0 | 0 | 5 | 0 | 10 |
| gsw-BS | 0 | 12 | 8 | 0 | 0 | 7 | 1 | 12 |
| gsw-LU | 0 | 12 | 9 | 0 | 0 | 4 | 0 | 15 |
| gsw-VS | 1 | 10 | 8 | 0 | 0 | 6 | 0 | 15 |

Regions Speech-in may report after all checks: **gsw-BS, gsw-VS, gsw-ZH**.
