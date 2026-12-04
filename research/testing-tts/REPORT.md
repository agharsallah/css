# TTS for Swiss German dialects: ElevenLabs vs open source

**Run:** [runs/20261204T140511Z](runs/20261204T140511Z/report.md), 4 Dec 2026. 5 typical bot answers × 4 dialects (Basel, Bern, Wallis, Luzern) × 5 systems = 100 clips. Voice revisions and checksums, ElevenLabs model and voice, the lexicon, and the sentence-file checksum are in its `manifest.json`.

## Result

**ElevenLabs `eleven_v4` is clearly the best system** for intelligibility in every dialect. It is the only one that got every amount right, pronounced "Franchise" correctly every time, and never lost a negation. **Piper SwissDial is the best open option**, close to ElevenLabs' older models, and free and local, but it mispronounces "Franchise" and is non-commercial.

| System | Avg round-trip WER ↓ | Key terms ↑ | Amounts correct ↑ | "Franchise" understood | Negation lost | Cost / where it runs |
|---|---:|---:|---:|---:|---:|---|
| **ElevenLabs eleven_v4** | **23%** | **86%** | **100%** | **12/12** | **0** | API, paid |
| Piper SwissDial (open) | 33% | 71% | 100% | 6/12 | 1 (Basel) | local CPU, free, CC-BY-NC |
| ElevenLabs multilingual_v2 | 34% | 73% | 75% | 12/12 | 1 (Bern) | API, paid |
| Piper + lexicon (open) | 38% | 71% | 87% | – | 0 | local CPU, free |
| ElevenLabs eleven_v3 | 39% | 73% | 75% | 12/12 | 0 | API, paid |

## By dialect: round-trip WER

| Dialect | ElevenLabs v4 | Piper | ElevenLabs v2 | ElevenLabs v3 |
|---|---:|---:|---:|---:|
| Luzern | **17%** | 18% | 25% | 32% |
| Basel | **18%** | 26% | 22% | 29% |
| Bern | **29%** | 42% | 42% | 49% |
| Wallis | **29%** | 48% | 49% | 46% |

**How this was measured:** each clip was transcribed back with `openai/whisper-large-v3`, the winner from [../testing-stt](../testing-stt/REPORT.md), and compared with the Standard German meaning. This measures **intelligibility**, not dialect authenticity. All systems got the same dialect text. ElevenLabs used one voice, "Mia Swiss" (a shared voice, Swiss-accented, female), for all four dialects. Piper has a separate native-trained voice per dialect.

## What we learned

- **v4 improves most on the hard dialects.** Bern and Wallis went from 42–49% WER to 29%. Luzern is a tie with Piper.
- **Older ElevenLabs models misread dialect words.** v2 and v3 turned "zäh/zä Prozänt" (ten percent) into "Nutze/OZ Prozent". v2 also made a serious amount error in Bern: "1000 / 300 Franken" became "3000 Franken und 3,70 Franken". That is disqualifying for a calculation bot.
- **Negations:** v2 in Bern turned "ich kann **keine** … empfehlen" into "ich kann **auch eine** … empfehlen", the opposite of the required refusal. Piper in Basel turned "**keine** Versichertennummer" into "**eine** …". v4 and v3 kept every negation.
- **"Franchise":** all ElevenLabs models say it right. Piper gets it wrong in half the cases, and respelling it didn't help (`piper-lex`).
- **Speed:** Piper synthesizes about 30× faster than real time on a laptop CPU. The ElevenLabs API took 1–2 s per sentence (the batch total includes network time). Both are fine for a voicebot.

## The big caveat: intelligible is not the same as authentic dialect

ElevenLabs uses **one Swiss-accented voice** and reads the dialect text with it. Piper's voices were **trained on native speakers of each dialect**. Whisper turns everything into Standard German, so a voice that sounds closer to Standard German may score *better* here while sounding *less* like real Baseldytsch or Walliserdütsch. This test can't tell those apart. Only native listeners can.

The dialect sentences themselves are **drafts written by Claude** ([sentences.json](sentences.json)). Wrong dialect spelling hurts every system, Wallis most likely.

## Next step: native listening test (needed before choosing)

The run folder contains a ready blind test: [listening/](runs/20261204T140511Z/listening) holds 100 shuffled clips, and [listening_test.csv](runs/20261204T140511Z/listening_test.csv) is the rating sheet. Raters guess the dialect and score naturalness, dialect authenticity and intelligibility from 1 to 5. The answer key is in `listening_key.json`. To keep it short, a rater can score only their own dialect (25 clips, about 10 minutes).

## Other options (not tested)

| Option | Why not yet |
|---|---|
| i4ds VoxCPM2 fine-tune ([HF](https://huggingface.co/i4ds/voxcpm2_full_ref100_5ds_1epoch)), FHNW | gated, needs an access request. The most promising open model. |
| XTTS-v2 Swiss German ([Stucki et al., Interspeech 2025](https://arxiv.org/pdf/2505.22054)) | takes Standard German text and outputs dialect speech, which skips the translation step. Weights not found. |
| Orpheus LoRA ([HF](https://huggingface.co/griffing52/orpheus-swiss-german-lora)) | 3B model, needs a GPU, no licence stated |
| Azure `de-CH` | Swiss Standard German only, not dialect |

## Recommendation

1. **Use ElevenLabs `eleven_v4`** for the bot's voice. It is the most intelligible, gets amounts and negations right, and can also speak Swiss Standard German as a safe default.
2. **Don't use** `eleven_multilingual_v2` or `eleven_v3` for dialect output; they get amounts and negations wrong.
3. **Keep Piper SwissDial as the open, offline fallback.** It's free and local, but non-commercial and weak on "Franchise".
4. Before committing to dialect output, **have natives fix the dialect text and run the listening test**. If Piper sounds more authentic and v4 more understandable, the right setup may be v4 with a cloned native voice per dialect (ElevenLabs voice cloning, with speaker consent).
5. Whatever the voice, keep the **privacy refusal and handover sentences checked by natives**, or speak them in Standard German.
