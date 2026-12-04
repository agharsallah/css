# STT benchmark: which model transcribes the CSS test calls best?

**Run:** [runs/20261204T132240Z](runs/20261204T132240Z/report.md), 4 Dec 2026, 10 clips (8 Swiss German, 2 French). Model revisions, parameters and audio checksums are in its `manifest.json`. Endpoint actions are in [endpoints.log.jsonl](endpoints.log.jsonl).

## Result

**Use `openai/whisper-large-v3`.** It beat both Swiss German fine-tunes we could run, it is the only model that got every number right, and it is free to call serverless on Hugging Face.

| Rank | Model | Swiss DE WER ↓ | Swiss DE CER ↓ | Key terms ↑ | French WER ↓ | s / clip | How it ran |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | **openai/whisper-large-v3** | **17.7%** | **10.8%** | **88%** | 11.5% | 3.1 | serverless |
| 2 | matildecs/whisper-large-stt4sg | 22.3% | 13.3% | 86% | 12.5% | 3.2 | endpoint (T4) |
| 3 | Flurin17/whisper-large-v3-turbo-swiss-german | 23.1% | 12.3% | 80% | 11.5% | 1.7 | endpoint (T4) |
| 4 | openai/whisper-large-v3-turbo | 25.6% | 13.9% | 83% | 11.5% | 1.3 | serverless |
| – | Flix-AI/flix-swissgerman-full | failed to start | | | | | endpoint |
| – | Flurin17/cohere-transcribe-swiss-german | failed to start | | | | | endpoint |

WER and CER are measured against the Standard German wording in `data_description.md`. Key terms are the words the bot needs, such as Franchise, Selbstbehalt and 300.

## WER by dialect (Swiss German)

| Dialect | whisper-large-v3 | matildecs stt4sg | Flurin17 turbo-sg | whisper-turbo |
|---|---:|---:|---:|---:|
| Basel (01, 02) | **25.5 / 22.6** | 35.3 / 39.6 | 25.5 / 28.3 | 33.3 / 26.4 |
| Bern (05, 06) | **18.8** / 17.3 | 25.0 / 17.3 | 22.9 / **13.5** | 31.2 / 21.2 |
| Wallis (07, 08) | 15.4 / 11.1 | **7.7 / 5.6** | 30.8 / 19.4 | 28.2 / 16.7 |
| Innerschweiz (09, 10) | 17.1 / **8.6** | **14.6** / 22.9 | 22.0 / 22.9 | 22.0 / 22.9 |

## What we learned

- **The public benchmark ranking did not carry over to our clips.** The fine-tunes beat base Whisper on public Swiss German test sets, but not here. Our clips are long, natural phone-style questions full of insurance terms, while those test sets use short read-aloud sentences.
- **matildecs is the best model for Wallis** (6–8% WER, near-perfect), **but it breaks badly on Basel.** It turned "Franchise" into "Fondscheisse" and "Nehmen wir an" into "Namorag". It also drops the space after full stops, which is cosmetic.
- **Both turbo models turned "300 Franken" into "3,5 Franken"** in Basel clip 02. The Swiss fine-tune inherited this from its base model. For a bot that calculates franchise amounts, that error is disqualifying.
- **Basel is the hardest dialect for every model.** Even the winner dropped a "nicht" in clip 01, which flips the meaning.
- **French is solved by all models.** The remaining WER is "10%" written instead of "dix pour cent", plus a spoken "Merci pour la réponse" that isn't in the reference.
- With 8 Swiss German clips this is a small sample. The ranking is a strong hint, not a statistical result.

## Not tested

- **Flix-AI/flix-swissgerman-full:** the endpoint failed to start. The repo has `processor_config.json` but no `preprocessor_config.json`, which the default container probably needs.
- **Flurin17/cohere-transcribe-swiss-german:** the endpoint failed to start. The model needs `transformers>=5.4`, which the default container doesn't have.

Both would need a custom container. Cohere is CC-BY-NC, so it can't be used commercially anyway. Flix (Apache-2.0) is the one worth a second try if needed.

## Cost

Four NVIDIA T4 endpoints ran from 13:35 to 13:44 UTC, about 9 minutes each, or about 0.6 GPU-hours in total. The two failed endpoints stopped earlier. All were deleted afterwards; `list_inference_endpoints()` returns an empty list. Serverless calls for the base models used the free tier.

## Recommendation

1. **Build on `openai/whisper-large-v3`** through HF serverless now. It needs no hosting.
2. **Have the bot read back numbers and key facts** ("A franchise of 300 francs, correct?"). This catches the remaining errors, which are mostly in Basel.
3. Don't use turbo variants. They are faster but get amounts wrong.
4. Optional later: route Wallis callers to matildecs/whisper-large-stt4sg if a dialect picker is in the UI. That only pays off at scale.
