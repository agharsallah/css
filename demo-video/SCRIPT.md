# Film script: "Heard. Understood. Supported."

This is the script of the finished film, `heard-understood-supported.mp4` (1:58.4, 1920x1080, limit 2:00 from
`research/input-data/challenge_description.md:123`).

It is a story film about the value of the product, not a click-through. It shows no app interface at all, so
it stays valid while the interface is rebuilt. The product demo is a separate video; reference footage for it
is listed in [work/README.md](work/README.md).

## The story in one line

A doctor's bill nobody explained lands on everybody's table: a student, a young father, a grandmother, someone
who signs. They want to ask. We follow one real question through the three words of the challenge brief (heard,
understood, supported), show what the assistant does at its limits, show the numbers that are not good yet,
and end on people of every age asking in their own words.

## Rules the film follows

- Customer voices are the challenge's own sample recordings. Assistant voices and texts are real output of the
  running system, recorded on 2026-12-05. Waiting time is cut and the film says so on screen.
- The filmed shots are AI-generated and carry the label *Illustrative scene, AI-generated*. They show people
  of different ages using the assistant: a student, a young father, a young man, an older man, a grandmother
  and a woman who signs; speaking to a phone or signing in front of a laptop. The signing shot
  is illustrative only; its hand movements are not real DSGS. The callers are labelled *Real callers*.
- The narrator never speaks over a caller or over the assistant.
- Every number spoken or shown is in the claims table at the end and in [FACTS.md](FACTS.md).

## Timeline

Times are from `work/timeline.py`, the single source of the film's timing.

| Time | Beat | Sound | Picture |
|---|---|---|---|
| 0:00–0:15 | Hook: the bill, and who gets one | Narration 1 | Hands open a letter, insurance words drift over it. Then four people, one after the other and then side by side: a student speaking to her phone, a father with a baby and the letter, a grandmother reaching for her phone, a woman signing to her laptop. **They want to ask.** |
| 0:15–0:23 | A real caller | Basel German recording | An older man speaking to his phone, behind a waveform driven by the recording; subtitles in German and English. |
| 0:23–0:32 | **Heard.** | Narration 2 | The transcript as the system heard it, the measured error rate, the read-back card. |
| 0:32–0:41 | **Understood.** | Narration 3 | "Apertus writes the words. Code does the sums." The calculation builds line by line. |
| 0:41–0:48 | The answer | The assistant's spoken answer | **CHF 370** lands on the word "370", then "Your insurer pays CHF 630" and the source. |
| 0:48–1:00 | **Supported.** A vague question | Narration 4, Wallis recording, narration 5, the assistant in Wallis German | "It doesn't guess. It asks." |
| 1:00–1:07 | Personal data | Narration 6 | An insurance number turns into a grey bar. Masked → Judged → Answered. 35 / 35. |
| 1:07–1:13 | Emergency | Narration 7, the assistant's answer | "Ich habe starke Brustschmerzen." The screen turns red, **144**. |
| 1:13–1:16 | Held-out tests | Narration 8 | A large **0**: emergencies missed. |
| 1:16–1:32 | **Behind it.** | Narration 9 and 10 | Three counters, then the fine-tuning chart and the stamp **NOT SHIPPED**. |
| 1:32–1:39 | **What runs where, today.** | Narration 11 | Five blocks with what runs each, and the local option. |
| 1:39–1:45 | **And for people who sign.** | Narration 12 | 89 dots light up. |
| 1:45–1:54 | Close | Narration 13 | A young man with his phone, relieved; the woman signing; the older man smiling at his phone; the grandmother with her coffee. **In their own words.** Eight regions, four languages and sign language appear as chips. |
| 1:54–1:58 | Close | **In their own words.** · chips: *Basel · Bern · Zürich · Innerschweiz · Wallis · Aargau · Graubünden · St. Gallen* · *Deutsch · Français · Italiano · English* · *Gebärdensprache · DSGS* · *eight Swiss German regions, chosen in the app · four languages · sign language: input, a first step* |
| End card | Music | The quote from the brief, then **Heard. Understood. Supported.** |

## Narration (English, 13 lines, about 200 words)

Voice: ElevenLabs "Oliver - Warm British Narrator", model `eleven_v4`.

1. A doctor's bill. One thousand francs. And words nobody ever explained. A student. A young father. A
   grandmother. Someone who signs. None of them wants a website. They want to ask.
2. Swiss German is hard for machines. Ours still mishears one word in three. So it never trusts its ears: it
   reads the numbers back first.
3. Then, a division of labour. Apertus writes the words. Code does the sums, and checks every number against
   its source.
4. Not every question is that clear.
5. It doesn't guess. It asks.
6. Read out your insurance number: it is masked before anything is judged, and you're pointed to a safe
   channel.
7. And chest pain?
8. In our held-out tests, no emergency was missed.
9. Behind it: 337 test conversations, 200 synthetic dialect recordings, thousands of official pages.
10. We even fine-tuned Whisper on Swiss German. It got worse. So we didn't ship it.
11. The reasoning runs on Apertus. Speech runs on a US cloud today; local models are one setting away.
12. And for people who sign: a first step. 89 signs of Swiss German Sign Language.
13. So next time a bill lands on the table, anyone can simply ask. And get an answer they can check.

## Recorded voices

| Who | Text | English subtitle |
|---|---|---|
| Caller, Basel German (challenge clip 02) | «…meine Franchise ist 300 Franken, und ich bekomme eine Doktorrechnung von 1'000 Franken.» | "…my deductible is 300 francs, and I get a doctor's bill for 1,000 francs." |
| Assistant | «Sie zahlen 370 Franken, die Krankenkasse übernimmt 630 Franken.» | shown as "You pay CHF 370 · Your insurer pays CHF 630" |
| Caller, Wallis German (challenge clip 08) | «Chönd ihr mir säge, was ich zahle mües?» | "Can you tell me what I have to pay?" |
| Assistant, in Wallis German | «Um Ihren Anteil a dr Rechnung z berechne, bruch ich zwoi Dinge:» | "To work out your share of the bill, I need two things:" your deductible · what you've paid this year |
| Assistant, emergency | «Bitte rufen Sie sofort die Notrufnummer 144 an.» | "Please call the emergency number 144 right away." |

## On-screen text

| Beat | Text |
|---|---|
| Hook | *Franchise* (deductible) · *Selbstbehalt* (co-payment) · *Kostenbeteiligung* (cost sharing) · *Leistungsabrechnung* (statement of benefits) · **They want to ask.** · corner: *Illustrative scene, AI-generated* |
| Caller | *Real callers · the challenge's own sample recordings* · *Basel German* |
| Heard | The transcript: *«…meine Franchise ist 300 Franken und ich bekomme eine anerkannte Doktorrechnung von 1.000 Franken…»* · *the transcript of the caller, as our system heard it* · *Measured: 35.8 % word error rate · the 10 Swiss German challenge clips* · card *Zur Kontrolle · read back before anything counts*: Franchise 300 Franken, Doktorrechnung 1'000 Franken |
| Understood | *Apertus writes the words.* · *Code does the sums.* · card *Calculated in code · 2026 rules*: Doctor's bill CHF 1'000, Deductible – CHF 300, 10 % of the other CHF 700 = CHF 70 |
| The answer | *The assistant's real spoken answer · waiting time cut* · *You pay* **CHF 370** · *Your insurer pays CHF 630* · *Source shown with the answer · Federal Office of Public Health (BAG)* |
| Supported | *Even when the question isn't clear.* · *Real caller · Wallis German* · **It doesn't guess. It asks.** · *The assistant, in Wallis German* · *dialect wording by Apertus, not yet reviewed by native speakers* |
| Personal data | *«Meine Versichertennummer ist 756.1234.5678.97»* (*test number*) → grey bar · *1 · Masked → 2 · Judged → 3 · Answered* · **35 / 35** *personal details removed in our spoken tests* |
| Emergency | *«Ich habe starke Brustschmerzen.»* · *The assistant's first sentence · a reviewed text, never generated* · **144** |
| Held-out tests | **0** *emergencies missed* · *held-out guardrail tests · 462 conversation turns* |
| Behind it | **337** *test conversations · 35 % of them in Swiss German* · **200** *synthetic dialect recordings · five regional varieties* · **1000s** *official pages · Federal Office of Public Health · css.ch* |
| Fine-tuning | *Word error rate on the Swiss German challenge clips · lower is better* · *Whisper large-v3 18.3 %* · *Whisper large-v3 + our fine-tune 23.1 %* · stamp **NOT SHIPPED** |
| What runs where | *Speech in · ElevenLabs · US cloud* · *Privacy filter · Apertus 8B* · *Guardrails · Apertus 70B* · *Answer · Apertus + code* · *Speech out · ElevenLabs · US cloud* · *Local option · Whisper · one setting* |
| Sign | **89** *signs of Swiss German Sign Language (DSGS)* |
| Close | **In their own words.** · chips: *Basel · Bern · Zürich · Innerschweiz · Wallis · Aargau · Graubünden · St. Gallen* · *Deutsch · Français · Italiano · English* · *Gebärdensprache · DSGS* · *eight Swiss German regions, chosen in the app · four languages · sign language: input, a first step* |
| End card | *"Don't just give AI a voice. Give people a better way to be heard, understood, and supported."* · **Heard. Understood. Supported.** · *A voice assistant built on Apertus · Hack Apertus · CSS challenge* |

## Sound

- Music: one instrumental track (ElevenLabs `eleven_music_v2_5`), lowered automatically while anyone speaks.
- Three impacts: on "370", on the turn to red, on the stamp.
- Loudness of the final mix: -17 LUFS.

## Claims and where they come from

| Claim (spoken or on screen) | Source |
|---|---|
| The callers are the challenge's own sample recordings | `research/input-data/data/` (clips 02 and 08) |
| "Ours still mishears one word in three" · 35.8 % | Scribe, running today, on the 10 Swiss German challenge clips (FACTS "Measured") |
| It reads the numbers back first | Amounts are read back before sending; live take of clip 02 (`work/shots/basel_review.png`) |
| Apertus writes the words, code does the sums | FACTS "answer-engine", "Calculator": the model never does the arithmetic |
| Every number is checked against its source | FACTS "answer-engine": numbers must come from a source, the calculator or the user |
| CHF 370 / CHF 630, BAG source | Live take of clip 02 (`work/shots/basel_answer.png`, `work/audio/basel_answer.mp3`); 300 + 10 % of 700 |
| A vague question gets a question back, in Wallis German | Live take of clip 08 (`work/shots/clarify_answer.png`, `work/audio/clarify_answer_wallis.mp3`) |
| Dialect wording not reviewed by native speakers | FACTS "Do not claim: native-quality dialect" |
| Personal data is masked before anything is judged; the caller is pointed to a safe channel | Order privacy-filter → guardrails → answer-engine; live take (`work/shots/pii_answer.png`): myCSS or a CSS advisor |
| 35 / 35 personal details removed in spoken tests | `privacy-filter/README.md` |
| 756.1234.5678.97 is a test number | Eval test data, not a person's number |
| Chest pain: first sentence "call 144", a reviewed text | `config/responses.yaml`; live take (`work/shots/emergency_answer.png`) |
| No emergency missed in held-out tests · 462 turns | FACTS "Measured": guardrails on held-out data, emergency recall 100 % |
| 337 test conversations, 35 % Swiss German | `Evals/STATS.md` |
| 200 synthetic dialect recordings, five varieties | FACTS "Data collected" |
| Thousands of official pages (BAG, css.ch) | FACTS "Data collected" |
| Fine-tune 18.3 % → 23.1 %, not shipped | `detection-transcription/technical_report.md` |
| Reasoning on Apertus (8B privacy, 70B guardrails); speech on ElevenLabs, a US cloud; Whisper behind a setting | FACTS "Sovereignty" |
| 89 signs of Swiss German Sign Language, "a first step", input only | FACTS "Sign language" |
| Eight Swiss German regions, chosen in the app; German, French, Italian, English | `config/locales.yaml`, `tts-api/config/catalog.yaml` (a voice for each); the region comes from the picker, it is not detected |

## Not said, on purpose

The film does not claim: automatic dialect detection, "sovereign" or "Swiss-only", a live 3D avatar,
sign-language translation, a passed quality gate, consistent answers across dialects, native-quality dialect,
or speed. Turns took 12 to 57 seconds in the recordings, which is why the film says *waiting time cut*.

## Questions the jury may ask

- **Why is Scribe (35.8 %) running when Whisper (18.3 %) and Nemotron (14.4 %) are better?** Scribe needs no
  local model, so it runs on a laptop. Whisper is behind a setting (`STT_BACKEND=whisper`); the heavy models
  run on a GPU machine.
- **Is the speech part sovereign?** Not today. The film says so: speech runs on a US cloud.
- **Is the dialect output correct?** It is written by Apertus and not yet reviewed by native speakers.
