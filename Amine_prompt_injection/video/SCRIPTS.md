# Presentation film: two ways, and the one we build

Inputs: Rea's briefing (`research/explanation_video_speech.md`), the 10 CSS test cases
(`research/input-data/data/`), real answer-engine outputs (`answer-engine/eval_runs/`), the README diagrams.

## How to think about it

The jury is not asking "how clever is the pipeline". Rea asked for three things, in her words:

1. "Show us what a truly useful voice interaction could look like."
2. "Show us how you build trust into that experience."
3. "Show us what happens when the AI reaches its limits."

A film that answers those three, in that order, wins. Architecture is only interesting as the *reason*
the three hold, so it comes after the product, short, and every box on screen is tied to one of the three.

Rules for the film:
- **Real material only.** The customer voices are CSS's own test recordings. The answers, the dialect speech text and
  the numbers come from answer-engine runs and the calculator. No invented results, no invented latency.
  UI shots are the real design tokens; where the end-to-end app is not wired yet, the scene is labelled "prototype".
- **Sovereignty is shown, not said.** Narration, music and B-roll are made with open-weights models on Hugging Face
  (Swiss-cloud-able, swappable), the same principle as the product.
- **Short.** 2:00 to 2:30. One hero customer, one follow-up, one limit. Everything else is a flash.
- It is a hackathon entry for the CSS challenge, not a CSS advertisement: the end card says "Hack Apertus · CSS challenge".

---

## Version A: the technical architecture film (about 2:00)

Tone: calm, precise, dark canvas, diagrams that build themselves. For technical judges.

| Time | Picture | Voice-over |
|---|---|---|
| 0:00 | Black. One waveform in Baseldytsch. Subtitle appears word by word. | "One question. Spoken in Basel dialect. Let's follow it." |
| 0:08 | Waveform flows into a box: **Speech-in**. Chips pop: `de` → `gsw-BS 0.91` → Standard German text. | "Speech-in detects the language and the dialect, and writes Standard German, so everything after it speaks one language." |
| 0:22 | Text passes through **privacy-filter**: an insurance number turns into `[INSURED_NO]`. | "Personal data is removed before anything is stored or sent to a model." |
| 0:32 | **Guardrails**: rules first, then Apertus. Verdict lights: PASS / EMERGENCY / MEDICAL / SCOPE. | "Guardrails decide if we may answer at all. Rules first, then Apertus confirms. Emergencies always reach a human." |
| 0:46 | **Knowledge-api**: 3 source cards fly in from bag.admin.ch and css.ch. | "The answer is grounded in official sources: the Federal Office of Public Health and CSS, searched in the question's language." |
| 0:58 | **Answer-engine**: Apertus 70B in the centre, a separate **calculator** box outputs `300 + 70 = 370`. | "Apertus explains. Code calculates. The model never does the arithmetic." |
| 1:10 | Two outputs split: screen text in Standard German with [1][2], speech text in Baseldytsch. A check mark compares numbers. | "The spoken dialect version is checked against the written one: same numbers, same negations. If they differ, it speaks Standard German." |
| 1:24 | **tts-api** → audio → **avatar** lip sync. **sign-api** enters from the side with hand landmarks. | "Voice out in the customer's dialect, with an avatar. And for Deaf customers, Swiss sign language in." |
| 1:36 | Whole diagram zooms out. Ring around it: **Evals: 327 cases, 402 turns, 13 languages**. Gauges: numbers 100 %, forbidden phrases 0. | "Every layer has its own test bench. Numbers must be exact; forbidden promises must be zero." |
| 1:50 | Every box flips to show a swap icon. Text: *Open models. Swiss hosting. Every part replaceable.* | "Open models, Swiss hosting, every part replaceable. CSS stays in control." |
| 1:58 | End card. | — |

Strength: credible, shows depth. Weakness: no person, no feeling; it explains *how* before anyone cares *why*.

---

## Version B: the product demo film (about 2:00)

Tone: warm, human, bright CSS colours. For the business side of the jury.

| Time | Picture | Voice-over / sound |
|---|---|---|
| 0:00 | Kitchen table, evening. A medical bill. Hands hesitate. (B-roll) | Room tone. Then: "First bill of your own. Franchise? Selbstbehalt?" |
| 0:08 | Phone on the table. The app: one big microphone. | "You could search the website. Or you could just ask." |
| 0:12 | Customer speaks (real CSS clip, Basel, case 2). Live transcript, dialect chip *Basel*. | *Customer audio:* "…meine Franchise beträgt 300 Franken und ich bekomme eine Arztrechnung über 1000 Franken…" |
| 0:26 | The answer card builds: **CHF 370 you · CHF 630 insurer**, three steps, sources [BAG]. Avatar speaks the Baseldytsch version. | *Bot audio (dialect).* VO low: "In her dialect. With the steps, and the source." |
| 0:44 | Follow-up: "Und wenn mini Franchise 1000 wär?" The card updates, bill amount kept. | "It remembers. No need to repeat yourself." |
| 0:56 | Wallis customer asks: "Which franchise should I take?" (case 7). Card: decision factors, *no recommendation*, button *Talk to an advisor*. | "It won't sell you a product. It helps you decide, and points you to a person." |
| 1:10 | Innerschweiz customer starts reading out their insurance number (case 10). The digits blur into `[INSURED_NO]`. Card: "Please don't share your number here. Here's the secure way." | "When it reaches its limits, it says so, and hands over, safely." |
| 1:24 | Flash montage: French question answered in French · DSGS signer, sentence appears · avatar woman/man switch. | "Deutsch, Schweizerdeutsch, français, sign language." |
| 1:40 | Back to the kitchen. Bill folded, the person relaxed. | "Not a chatbot that speaks. A better way to be heard, understood and supported." |
| 1:52 | End card. | — |

Strength: emotional, maps exactly to Rea's example. Weakness: judges ask "is it real, how does it work, why trust it?"

---

## Recommended: Version C, "Heard. Understood. Supported." (chosen; 2-minute cut = 1:56.5)

**Decided:** version C, English narration, hard limit 2:00 for the demo. The tables below are the original 2:20
draft; the live timings are in `src/timeline.ts` (scene lengths 3 · 6 · 3 · 12 · 9 · 6 · 8 · 12 · 11.5 · 30 · 6 · 10 s),
with the voice-over tightened there (e.g. "No sales pitch. It helps you decide, and knows when a person should.").

The product film (B) as the spine, with a 35-second "under the hood" act (the best of A) placed right after the
limit scene, where the jury starts asking "why should we trust this?". Three acts named after Rea's three asks.

### Act 1: A useful voice interaction (0:00–0:58)

| Time | Picture | Sound |
|---|---|---|
| 0:00 | Cold open, black. Rea's own line as white type: *"Don't just give AI a voice."* Holds 2 s, fades. | Low pad (music starts). |
| 0:04 | B-roll: kitchen table, evening light, a medical bill, hands. Slow push-in. | VO: "Your first medical bill of your own. Franchise. Selbstbehalt. What do you actually pay?" |
| 0:12 | Match cut: the bill becomes the app on a phone (design tokens, mic button pulses). | VO: "You could search a website. Or you could simply ask." |
| 0:16 | **Real clip, case 2, Basel.** Waveform + live transcript; chips: `Basel · gsw-BS`. | Customer audio (CSS recording). Music ducks. |
| 0:30 | Answer card assembles: three steps, `CHF 300 franchise → 10 % of 700 = 70 → you pay CHF 370, insurer CHF 630`, source chips `BAG`. | VO: "In her own dialect. Step by step. With the source." |
| 0:40 | Avatar (female) speaks the Baseldytsch answer, subtitle in Standard German. | Bot speech (dialect) for ~6 s. |
| 0:48 | Follow-up bubble: *"Und wenn mini Franchise 1000 wär?"* Card re-computes, bill amount carried over. Badge *remembered: bill CHF 1,000*. | VO: "It remembers the conversation. No need to start again." |

### Act 2: Trust, and the limits (0:58–1:22)

| Time | Picture | Sound |
|---|---|---|
| 0:58 | **Case 7, Wallis**: "Which franchise should I take?" Card: three decision factors, line *We don't recommend a franchise*, button *Talk to an advisor*. | VO: "It won't sell you anything. It helps you decide, and knows when a person should." |
| 1:10 | **Case 10, Innerschweiz**: the customer starts saying an insurance number. In the transcript the digits blur into `[INSURED_NO]` before they reach the model. Card: polite decline + secure channel. | VO: "And when it reaches its limits, it says so, and hands over safely." |

### Act 3: Under the hood (1:22–1:58)

Diagram builds on a dark canvas, each box lights up as the VO names it, the Basel question travels through it as a glowing dot.

| Time | Picture | VO |
|---|---|---|
| 1:22 | Speech-in → privacy-filter → guardrails | "Before anything is answered: the dialect is recognised, personal data is removed, and guardrails decide if we may answer. Emergencies always go to a human." |
| 1:34 | knowledge-api (BAG, css.ch cards) → answer-engine (Apertus 70B) + calculator | "Apertus explains, grounded in official sources. Code does the maths: the model never invents a number." |
| 1:44 | Dialect check, tts-api, avatar, sign-api | "The spoken dialect is checked against the written answer. And Deaf customers can sign." |
| 1:50 | Zoom out; ring *Evals: 327 cases · 13 languages*; every box shows a swap icon; label *open models · Swiss hosting* | "Every layer is tested. Every part is open and replaceable. CSS stays in control." |

### Close (1:58–2:20)

| Time | Picture | Sound |
|---|---|---|
| 1:58 | Montage, 1 s each: French answer · DSGS signer → sentence · avatar man/woman · Bern, Wallis, Basel chips. | Music swells. |
| 2:08 | Back to the kitchen: bill folded, phone face-down, the person relaxed. | VO: "Not a chatbot that can speak." |
| 2:12 | Type, one line per beat: **Heard. Understood. Supported.** | VO: "A better way to be heard, understood and supported." |
| 2:16 | End card: project name, team, *Hack Apertus · CSS challenge*, *Built on Apertus*. Footnote: *Narration, music and B-roll made with open models.* | Music out. |

### Full voice-over (English, ~220 words, calm, ~105 wpm with pauses)

> Your first medical bill of your own. Franchise. Selbstbehalt. What do you actually pay?
> You could search a website. Or you could simply ask.
> *(customer)*
> In her own dialect. Step by step. With the source.
> *(bot speaks)*
> It remembers the conversation. No need to start again.
> It won't sell you anything. It helps you decide, and knows when a person should.
> And when it reaches its limits, it says so, and hands over safely.
> Before anything is answered: the dialect is recognised, personal data is removed, and guardrails decide if we may
> answer. Emergencies always go to a human.
> Apertus explains, grounded in official sources. Code does the maths: the model never invents a number.
> The spoken dialect is checked against the written answer. And Deaf customers can sign.
> Every layer is tested. Every part is open and replaceable. CSS stays in control.
> Not a chatbot that can speak. A better way to be heard, understood and supported.

---

## Production plan

| Piece | How | Where it runs | Cost |
|---|---|---|---|
| Edit, motion graphics, UI scenes, diagram, subtitles | Remotion (React + TypeScript), styled with `ui-design-token` | laptop (or a CPU job for the final 4K render) | free |
| Narration | Open-weights TTS (Chatterbox Multilingual, MIT) | HF Job, `a10g-small` | ~$0.20 |
| Music | Open-weights music model (ACE-Step, Apache-2.0), 2:30 instrumental, calm/hopeful | HF Job, `a10g-large` | ~$0.30 |
| B-roll (kitchen, bill, hands, Swiss street, relaxed ending) | Open-weights video model (Wan 2.2, Apache-2.0), 5 s shots at 720p, 2–3 takes each | HF Job, `h200` | ~$3–6 |
| Customer voices | CSS test recordings (cases 2, 7, 10), unchanged | local files | free |
| Bot answers + dialect speech | answer-engine outputs + calculator | local files / live once the orchestrator runs | Apertus budget |
| Real app footage | sign-language app, avatar (once its assets are merged) | screen capture | free |

Order: 1. Remotion skeleton with timings and placeholder blocks (cut the film to the VO before anything is generated).
2. Narration → lock timings. 3. Music to the locked length. 4. B-roll. 5. Replace prototype UI scenes with real
captures as modules come online. 6. Final render 1080p (+4K master).
