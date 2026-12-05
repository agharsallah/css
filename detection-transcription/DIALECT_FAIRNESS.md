# Dialect fairness: where speech recognition is weaker, and what the bot does about it

The challenge asks teams to "consider differences in speech-recognition quality across dialects and disclose
the prototype's limitations". This page does that with the measurements we have, and says what they do not
show.

**In short:**
- How well we transcribe depends on the dialect. On the SwissDial dev set, the hardest regions, Wallis and
  Innerschweiz, are about 13 WER points behind the easiest (Ostschweiz, Graubünden).
- On the CSS test clips, Nemotron (Swiss German fine-tune, open weights) is the most even of the models we
  tried: 12.5–17.0 % WER across the four regions. **The code default today is ElevenLabs Scribe**
  (`STT_BACKEND=scribe`, chosen for the hackathon). It is the *least* even: 59 % WER on Bern. For a fair and
  sovereign deployment, set `STT_BACKEND=nemotron` (or `whisper`, which runs anywhere).
- Two clips per region are too few to rank the regions: a few words change a clip's WER by several points.
- The bot does not rely on the transcript being right where it matters. Amounts and negations are read back
  for confirmation. Unsure words are highlighted. A dialect voice is used only when the region is known
  with confidence. Text and photo input are always there.

## 1. CSS test clips (the challenge's synthetic voice examples)

There are 10 clips: two per region (Basel, Bern, Wallis, Innerschweiz) and two in French. Each region has
one speaker. All models were scored the same way in one run, with WER on normalised text (lower is better).
Source: [results/stt_compare.json](results/stt_compare.json), from HF Jobs runs.

| Model | Basel `gsw-BS` | Bern `gsw-BE` | Wallis `gsw-VS` | Innerschweiz `gsw-LU` | Swiss German | French `fr-CH` |
|---|---:|---:|---:|---:|---:|---:|
| **Nemotron 3.5, Swiss German fine-tune (`STT_BACKEND=nemotron`, Swiss German)** | **12.5 %** | 17.0 % | 14.7 % | 13.2 % | **14.4 %** | – |
| whisper-large-v3 (`STT_BACKEND=whisper`; French and the fallback in every mode) | 21.2 % | 17.0 % | 13.3 % | 15.8 % | 17.2 % | 6.9 % |
| Flix Swiss German (whisper fine-tune) | 20.2 % | 21.0 % | 13.3 % | 11.8 % | 17.2 % | 6.9 % |
| gcoli whisper-large-v3 Swiss German | 20.2 % | 18.0 % | 20.0 % | 17.1 % | 18.9 % | 6.9 % |
| STT4SG whisper-large (matildecs) | 29.8 % | 21.0 % | 6.7 % | 17.1 % | 19.7 % | 3.9 % |
| Cohere transcribe, Swiss German fine-tune | 21.2 % | 16.0 % | 10.7 % | 14.5 % | 16.1 % | 63.7 % |
| Parakeet TDT 0.6B, Swiss German fine-tune | 25.0 % | 21.0 % | 18.7 % | 18.4 % | 21.1 % | 94.1 % |
| ElevenLabs Scribe v1 (`STT_BACKEND=scribe`, the current default; closed, US API) | 20.2 % | 59.0 % | 42.7 % | 19.7 % | 35.8 % | 4.9 % |

What this shows:

- **The spread across regions is model-specific.** With Nemotron, Bern is the weakest of the four, at
  17.0 %. With plain whisper, Basel is the weakest, at 21.2 %. With STT4SG, Basel reaches 29.8 % while
  Wallis is at 6.7 %. No region is "the hard one" for every model.
- **Nemotron gives the most even result.** Its gap between the best and the worst region is 4.5 points.
  Whisper's is 7.8 points, STT4SG's 23 points and Scribe's 39 points. That makes it the fair choice for Swiss
  German.
- **The Swiss German fine-tunes fail on French.** Parakeet scores 94 % WER and Cohere 64 %. Speech-in
  therefore routes French to whisper, after language ID, which got 10/10 on these clips.
- **Scribe, the commercial service and the current default, is the least even.** It is good on Basel and
  Innerschweiz, but at 59 % on Bern: a Bernese speaker would have about every second word wrong. The
  read-back confirmation (section 4) catches the amounts, but this is the strongest argument to switch the
  default to Nemotron or whisper before anyone outside the team uses the bot. Scribe also sends the audio to a
  US service.

## 2. SwissDial dev set: eight regions, read speech

This is the dev split of SwissDial, which has eight regions. The comparison is base whisper-large-v3
against our LoRA fine-tune on the SwissDial train split
([finetune_swissdial.py](../finetune_swissdial.py)). Sources:
[results/base.json](results/base.json) and [results/finetuned-swissdial.json](results/finetuned-swissdial.json).

| Region | Base whisper | LoRA fine-tune | Gain |
|---|---:|---:|---:|
| Ostschweiz `gsw-SG` | 20.2 % | 15.5 % | −4.7 |
| Graubünden `gsw-GR` | 20.9 % | 15.2 % | −5.7 |
| Basel `gsw-BS` | 22.5 % | 16.2 % | −6.3 |
| Bern `gsw-BE` | 26.4 % | 22.9 % | −3.5 |
| Zürich `gsw-ZH` | 27.4 % | 18.9 % | −8.5 |
| Aargau `gsw-AG` | 29.9 % | 26.9 % | −3.0 |
| **Innerschweiz `gsw-LU`** | **32.6 %** | 24.8 % | −7.8 |
| **Wallis `gsw-VS`** | **32.9 %** | 24.7 % | −8.2 |
| All | 26.8 % | 20.8 % | −6.0 |

What this shows:

- **On many speakers, the regions differ clearly.** For base whisper, Wallis and Innerschweiz are about
  13 points behind Ostschweiz and Graubünden. These are the dialects furthest from Standard German.
- **The fine-tune narrows the gap but does not close it.** Aargau, Wallis and Innerschweiz stay the
  weakest.
- **We do not deploy the fine-tune.** It is better on SwissDial but worse on the CSS clips: Swiss German
  23.1 % against 18.3 % for base whisper in the same scoring. SwissDial is read text, the CSS clips are
  spontaneous questions, and a gain on one style did not carry over.

## 3. Dialect identification

Speech-in tells the region (for the dialect voice) only when it is sure.

- **The first classifier learned speakers, not dialects.** It got 8/8 on the CSS clips, but on 80 Bernese
  speakers it answered "Innerschweiz" 77 times. Details are in the
  [technical report](technical_report.md#dialect-id).
- **The current classifier is gated.** It must be validated on held-out speakers (at least 5 per region,
  and at least 90 % right above confidence 0.7). Until then, Swiss German is reported as `gsw`, region
  unknown, and the user picks the region in the UI.
- **Effect on the answer:** an unknown or unsure region gets the answer in Swiss Standard German (`de-CH`),
  never in a guessed dialect, so nobody hears a wrong dialect.

## 4. What the bot does where recognition is weaker

| Risk | Safeguard | Where |
|---|---|---|
| A wrong amount ("300" heard as "3000") changes the answer | **Read-back:** every amount, with its term, is read back before the answer: "Zur Kontrolle: Franchise 300 Franken … Stimmt das so?" | [src/confirm.py](src/confirm.py) |
| A lost "nicht" flips the meaning | The negation is read back in its clause. Words with confidence below 0.5 are highlighted. If 10 % or more of the words are unsure, `needs_confirmation` is set | [src/confirm.py](src/confirm.py) |
| Insurance terms misheard (Franchise, Selbstbehalt, quote-part …) | The speech-to-text prompt carries the glossary terms. Read-back labels come from the same glossary | [config/glossary.yaml](../config/glossary.yaml) |
| Unintelligible input | The guardrails answer `CLARIFY`: the bot asks again instead of guessing | [guardrails](../guardrails) |
| Wrong dialect voice | Dialect output only for a confident region. Otherwise `de-CH`, which every dialect has as its safe fallback | [tts-api](../tts-api), answer-engine `speech` settings |
| Recognition fails for someone, whatever the reason | Typing is always possible, and a bill can be photographed instead of read aloud (bill-scan) | [bill-scan](../bill-scan) |

## 5. What we did not measure (limitations to disclose)

- **Small CSS sample:** two clips and one speaker per region. A single misheard word moves a clip's WER by
  2–6 points, so differences of a few points in table 1 are not significant.
- **Four of nine Swiss German regions:** Zürich, Aargau, Graubünden and Ostschweiz are only covered by
  SwissDial (read speech), not by spontaneous CSS-style questions.
- **Speaker groups:** not measured separately: older people, children, people with a speech impairment,
  non-native speakers, phone-quality audio or background noise.
- **Italian:** supported in text and answers, but we have no Italian voice test clips.
- **Sign language:** DSGS has its own pipeline, [sign-language](../sign-language), and its own,
  separately documented limits.

The next step, before any production use, is to evaluate on STT4SG-350: 316 speakers in 7 regions,
access on request. That needs WER per region and per age group, and the same read-back flag rate per
region, so that no group is asked to confirm far more often than another.
