# Shot plan v2: the pictures of "Heard. Understood. Supported."

The script is [SCRIPT-v2.md](SCRIPT-v2.md) and does not change here. This document is the picture side: what we
reuse, what we polish, the two shots we generate, and the look of the graphics. Sound (new narration lines, mix)
is done last, after the picture is validated.

## The footage we already have (`work/gen/video/`, 5 s each, 1080p)

| Clip | What | Verdict as a videographer | Use in v2 |
|---|---|---|---|
| `open.mp4` | Hands open a letter, tea, glasses, warm window light | The best shot of the set: calm, tactile, no face. Keep as the opener. | Hook 0:00 |
| `student_letter.mp4` | Young woman reads a letter at a laptop, puzzled (unused in v1) | Calmer than `student.mp4`, and she is *reading*, which is exactly the "search" beat. | Hook: the "buried in pages" line |
| `student.mp4` | Young woman talking to her phone, open mouth | Overacted in the first second; fine from 1.2 s on, at 0.8× speed. | Hook (from 1.2 s) and the four-up |
| `father.mp4` | Father with baby and the letter, backlit doorway | Strong silhouette, reads instantly. | Hook, four-up, and a 2 s cut-in on "It asks" |
| `phone.mp4` | Older hands on a letter next to a phone | Good insert; too similar to `open.mp4` if they are adjacent. | Four-up only (grandmother tile) |
| `signer.mp4` | Hands signing in front of a laptop, no face | Good: honest (hands only, labelled illustrative). | Hook, sign beat, close |
| `oldman.mp4` | Older man talks to his phone in an armchair | The caller. Slightly slow at 0.5×; run at 0.6× and add a 4 % push-in. | Caller beat |
| `caller.mp4` | Young man on a sofa with phone and letter, evening | Relief shot; the lamp gives the warmest frame of the set. | Close |
| `close.mp4` | Grandmother with coffee at the window | Last image; keep. | Close, last shot |

Everything stays: nine clips, nine uses. Two shots are added (below). Nothing else is regenerated.

## Polish on the existing footage (free, ffmpeg)

One grade for all nine, applied in `film/engine.js` as a CSS filter on the video layers, or baked with ffmpeg:

- **Grade**: `curves=preset=medium_contrast`, `colorbalance=shadows` a touch cooler (-0.03 b) and highlights a touch
  warmer (+0.04 r), `eq=saturation=0.92`. Reason: the generated shots are each slightly different in warmth; one
  grade makes them one film and sits them on the navy canvas.
- **Vignette** `vignette=PI/5` on every people shot: pulls the eye to the hands and faces and hides the soft
  corners of the generation.
- **Motion**: every shot gets a 4 to 8 % push-in or drift (`kf` in `scenes.js`, already supported); no shot is
  static for more than 2 s. Speed 0.6 to 0.8× (the generations are a little hurried).
- **Cut discipline**: people shots never exceed 3.5 s in the hook; the four-up tiles get a 2 px token-blue hairline
  and 24 px gutters instead of touching edges.
- **Label**: *Illustrative scene, AI-generated* stays on every people shot, bottom left, 60 % opacity.

## The two new shots (generate only these)

| Shot | Why we need it | Prompt (ElevenLabs video, 5 s, 16:9, no faces) |
|---|---|---|
| `pages.mp4` | The new hook line "The answer? Buried in thousands of pages." has no picture yet. | Close-up, hands leaf quickly through a thick stack of printed official-looking documents and binders on a wooden desk, pages blur past, no readable text, no faces, warm evening window light, shallow depth of field, cinematic 35 mm, soft film grain, slow push-in, realistic. Negative: faces, readable text, logos, watermark, cartoon, deformed hands. |
| `relief.mp4` | The close needs the bill *put down*: the payoff of "simply ask". | Close-up, hands fold a printed letter in half and set it on a wooden kitchen table next to a cup of tea and a smartphone lying face down, calm unhurried movement, no faces, warm tungsten lamp light, shallow depth of field, cinematic 35 mm, soft film grain, slow push-in, realistic. Negative: faces, readable text, logos, watermark, cartoon, deformed hands. |

Same look line as the nine existing clips (warm Swiss apartment, evening light, hands) so they cut together.
One take each; a second take only if the first has hand artefacts.

## Reused from `Amine_prompt_injection/` (no generation)

| Asset | Where it goes |
|---|---|
| `talking/videos/nora_talking.mp4` (768×768, lip-synced) | The last box of the chain diagram, *avatar*: Nora appears in a rounded 420 px tile, speaking, while the voice-in-your-dialect label lands. 3 s. Credit line on the end card: *avatars: Amine*. (`lukas_talking.mp4` as the second tile if the beat has room: woman / man, the app's two models.) |
| `video/` card design: the split bar **Sie CHF 370 / Krankenkasse CHF 630** with the three numbered rows | The answer beat: our calc card becomes this card, drawn in our tokens on the navy canvas. It *is* the chart the script mentions. |
| `video/` architecture scene: "One question, followed through the system", a glowing dot travelling box to box | The chain beat borrows the idea of the travelling dot; our boxes follow the script's order (sound/sign → … → avatar). |
| `video/` light phone mockups | Not used: the film shows no app interface (rule kept from v1). |

## The graphics beats, beat by beat

Canvas, type and colours stay v1 (navy ground, white display type, token blue and cyan accents, chips). Changes:

| Beat | Picture (v2) |
|---|---|
| **Hook** 0:00–0:14 | `open.mp4` with the four insurance words drifting (as v1). On "Buried in thousands of pages": cut to `pages.mp4`, and over it a **wall of page thumbnails** scrolls up: 60 small white cards with *real* BAG and css.ch page titles (from the corpus), too many to read, 3 s. Then student (1.2 s in), father, phone, signer, the four-up, **They want to ask.** |
| **Caller** | As v1 (`oldman.mp4`, waveform, DE/EN subtitles). |
| **Heard** | Dark canvas. The transcript types on word by word, cursor blinking, *as our system heard it*. Then the chip **Baseldytsch erkannt** slides in with the three-bar confidence cue lighting up bar by bar (0.3 s apart). Below, small: *Nemotron · open model for Swiss German · best of the models we benchmarked*. The chip glows for 1 s as the narrator says "answers in your dialect". |
| **Understood** | As v1: *Apertus writes the words. Code does the sums.* The calculation card builds line by line. |
| **The answer** | New card, Amine style: **CHF 370** (you) and **CHF 630** (insurer) above a **split bar** that fills from the left (370 / 1000) on the impact; the three rows under it (Franchise 300 · 10 % of 700 = 70 · insurer 630); then the source row *[1] BAG · Kostenbeteiligung* and the trust line *Belegt mit 2 Quellen*. |
| **Supported** | Waveform of the Wallis caller (as v1). On "It asks": 2 s cut-in of `father.mp4`, then two empty fields slide in: *Ihre Franchise* · *bereits bezahlt dieses Jahr*, with the Wallis-German line beneath. |
| **Personal data** | As v1 (number → grey bar; 1 Masked → 2 Judged → 3 Answered). Numbers: **35 / 35** spoken · **96 %** written, side by side. |
| **Emergency** | As v1 (red, **144**). |
| **Guardrails** | Ten verdict chips fan out from the centre in 0.8 s (PASS in green, EMERGENCY red, the rest blue). Two layers slide under them: *rules in code* → *Apertus 70B*, arrow between. Then a **real screenshot** of the guardrails-eval dashboard (`guard-eval dashboard`, runs exist in `guardrails-eval/runs/`), cropped to the comparison table, with three numbers over it: **462** held-out turns · **100 %** emergencies caught · **91 / 100** guard score. |
| **Only official sources** | A feed of grey "half-truth" snippets scrolls and fades (fake-looking forum lines, blurred, unreadable). The official page cards stay sharp. A **pipeline strip** draws left to right: collect → extract → chunk → embed → index, stamped *nightly*. Counters tick up: **~12,000** pages · **4** languages · **~10,000** embedded passages. Then the answer card again, the source row highlighted. |
| **The whole chain** | The diagram from the script, 12 boxes, drawn left to right as each is named; a glowing dot travels the path (Amine's idea). Under all of it one thin line: *one trace per turn*. Side labels fade in: *every step a service · tests · circuit breakers · dashboards*. On *avatar*, the Nora tile plays. The third impact lands on the last box. |
| **Sign** | `signer.mp4` with **drawn hand landmarks** (21 points per hand, token cyan, lines between them) overlaid and tracking roughly; glosses appear as chips above (ICH · FRANCHISE · WIE · VIEL), then the German sentence; then the chain diagram lights up small at the bottom. Topic chips: *conversation · questions · insurance · health · numbers · time · A–Z*. |
| **Close** | `caller.mp4` (relieved), `relief.mp4` (bill folded, phone face down), `signer.mp4`, `oldman.mp4` smiling, `close.mp4`. **In their own words.** Chips as v1. |
| **End card** | As v1, plus a small credit line: *avatars: Amine · footage and narration: AI-generated*. |

## Production order

1. Generate `pages.mp4` and `relief.mp4` (two calls). Grade all eleven clips into `film/media/` (ffmpeg, one script).
2. Capture the guardrails-eval dashboard (`uv run guard-eval dashboard`, screenshot the comparison view, 1920 px).
3. Pull 60 real page titles for the wall (`knowledge-api` or the corpus export; titles only).
4. `film/scenes.js`: new scenes (Heard chip, answer card, guardrails, sources, chain, sign landmarks, close) and
   the deleted ones (fine-tuning, what-runs-where, counters). `film/index.html`: grade filter, vignette, chip styles.
5. Picture check with placeholder timing (`timeline.py` with the v1 narration durations as stand-ins for the new
   lines; v2 lines are within ±1 s of the v1 lines they replace), record, review frames.
6. **Only after the picture is validated**: generate the seven new narration lines, `cut_audio.py`, `timeline.py`,
   re-record, mix (`mix.py`), loudness check.
