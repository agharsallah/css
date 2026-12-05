# Film script v2: "Heard. Understood. Supported."

The finished film is `heard-understood-supported-v2.mp4` (1:59.2, 1920x1080, -16.6 LUFS; limit 2:00,
`research/input-data/challenge_description.md:123`). v1 stays as `heard-understood-supported.mp4`.
v1 is in [SCRIPT.md](SCRIPT.md); this version changes the story after the jury-rehearsal feedback of 2026-12-05.
Every number here is in [FACTS.md](FACTS.md) (section *v2 additions*). The picture side (footage reused, the two
new shots, the grade, the graphics) is in [SHOTS-v2.md](SHOTS-v2.md).

## What changed from v1, and why

| v1 | v2 |
|---|---|
| Hook: a bill nobody explained | Hook: a bill, and an answer that exists but is buried in thousands of pages |
| "Mishears one word in three", "never trusts its ears" | Gone. Speech-in is Nemotron (`Flurin17/nemotron-3.5-transcribe-swiss-german`), the best of the models we benchmarked on the challenge clips, and the region is recognised from the words |
| Three counters (337 / 200 / 1000s) | The data story: thousands of official pages, collected, chunked and embedded automatically every night; every answer cites them |
| Privacy and emergency as two short beats | Privacy keeps its beat; the guardrails get a real beat: ten verdicts, rules then Apertus, hundreds of held-out conversations, a test bench with a dashboard |
| Fine-tuning that got worse, "NOT SHIPPED" | Gone |
| "What runs where" (five blocks, US cloud) | Gone. Replaced by the whole architecture, animated end to end: sound or sign → text → dialect → personal data → guardrails → answer engine → retrieval → citations → cards, charts, speech → avatar; one service per step, one trace per turn |
| "89 signs, a first step" | Sign language as the same chain: every category of an insurance call (conversation, questions, insurance, health, numbers, time) plus the alphabet, so anything can be spelled |

Nothing negative is said about the system in v2. Limits stay in the *Questions the jury may ask* section for the
people presenting, not in the film.

## The story in one line

The answer to a doctor's bill exists, buried in thousands of official pages. Four people want to ask instead of
search. We follow one real question through heard, understood, supported; then show the guardrails and the
official-source grounding that make the answer trustworthy; then the whole chain in one picture; then that the
same chain serves people who sign.

## Rules the film follows

- Customer voices are the challenge's own sample recordings. Assistant voices and texts are real output of the
  running system. Waiting time is cut and the film says so on screen.
- The filmed shots are AI-generated and carry the label *Illustrative scene, AI-generated*. The signing shot is
  illustrative only; its hand movements are not real DSGS.
- The narrator never speaks over a caller or over the assistant.
- Every number spoken or shown is in the claims table at the end and in [FACTS.md](FACTS.md).

## Timeline

Times are indicative; `work/timeline.py` is the single source of truth once the narration is cut. Narration is
about 215 words (v1: 200) and the spoken clips total 24 s, so the gaps and the end card are tightened to fit
2:00 (see *Production*).

| Time | Beat | Sound | Picture |
|---|---|---|---|
| 0:00–0:14 | Hook: the bill, the buried answer, who wants to ask | Narration 1 | Hands open a letter. Insurance words drift over it, then a wall of page thumbnails scrolls past, too many to read. Four people, one after the other and then side by side: student, father, grandmother, a woman signing. **They want to ask.** |
| 0:14–0:22 | A real caller | Basel German recording | Older man speaking to his phone, waveform driven by the recording; subtitles DE/EN. |
| 0:22–0:31 | **Heard.** | Narration 2 | The transcript appears word by word. A chip lights up: *Baseldytsch erkannt* with the three-bar confidence cue. Under it: *Nemotron · open model for Swiss German · best of the models we benchmarked*. |
| 0:31–0:39 | **Understood.** | Narration 3 | "Apertus writes the words. Code does the sums." The calculation builds line by line. |
| 0:39–0:46 | The answer | The assistant's spoken answer | **CHF 370** lands on "370", then "Your insurer pays CHF 630", then the source card: *BAG · Kostenbeteiligung*. |
| 0:46–0:56 | **Supported.** It asks back | Wallis recording, narration 5, the assistant in Wallis German | "It doesn't guess. It asks." The two things it needs appear as two empty fields. |
| 0:56–1:03 | Personal data | Narration 6 | An insurance number turns into a grey bar. *1 Masked → 2 Judged → 3 Answered.* **35 / 35** spoken · **96 %** written. |
| 1:03–1:09 | Emergency | Narration 7, the assistant's answer | "Ich habe starke Brustschmerzen." The screen turns red, **144**. |
| 1:09–1:18 | **The guardrails** | Narration 8 | Ten verdict chips fan out (PASS, EMERGENCY, PII_HANDOVER, MEDICAL_REFER, SCOPE_HANDOVER, REDIRECT, REFUSE, DISCLOSE, CLARIFY, HANDOVER). Two layers: *rules in code* → *Apertus 70B*. Then the test-bench dashboard: **462** held-out turns · **every emergency caught** · **91 / 100** guard score · runs compared side by side. |
| 1:18–1:28 | **Only official sources** | Narration 9 | A noisy feed of half-true snippets fades; the official pages stay. A pipeline strip animates: *collect → extract → chunk → embed → index*, stamped *nightly*. Counters: **~12,000** pages · **4** languages · **~10,000** embedded passages. The corpus dashboard: what was collected, when, what changed. Then the answer card again with its numbered sources. |
| 1:28–1:44 | **The whole chain** | Narration 10 | One diagram, drawn left to right as the narrator names each step (below). Each box is a service with its own tests; a thin line runs under all of them: *one trace per turn*. Side labels: *circuit breakers* · *fails closed* · *evals dashboard* · *trace view*. |
| 1:44–1:51 | **And for people who sign** | Narration 11 | Camera → hand landmarks → glosses → the German sentence, then the same chain lights up. Topic chips: *conversation · questions · insurance · health · numbers · time · A–Z*. |
| 1:51–1:58 | Close | Narration 12 | Young man relieved with his phone; the woman signing; the older man smiling; the grandmother with her coffee. **In their own words.** Chips: *Basel · Bern · Zürich · Innerschweiz · Wallis · Aargau · Graubünden · St. Gallen* · *Deutsch · Français · Italiano · English* · *Gebärdensprache · DSGS*. |
| End card | Music | The quote from the brief, then **Heard. Understood. Supported.** |

### The chain, as drawn on screen (beat 1:28)

```
sound ─┐
       ├─▶ text ─▶ dialect ─▶ personal data ─▶ guardrails ─┬─▶ safe message ──────────────────────┐
sign ──┘   (Nemotron /   recognised   masked     10 verdicts │                                       ├─▶ text · cards · charts ─▶ voice in your dialect ─▶ avatar
           landmarks)                                        └─▶ answer engine ─▶ retrieval ─▶ answer ─▶ citations kept ┘
                                                                  (Apertus)     (official     (Apertus +
                                                                                 corpus)       code checks)
──────────────────────────── one trace per turn · every step a service · tests · circuit breakers · dashboards ────────────────────────────
```

## Narration (English, 12 lines, about 215 words)

Voice: ElevenLabs "Oliver - Warm British Narrator", model `eleven_v4`, same as v1. Lines 3, 5, 7 and 12 are
unchanged from v1 and can be reused from `gen/vo/` (take 2; line 12 = v1 line 13 from take 3).

1. A doctor's bill. A thousand francs. The answer? Buried in thousands of pages. A student. A young father. A
   grandmother. Someone who signs. Nobody wants to search. They want to ask.
2. Swiss German, transcribed by an open model built for it. It hears the region in your words, and answers in
   your dialect.
3. Apertus writes the words. Code does the sums, and checks every number against its source. *(v1 line 3)*
4. *(no narration: the Wallis caller)*
5. It doesn't guess. It asks. *(v1 line 5)*
6. Read out your insurance number: it's masked before anything is judged, and you're pointed to a safe channel.
7. And chest pain? *(v1 line 7)*
8. Ten verdicts. Rules first, then Apertus. Hundreds of held-out conversations: every emergency caught, honest
   questions let through.
9. Online, insurance advice drowns in half-truths. So it reads only official pages: thousands, collected and
   embedded automatically, every night. Every answer names its source.
10. Sound or sign becomes text. Dialect recognised. Personal data masked. Guardrails decide. Then retrieval, an
    answer with its citations, cards on screen, and a voice in your dialect, through the avatar. One service per
    step. One trace per turn.
11. And for people who sign: the same chain, in Swiss German Sign Language. Questions, insurance, health, numbers,
    and an alphabet to spell the rest.
12. So next time a bill lands on the table, anyone can simply ask. And get an answer they can check. *(v1 line 13)*

## Recorded voices (unchanged from v1)

| Who | Text | English subtitle |
|---|---|---|
| Caller, Basel German (challenge clip 02) | «…meine Franchise ist 300 Franken, und ich bekomme eine Doktorrechnung von 1'000 Franken.» | "…my deductible is 300 francs, and I get a doctor's bill for 1,000 francs." |
| Assistant | «Sie zahlen 370 Franken, die Krankenkasse übernimmt 630 Franken.» | "You pay CHF 370 · Your insurer pays CHF 630" |
| Caller, Wallis German (challenge clip 08) | «Chönd ihr mir säge, was ich zahle mües?» | "Can you tell me what I have to pay?" |
| Assistant, in Wallis German | «Um Ihren Anteil a dr Rechnung z berechne, bruch ich zwoi Dinge:» | "To work out your share of the bill, I need two things:" your deductible · what you've paid this year |
| Assistant, emergency | «Bitte rufen Sie sofort die Notrufnummer 144 an.» | "Please call the emergency number 144 right away." |

## On-screen text

| Beat | Text |
|---|---|
| Hook | *Franchise* · *Selbstbehalt* · *Kostenbeteiligung* · *Leistungsabrechnung* · a scrolling wall of pages · **They want to ask.** · corner: *Illustrative scene, AI-generated* |
| Caller | *Real callers · the challenge's own sample recordings* · *Basel German* |
| Heard | The transcript, as the system heard it · chip **Baseldytsch erkannt** (three-bar cue) · *Nemotron · open model for Swiss German · best of the models we benchmarked on the challenge clips* · *the region is read from the words; you can confirm or change it* |
| Understood | *Apertus writes the words.* · *Code does the sums.* · card *Calculated in code · 2026 rules*: Doctor's bill CHF 1'000 · Deductible – CHF 300 · 10 % of the other CHF 700 = CHF 70 |
| The answer | *The assistant's real spoken answer · waiting time cut* · *You pay* **CHF 370** · *Your insurer pays CHF 630* · source card: *[1] BAG · Kostenbeteiligung* · *Belegt mit 2 Quellen* |
| Supported | *Real caller · Wallis German* · **It doesn't guess. It asks.** · two fields: *Ihre Franchise* · *bereits bezahlt dieses Jahr* · *The assistant, in Wallis German* |
| Personal data | *«Meine Versichertennummer ist 756.1234.5678.97»* (*test number*) → grey bar · *1 · Masked → 2 · Judged → 3 · Answered* · **35 / 35** *personal details removed in spoken tests* · **96 %** *recall on written texts · needed facts kept 100 %* |
| Emergency | *«Ich habe starke Brustschmerzen.»* · *The assistant's first sentence · a reviewed text, never generated* · **144** |
| Guardrails | ten verdict chips · *rules in code → Apertus 70B · fails closed* · dashboard: **462** *held-out turns* · **100 %** *emergencies caught* · **91 / 100** *guard score* · *every run saved · runs compared · robustness: typos, speech-to-text style, dialect* |
| Only official sources | *Federal Office of Public Health (BAG) · css.ch* · pipeline strip *collect → extract → chunk → embed → index · nightly* · **~12,000** *pages · de fr it en* · **~10,000** *embedded passages · one multilingual space* · *corpus dashboard: what was collected, when, what changed* · *every answer: numbered sources* |
| The whole chain | the diagram above, box by box · *one trace per turn* · *every step a service · own tests · circuit breakers* · *evals dashboard · trace view · corpus dashboard* |
| Sign | *Camera → hand landmarks → signs → German* · topic chips *conversation · questions · insurance · health · numbers · time · A–Z* · *Swiss German Sign Language (DSGS)* · *the same chain answers* |
| Close | **In their own words.** · region, language and sign chips as in v1 |
| End card | *"Don't just give AI a voice. Give people a better way to be heard, understood, and supported."* · **Heard. Understood. Supported.** · *A voice assistant built on Apertus · Hack Apertus · CSS challenge* |

## Sound

- Music: the v1 track, lowered automatically while anyone speaks.
- Three impacts: on "370", on the turn to red, on the last box of the chain diagram (replaces v1's stamp).
- Loudness of the final mix: -17 LUFS.

## Claims and where they come from

| Claim (spoken or on screen) | Source |
|---|---|
| The callers are the challenge's own sample recordings | `research/input-data/data/` (clips 02 and 08) |
| Swiss German transcribed by an open model built for it; best of the models we benchmarked | `detection-transcription/technical_report.md`: `Flurin17/nemotron-3.5-transcribe-swiss-german`, open weights (CC-BY-NC), 14.4 % WER on the Swiss German challenge clips vs 18.3 % whisper-large-v3 and 35.8 % Scribe (`STT_BACKEND=nemotron`) |
| The region is heard in the words; you can confirm or change it | `detection-transcription/README.md` *Which region*: text dialect ID reports gsw-BS, gsw-VS, gsw-ZH above confidence 0.7; others are a suggestion the caller confirms; `web/README.md` dialect widget |
| Answers in your dialect | FACTS *What a turn does*: Apertus renders the spoken answer in the region's dialect, code re-checks numbers, terms, negations |
| Apertus writes the words, code does the sums; every number checked against its source | FACTS "answer-engine", "Calculator" |
| CHF 370 / CHF 630, BAG source | Live take of clip 02 (`work/shots/basel_answer.png`, `work/audio/basel_answer.mp3`) |
| A vague question gets a question back, in Wallis German | Live take of clip 08 (`work/shots/clarify_answer.png`, `work/audio/clarify_answer_wallis.mp3`) |
| Masked before anything is judged; pointed to a safe channel | Order privacy-filter → guardrails → answer-engine; live take (`work/shots/pii_answer.png`) |
| 35 / 35 spoken · 96 % written · needed facts kept 100 % | `privacy-filter/README.md` |
| Chest pain: first sentence "call 144", a reviewed text | `config/responses.yaml`; live take (`work/shots/emergency_answer.png`) |
| Ten verdicts, rules first then Apertus 70B, fails closed | `guardrails/README.md` *Verdicts* |
| 462 held-out turns, every emergency caught, guard score 91 / 100 | guardrails-eval run `20261204-205905-hybrid-70b-baseline` (the dashboard shot): 462 turns, emergencies 33/33, over-block 11.2 %, accuracy 86.8 %, guard score 91.3 |
| Runs saved and compared; robustness variants | `guardrails-eval/README.md` (`run`, `compare`, `--perturb`, `dashboard`) |
| Thousands of official pages, ~12,000 pages in four languages, ~10,000 embedded passages, nightly, automatic | `knowledge-api/README.md` (≈12,000 pages de/fr/it/en, ≈10,000 passages, multilingual-e5-large); `scrapping-pipeline/README.md` (nightly timer, `index` chunks and embeds what changed, dashboard) |
| Every answer names its source | `answer-engine/README.md`: "Never an answer without sources"; the sheet's trust line and source rows (`web/README.md`) |
| Cards and charts on screen | `web/README.md` answer sheet (source cards, numbered markers); the cost calculation is shown as a card. *Charts*: the film draws the calculation as a bar; the app shows it as a card. Say "cards" when in doubt |
| Voice in your dialect, through the avatar | `web/README.md` *Avatar*: 3D avatar when a model file exists (`avatar/web/avatars/female.glb`, `male.glb` are present) with lip sync and a mood/gesture from the answer; else the voice orb |
| One service per step, own tests, circuit breakers | CLAUDE.md module table; `orchestrator/README.md` (failure matrix, circuit breaker per service, 60 s deadline) |
| One trace per turn, trace view, evals dashboard, corpus dashboard | `orchestrator/README.md` (`/v1/traces`, masked text only), `web/trace.html`, `devdash/README.md`, `guardrails-eval dashboard`, `bagcorpus serve` |
| Sign language: the same chain; conversation, questions, insurance, health, numbers, time, alphabet | `sign-language/backend/config/vocabulary.yaml`: 53 signs (topics conversation 12, question 7, insurance 18, health 12, time 4), 10 digits, 26 letters (fingerspelled words and numbers joined); the recognised sentence goes through the orchestrator like any text |
| Eight Swiss German regions; German, French, Italian, English | `config/locales.yaml`, `tts-api/config/catalog.yaml` |

## Not said, on purpose

The film does not claim: "sovereign" or "Swiss-only"; sign-language *translation* (it is a vocabulary, confirmed
by the signer); a passed quality gate; native-quality dialect; speed. It also no longer mentions: word error rates,
the fine-tune, the US cloud, the number of signs.

## Questions the jury may ask (for the presenters, not the film)

- **Which speech model runs?** Nemotron (`Flurin17/nemotron-3.5-transcribe-swiss-german`) for Swiss German, on a
  GPU endpoint (`STT_BACKEND=nemotron`, `nemotron_job.py serve`); whisper for the other languages. On a laptop
  without the endpoint the service falls back to ElevenLabs Scribe. Start the endpoint before the demo.
- **How good is it?** 14.4 % word error rate on the Swiss German challenge clips, the best of the models we
  benchmarked (whisper-large-v3 18.3 %). Amounts are still read back for confirmation before anything counts.
- **Is the dialect output native?** Written by Apertus and checked in code for numbers, terms and negations; not
  yet reviewed by native speakers.
- **Is dialect detection reliable?** Three regions (Basel, Wallis, Zürich) are reported only above 0.7 confidence
  on a validated gate; the rest is a suggestion the caller confirms with one tap.
- **Sovereignty?** Reasoning on Apertus (CSCS gateway); the corpus and its embeddings are computed on our own
  server; speech models are open weights behind a setting. Text-to-speech is ElevenLabs today.
- **Sign language?** 89 vocabulary entries incl. alphabet and digits, nearest-neighbour on hand landmarks,
  Apertus writes the sentence, the signer confirms it. Accuracy not yet measured; DSGS varies by region.

## Production (done on 2026-12-05; how to redo it is in [work/README.md](work/README.md))

The seven new lines were one ElevenLabs take (`gen/vo/take5.mp3`, Oliver, eleven_v4, the tts-api account), cut at
word timings (`gen/vo/take5_words.json`) and played at 1.12x to fit the limit. No new footage was generated: the
`pages` beat uses `student_letter.mp4` under the wall of titles, and the close keeps the v1 order.

1. Generate narration lines 1, 2, 6, 8, 9, 10, 11 (same voice and model); reuse 3, 5, 7 and 12 from `gen/vo/`.
2. `cut_audio.py`: new cut points for the new lines; `python3 cut_audio.py`.
3. `timeline.py`: remove `vo04`, `vo10`, `vo11` and the stamp effect; add marks `guard`, `sources`, `chain` (one
   mark per box, 12 boxes); move the third impact to the last box. Check `total` ≤ 120 s; tighten gaps and the
   end card (2.3 s → 1.6 s) if needed.
4. `film/scenes.js`: new scenes for *Heard* (dialect chip), *Guardrails*, *Only official sources*, *The whole chain*,
   *Sign*; delete *Fine-tuning*, *What runs where*, the three counters.
5. New illustrative shot: none required (the four people exist in `gen/video/`).
6. Record, mix (`work/README.md`), check the two-minute limit and -17 LUFS.
