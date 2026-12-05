# UI concept: Hören, Lesen, Fragen

A rework of `web/` (the voicebot app on port 5180). It replaces the layout and the components of the
current screen; it keeps the stack, the state machine, the API client and every contract.

- **Scope:** `web/index.html` and `web/src/` (the app). `trace.html` gets the same look, nothing else.
- **Rule of this document:** every element on screen is fed by a field, an event or an endpoint that
  exists today. Each section names its source. What the backend cannot do is listed in section 12
  and is not designed.
- **Stack, unchanged:** Vite, strict TypeScript, no framework, tokens only (`scripts/check-tokens.mjs`
  stays green), the browser talks only to the orchestrator.

## 1. The idea

Every answer of this bot exists twice. answer-engine writes a **screen text** in Standard German
with numbered sources (`display_text`, `citations`) and, for a spoken question, a **spoken text** in
the customer's dialect (`speech_text`, `speech_locale_used`). That pair is what sets this
bot apart. The current screen hides it: a chat log on the right, an avatar on the left that plays audio
nobody can read.

The rework builds the screen on that pair. Three zones, each named after what the customer does there:

| Zone | What it is | What it shows |
|---|---|---|
| **Hören** (the ear) | The 3D avatar (the voice orb when its files are missing) on the brand's dark blue. In sign mode the camera takes this seat | Who is speaking, the live state, the spoken text as a caption, the voice that answers |
| **Lesen** (the eye) | One sheet per question, on the light ground | The question, the checks, the answer with its sources, the uncertainty, the next step |
| **Fragen** (the dock) | One input bar across the bottom | Voice, keyboard, sign language; the transcript to confirm |

Two more decisions carry the concept:

1. **One question, one sheet.** The screen shows the current turn in full. Earlier turns fold into
   one line each. A customer reads one answer, not a chat history. (Sessions are short by design:
   answer-engine keeps 6 turns for 30 minutes.)
2. **The wait is the proof.** A turn takes about 9.5 s at the median and up to 57 s live
   (`demo-video/FACTS.md`). The orchestrator already says what it is doing (`event: stage`:
   `privacy`, `guard`, `answer`). The sheet shows those three checks as they happen and keeps a
   one-line record of them on the finished answer. No spinner, no fake typing.

What the jury asked for, and where the concept answers it:

| Asked (`FACTS.md`, challenge brief) | Answered by |
|---|---|
| "Heard" | Review step with unsure words underlined, amounts and negations to confirm (section 6) |
| "Understood" | The three checks on the sheet, the caption in the customer's dialect (sections 5, 4) |
| "Supported" | One next-step button per answer, the emergency call button (section 5) |
| "How you build trust" | A trust line and numbered sources on every answer, each marker one tap from its page; the record line; "Details" to the trace (section 5) |
| Demo: the avatar | The avatar hosts the screen, with its own body language per kind of answer (section 4.1) |
| Demo: the sound | A voice that follows the answer's tone, captions, replay, and a plain line on which variety was spoken (section 4.2) |
| Demo: sign language | A sign mode in the avatar's seat, the recognised signs on the sheet, a vocabulary to tap when the camera fails (section 7) |
| "What happens when the AI reaches its limits" | Five sheet tones and a designed state for every failure (sections 5, 8) |
| "Radically simpler" | One sheet, one dock, one filled button at a time |
| Uncertainty and dialect differences must be visible | The uncertainty block; "Gesprochen auf Hochdeutsch" when the dialect was not used (sections 5, 4) |

## 2. Screen layout

### From 64em (1024px)

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│ CSS  Assistent · KI                                                    [+ Neu beginnen]   │  header
├───────────────────────────────┬───────────────────────────────────────────────────────────┤
│  HÖREN (dark blue)            │  LESEN (light)                                            │
│                               │   ▸ Was ist eine Franchise?            gesprochen         │  folded
│                               │   ▸ Und der Selbstbehalt?                                 │  turns
│            ( orb )            │  ┌─────────────────────────────────────────────────────┐  │
│         or 3D avatar          │  │ Franchise 300, Arztrechnung 1000: was zahle ich?    │  │  the
│                               │  │                                          gesprochen │  │  sheet
│                               │  │ Sie zahlen CHF 370 ¹. Zuerst die Franchise von …    │  │
│  «Si zahle 370 Franke. Zerscht│  │                                                     │  │
│   d Franchise vo 300 …»       │  │ ┃ Das weiss ich nicht sicher: …                     │  │
│  Gesprochen auf Baseldeutsch  │  │ [ Mit Beratung sprechen ]                           │  │
│                               │  │ Quellen  1 Kostenbeteiligung  BAG · Franchise       │  │
│  [Stimme: Basel ▾]   [Ton an] │  │ Persönliche Angaben entfernt · 2 Quellen · 9,4 s    │  │
│                               │  │ Antwort anhören · Details                           │  │
│                               │  └─────────────────────────────────────────────────────┘  │
├───────────────────────────────┴───────────────────────────────────────────────────────────┤
│  [✋ Gebärden]  [ Frage eingeben …                                      ]  [ Mikrofon ]   │  FRAGEN
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

- Grid: `minmax(0, 2fr) minmax(0, 3fr)` (as today), the dock a third row across both columns.
- The sheet and the dock's field share one measure: `--css-app-width-narrow` (640px), so text lines
  stay near 62 characters and the field sits under the text it answers.
- Only the Lesen column scrolls. The header, Hören and the dock stay put.

### Under 64em

```
┌──────────────────────────────┐
│ CSS  Assistent      [+]      │  header, 3.5rem
├──────────────────────────────┤
│ (orb) Suche in den Quellen … │  Hören strip, dark blue, 4rem
│        [Basel ▾] [Ton]       │
├──────────────────────────────┤
│ ▸ Was ist eine Franchise?    │
│ ┌──────────────────────────┐ │
│ │ the sheet                │ │  Lesen, scrolls
│ │ …                        │ │
│ └──────────────────────────┘ │
├──────────────────────────────┤
│ [G] [ Frage eingeben … ] [M] │  dock, safe-area padding
└──────────────────────────────┘
```

- One column. With the 3D avatar, Hören is a 12rem band (head and shoulders, the caption on two
  lines) that the customer can fold to the strip. With the orb it is the 4rem strip: the orb at
  3rem, the state line or the caption on one line, the voice chip and the sound toggle.
- The dock is the thumb zone: mic right, sign left, every target 2.75rem (44px) or more.
- Breakpoints come from the tokens: 37.5em (compact paddings), 64em (two columns). The current
  37.5em-only switch leaves tablets with a cramped two-column layout; the two-column layout now
  starts at 64em.

## 3. The look

All values are existing tokens of `ui-design-token`. No new colour, size or font.

| Role | Token | Note |
|---|---|---|
| Page ground (Lesen) | `--css-color-surface-page` | warm off-white |
| Sheet, dock, header | `--css-color-surface-card` | with `--css-color-border-default` hairlines; `--css-shadow-card` on the sheet only |
| Hören ground | `--css-color-surface-inverse` | flat dark blue, the one brand band of the screen; replaces `--css-gradient-brand-light` |
| Text | `--css-color-text-primary` on light, `--css-color-text-inverse` on Hören | |
| Meta text | `--css-color-text-secondary` | about 5:1 on white. `--css-color-text-muted` is about 2.9:1 on white: never for text, only for decorative lines |
| The one action colour | `--css-color-action-primary-bg` (`.css-btn`) | exactly one filled button on screen at a time (section 6) |
| Listening | `--css-color-brand-accent`, `--css-color-surface-tint-cyan` | orb halo, the mic while recording |
| Unsure words, warnings | `--css-color-status-warning`, `--css-color-status-error` | always with a second cue (underline style, icon, words) |
| Emergency | `--css-color-status-error` | the call button and the sheet's top edge; nowhere else on screen |

**No purple.** The current app uses the AI family (`--css-gradient-ai-sia`, `css-btn--ai`,
`--css-color-ai-primary`) for the orb, the send button and the busy state. The rework drops it from
this screen: a second accent beside CSS blue and cyan splits the eye, and a purple gradient is the
visual shorthand of every AI demo. That it is an AI is said in words ("KI" in the header, the
`DISCLOSE` answer), not in a colour. The tokens stay in the package; this is one decision to
reverse if CSS brand rules require the SIA gradient.

**Type.** MuseoSans, the tokens' scale and weights (`typography.css`).

| Element | Size token | Weight |
|---|---|---|
| The question on a sheet | `--css-typo-medium-size` | 500 |
| Answer text | `--css-typo-regular-size` (1.125 to 1.25rem) | 300 (the 400 slot), line height 1.5 or more |
| Caption on Hören | `--css-typo-regular-size` | 300 italic (the spoken text is a quotation) |
| Labels, meta, record line, sources meta | `--css-typo-small-size` | 500 |
| Nothing below | `--css-typo-tiny-size` (0.8125rem) | |

Sentence case everywhere, no tracked capitals, numbers never break from their unit (`CHF 370`
with a non-breaking space; the text comes that way from the backend, the UI must not re-wrap it).

**Shape.** `--css-radius-lg` for the sheet and the dock field, `--css-radius-button` for buttons,
`--css-radius-full` for the orb, the mic and chips. Spacing from `--css-space-*` only.

## 4. Hören: the avatar and the sound

Source files: `avatar/adapter.ts`, `avatar/orb.ts`, `voice/speaker.ts`, `voice/playback.ts`,
`ui/header.ts` (its voice controls move here), and the avatar module `avatar/web/avatar.js`.

### 4.1 The avatar is the host of the screen

The pane is built for the 3D avatar; the voice orb is its stand-in, not the design.

**Demo prerequisite.** The model files are git-ignored and absent from a fresh checkout, so the app
shows the orb until they are in place:

| File | What | Without it |
|---|---|---|
| `avatar/web/avatars/female.glb`, `male.glb` | the two Rocketbox characters ("Frau", "Mann"), built by `avatar/blender/rocketbox_rig.py` | `mpfb.glb` (the CC0 placeholder, one download, see `avatar/README.md`) stands in for "Frau"; with no file at all, the orb |
| `avatar/web/animations/idle.fbx` | the breathing idle of the body language | TalkingHead's own idle |

`plugins/avatar-files.ts` serves them at `/avatars/` and `/animations/`; `adapter.upgrade()` finds
them with HEAD requests after first paint and swaps the orb for the avatar. Nothing in this concept
changes that path.

**Staging.**

- The avatar stands on the flat dark blue ground, lit by its own studio lights (`fx: true`): no
  card, no frame, no gradient behind it. It fills the pane's height from the header to the caption.
- From 64em it is the left column. Under 64em it gets a band of `calc(var(--css-space-24) * 2)`
  (12rem) above the sheet, with a control to fold it to the 4rem strip (stored with the settings);
  the orb always uses the strip.
- While the model loads, the orb shows with the existing, so far unused, `avatarLoading` string and
  the percentage `upgrade(onProgress)` already reports. When the avatar takes over it calls
  `wave()` once (the module has it; the app never calls it).
- Before the first question, the caption area holds the character's own greeting
  (`characters.js` `greeting`: "Grüezi! Ich bin die digitale Assistentin der CSS. …") in German, and
  the `welcome` string in the other languages. It is shown, not spoken: no audio plays before the
  customer has acted.

**What the avatar does in each state.** All of it exists in the module; the app only has to call it.

| Machine state | Call | Body language |
|---|---|---|
| idle | (idle life runs by itself) | breathing idle, blinking, eye contact |
| recording | `listen()` | attentive, looking at the customer |
| transcribing, sending, answering | `think()` | calm stance, neutral face, for the whole three-step wait |
| speaking | `speak({audio, words, wtimes, wdurations, wchars, text, lang, style})` | lip sync on the word timings (`lipsync: "letters"`), the mood and gesture of the answer, hand beats on stressed syllables, a nod at the end |
| barge-in, Stopp | `stop()` | speech and every gesture end at once |

**Each kind of answer has its own body language.** The values come with every `TurnResult`
(`style.avatar`, from `config/responses.yaml`), so the avatar and the sheet tone (section 5) always
agree:

| Answer | Mood, gesture | Voice (`style.tts`) | Beats and nod |
|---|---|---|---|
| `ANSWER` | happy, index | warm | beats, nod |
| `CALCULATE` | neutral, index | neutral | beats, nod |
| `GUIDE` | happy, side | warm | beats, nod |
| `CLARIFY` | neutral, shrug | calm | beats |
| `DISCLOSE` | happy, index | warm | beats, nod |
| `REDIRECT` | happy, shrug | warm | beats |
| `PII_HANDOVER`, `MEDICAL_REFER`, `SCOPE_HANDOVER`, failures | neutral, side | calm, professional, safe mode | none |
| `REFUSE` | neutral, hand up | serious, safe mode | none |
| `EMERGENCY` | neutral, hand up | serious, safe mode | none; the closing face is neutral, not a smile |

Two fixes make this table true in the app:

1. `speaker.ts` passes `behaviour: result.label`. That is what the module's sets expect for
   `DISCLOSE` and `REDIRECT` (labels), so it stays; add a test that pins it, because the beats and
   the nod silently disappear if it changes.
2. Long answers: pass `style.later` (a second gesture in the middle of a long answer, supported by
   the module, never sent) as `side` when the spoken text is longer than about 40 words.

**Frau or Mann.** When both characters are found, the voice panel (4.3) offers "Figur: Frau / Mann".
The choice calls `avatar.show(id)` and sends `gender: "female" | "male"` with `/v1/speech`
(the field exists and is never sent; `tts-api/config/catalog.yaml` lists voices of both genders).
The figure and the voice then always match. With one character or the orb, the control is not shown
and `gender` stays `any`.

**The orb** keeps its four modes and its real loudness (`recorder.level`, `player.level`). It is
recoloured for the dark ground: core `--css-gradient-brand-light`, halo
`--css-color-surface-tint-cyan` at reduced opacity; `data-tone="serious"` (set today when
`style.tts.tone` is `serious`) flattens the core to `--css-color-surface-card`.

### 4.2 The sound

**One answer, one voice, shown as it happens.**

| Moment | What the customer hears | What Hören shows |
|---|---|---|
| The answer arrives | nothing yet: the audio is a second call (`/v1/speech`) | the sheet is already readable; state line "Stimme wird vorbereitet …" |
| First audio | the orb streams mp3 and starts on the first chunk; the avatar gets PCM with word timings | the caption (below); the sheet's listen control turns into "Stopp" |
| The end | | the disclosure line stays; the avatar nods; state "Bereit" |

- **The voice follows the answer.** `style.tts` (tone, professionalism, `safe_mode`) goes to
  `/v1/speech` with every answer, so an emergency is spoken seriously and a plain explanation
  warmly. The UI adds nothing; it must keep sending `result.style` unchanged, also on a replay.
- **Typed questions are spoken too** (existing): `speech_text` is empty for them, so the app reads
  `display_text` without its `[n]` markers and links (`speechTextOf`). Signed questions are never
  spoken.
- **Controls.**
  - Sound toggle on Hören (`settings.muted`), `aria-pressed`. Muting stops the audio at once.
  - **"Stopp"** on Hören while speaking (`CANCEL` in `speaking` leads to `idle`).
  - **"Antwort anhören"** on every sheet, the folded ones too: it calls the speaker again with that
    result (same text, locale, style, `trace_id`). One voice at a time: a new one stops the last
    (`Player.stop`).
  - Talking over the bot still interrupts it (barge-in).
- **Two short tones** for push-to-talk: one when recording starts, one when it ends, made with the
  existing Web Audio context (`voice/audio.ts`), silent when muted. A customer who is not looking
  at the screen knows the mic is open. This is UI only, no asset and no service.

**Caption.** While the bot speaks, the text being spoken stands under the avatar as a quotation.

- Spoken question: `speech_text`, the dialect rendering. The customer sees their dialect on Hören
  and Standard German with sources on Lesen, side by side.
- Typed question: the spoken text is the sheet's own text, so no caption repeats it; the state line
  says "Antwortet …".
- With the avatar, `/v1/speech` (`timed: true`) returns `words` and `wtimes`: the word being spoken
  is set in weight 500 and the caption scrolls with it. With the orb (stream, no timings) the
  caption stands still. With a voice that has no timings (`words: null`) it also stands still.
- 5 lines at most from 64em, 2 in the band, 1 in the strip.
- `aria-hidden="true"` while audio plays: the same content is on the sheet for screen readers.

**What was spoken, said plainly** (the brief: differences between dialects must be disclosed). One
line under the caption, from `speech_locale_used` against the chosen locale, and after the call from
`X-TTS-Locale-Spoken` (stream) or `locale` (timed), which also catches a tts-api fallback:

- "Gesprochen auf Baseldeutsch", or
- "Gesprochen auf Hochdeutsch statt Baseldeutsch" when the dialect rendering failed its checks or
  the voice fell back.
- When the answer has sources: "2 Quellen in der Antwort". The spoken text never reads sources out
  (answer-engine's `speech_format` check removes them), so the ear is told where they are.
- Muted or a signed turn: "Antwort als Text".

Labels come from `/v1/config` `locales[].label`, never from a table in the UI.

**State line** (`role="status"`), when nothing is spoken: "Ich höre zu …", "Verstehe …", then the
stage texts "Schütze persönliche Daten …", "Prüfe Sicherheit …", "Suche in den Quellen …"
(existing strings). From 5 s into a turn it adds the elapsed seconds, a client timer, honest about
a wait that can be long.

### 4.3 Voice panel

A chip on Hören ("Stimme: Basel") opens one small panel (`<details>`, as the settings menu today).
It replaces the header's single `<select>` of ids like `Basel-gsw-BS`.

| Control | Options | Stored as | Source |
|---|---|---|---|
| Sprache | Automatisch, Deutsch, Français, Italiano, English | `settings.locale` | `/v1/config` `locales[].language` |
| Mundart (only with Deutsch) | Hochdeutsch, then every `kind: dialect` locale by `label` (Basel, Bern, Wallis, Innerschweiz, Zürich, Aargau, Graubünden, Ostschweiz); bare `gsw` is left out (Speech-in only) | `settings.locale` (`de-CH` or `gsw-XX`) | `/v1/config` |
| Figur (only with two characters) | Frau, Mann | new `settings.character` | `findCharacters()` |
| Spracheingabe | "Erst prüfen, dann senden" / "Gedrückt halten, sofort senden" | `settings.talkMode` | existing |

- **No "automatic dialect" wording.** In the laptop setup (`STT_BACKEND=scribe-only`) the region
  comes from this picker, and `FACTS.md` forbids the claim. "Automatisch" exists for the *language*
  only. With Deutsch and no Mundart chosen the answer is spoken in Hochdeutsch, and the chip says so.
- Codes are stored and sent (`gsw-BS`); labels are shown.

## 5. Lesen: the sheet

Source files: `ui/conversation.ts`, `ui/answer-card.ts`. The container keeps `role="log"` and
`aria-live="polite"`.

### Empty state (no turn yet)

- `h1`: "Fragen zu Franchise, Selbstbehalt und Prämien" (the existing, unused `subtitle` string).
- One line: "Antworten mit Quellen von BAG und CSS. Sprechen, tippen oder gebärden Sie Ihre Frage."
- One disclosure line, small: "KI-Assistent. Persönliche Angaben werden aus dem Text entfernt,
  bevor er an das Sprachmodell geht." (True for the text path: privacy-filter runs first and on its
  failure nothing is forwarded, `orchestrator/policy.py`.)
- **Three starter questions** as plain buttons that send their text as a typed turn. They are static
  UI strings in `i18n.ts` (de, fr, it, en), not a backend feature; they cover the challenge's three
  cases: an explanation ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?"), the
  calculation ("Franchise 300, Arztrechnung 1000 Franken: was zahle ich?") and a limit
  ("Welche Franchise soll ich wählen?", which the bot answers with a hand-over, not a
  recommendation).
- Availability, from `/v1/config` `features` (fetched today, never read): a feature that is down is
  said here in one line with the reviewed text (`speech_in_unavailable`, `tts_unavailable`) and its
  dock button is disabled (section 8).

### A turn in progress

The sheet appears the moment the question is sent, with the question as its title:

```
┌─────────────────────────────────────────────────────┐
│ Franchise 300, Arztrechnung 1000: was zahle ich?    │
│                                          gesprochen │
│                                                     │
│  ✓  Persönliche Daten geschützt                     │   stage: privacy done
│  ●  Sicherheit wird geprüft …                       │   stage: guard running
│  ○  Quellen durchsuchen                             │   stage: answer waiting
│                                                     │
│  [ Abbrechen ]                                      │
└─────────────────────────────────────────────────────┘
```

- Rows are driven by the SSE `stage` events only: a row starts on its event and is ticked when the
  next event or the result arrives. No percentages, no estimated time.
- If privacy-filter fails, the orchestrator sends no further stage: the two rows below stay empty
  and the failure sheet replaces the list (section 8).
- "Abbrechen" aborts the fetch (`CANCEL` is accepted in `sending` and `answering`; the orchestrator
  writes a `cancelled` span). The sheet then folds to its question line, marked "abgebrochen".
- A new question or recording while busy still interrupts (barge-in, unchanged).

### A finished sheet

The result arrives as one event, so the answer appears whole. Order, top to bottom:

| # | Part | Field | Rule |
|---|---|---|---|
| 1 | Question | the text sent; `input_mode`; for sign: `glosses`, `edited` | via tag "gesprochen" / "gebärdet" (existing strings); none for typed. A signed question also shows its glosses (section 7) |
| 2 | Emergency button | `next_step.type == "emergency"` or `guard.verdict == "EMERGENCY"`; `guard.emergency_number` | first thing on the sheet, full width, `tel:` link, label from `next_step.label` ("Notruf 144") |
| 3 | Trust line, then the answer text | `citations`, `display_text` | "Belegt mit 2 Quellen: BAG, CSS"; paragraphs on blank lines; `[n]` becomes a numbered marker (see Sources below); `lang` = `language` |
| 4 | Uncertainty | `uncertainty` | a block with a left rule and the heading "Das weiss ich nicht sicher", in `.css-alert--warning` colours; not italic small print as today |
| 5 | Next step | `next_step{type,label}` | one button, label from the backend: `advisor`, `mycss`, `priminfo` are external links (the three URLs stay in one constant in `answer-card.ts`), `doctor` is a text line, `none` shows nothing |
| 6 | Sources | `citations[{n,title,url,publisher,section}]` | one full-width row per source (see Sources below) |
| 7 | Record line | `pii_found`, `citations.length`, `timings_ms.total` | small, one line: "Persönliche Angaben entfernt · 2 Quellen · Antwort nach 9,4 s". "Persönliche Angaben entfernt" only when `pii_found` is true; the source count only above 0 |
| 8 | Actions | `trace_id`, `session_id` | "Antwort anhören" (section 4.2; "Stopp" while it plays; not on a signed turn), "Details" (`trace.html?trace_id&session_id`, existing), "Nochmal" only when `failures` is not empty (existing) |

Fields used here for the first time: `pii_found`, `timings_ms`, `behaviour`, `config.features`.

### Sources: every claim one tap from its page

The challenge asks for sourced answers and the jury asked how trust is built, so citations are the
strongest element of the sheet after the answer itself. What the UI can rely on (answer-engine's
checks, `answer-engine/README.md`): a `[n]` marker only ever points at a listed source, only
sources that are marked in the text are returned, and one URL has one number. So every marker has
exactly one source and every source is used at least once.

```
 Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 (1). Zuerst zahlen Sie die Franchise
 von CHF 300, danach 10 % Selbstbehalt auf die restlichen CHF 700, also CHF 70 (1).

 Quellen
 ┌────────────────────────────────────────────────────────────────────────────┐
 │ (1)  Krankenversicherung: Prämien und Kostenbeteiligung               ↗    │
 │      BAG · Kostenbeteiligung · bag.admin.ch              2 Stellen         │
 └────────────────────────────────────────────────────────────────────────────┘
```

| Element | Rule | Source |
|---|---|---|
| **Trust line** above the answer text | "Belegt mit 2 Quellen: BAG, CSS", a link to the sources block. Publishers are the distinct `publisher` values, in order of first citation | `citations[].publisher` |
| **Marker** in the text | a numbered mark in the action colour, set on the baseline at the small size with a round outline, not a tiny superscript: readable at arm's length on a phone. `aria-label` "Quelle 1: <title>" | `[n]` in `display_text` (existing `withCitations`) |
| Marker, pointer or keyboard focus | a small **peek** opens at the marker: title, `publisher · section`, host. It is a preview, not a second link | `citations[n]` |
| Marker, click or tap | scrolls the source into view and marks its row for 2 s (existing anchor) | |
| **Source row** | a full-width row: number, title (weight 500), then `publisher · section · host`, an external-link icon. The whole row is one link, new tab, 2.75rem tall at least. `host` is `new URL(url).hostname` without `www.` | `title`, `url`, `publisher`, `section` |
| Source row, pointer or focus | its markers in the text light up, so the customer sees which sentences rest on it; the row says how often it is cited ("2 Stellen") | marker count per `n` |
| Language | the link goes to the page in the answer's language when one exists | `url` is already `url_in_lang` |
| **No source** | a normal answer (`ANSWER`, `CALCULATE`, `GUIDE`) with no citation says so in the trust line's place: "Ohne Quellenangabe". An absence is shown, never hidden | `citations.length == 0` |
| Blocked and failed sheets | no sources block and no trust line: reviewed texts cite nothing | `fallback`, `failures` |
| Folded turns | the row of an earlier turn shows its source count ("2 Quellen") | |
| The proof behind it | "Details" opens the trace, which lists the page ids that were retrieved and the checks that ran | `trace.html` |

Not shown, because the data does not reach the UI: a quoted passage, a publication date, a logo of
the publisher (section 12). No drawn look-alike of a BAG or CSS mark stands in for them; the
publisher is a word.

### Five tones

`toneOf()` in `answer-card.ts` gains one case (`clarify`). The texts always come from the backend
(`config/responses.yaml` through the `TurnResult`); the UI only chooses the frame.

| Tone | When | Frame | Avatar and voice (already in `style`) |
|---|---|---|---|
| **normal** | `ANSWER`, `CALCULATE`, `GUIDE` | white sheet, all eight parts | warm or neutral, gesture index or side |
| **clarify** | `behaviour == "CLARIFY"` | the text is set as a question at the question size, no sources block; the dock's field takes focus so the customer can answer at once | calm, shrug |
| **blocked** | `fallback` true (`PII_HANDOVER`, `MEDICAL_REFER`, `SCOPE_HANDOVER`, `REDIRECT`, `REFUSE`, `DISCLOSE`) | sheet on `--css-color-surface-tint-blue`, the next-step button is the sheet's main element | calm or serious, `safe_mode` |
| **failed** | `failures` not empty, or a turn that did not finish | `role="alert"`, `.css-alert--warning` colours, "Nochmal" | calm |
| **emergency** | see part 2 | top edge in `--css-color-status-error`, call button first, announced assertively | serious, hand up |

Precedence stays: emergency, failed, blocked, clarify, normal.

### Earlier turns

- When a new question is sent, the previous sheet folds into one row: the question, its via tag, and
  a tone mark (emergency and failed rows keep their colour).
- Rows are native `<details>`: opening one shows that sheet again in full, sources and actions
  included. No height animation.
- An emergency sheet does not fold while it is the latest emergency of the session: its call button
  stays reachable.
- "Neu beginnen" in the header clears the list and the server session (`DELETE /v1/sessions/{id}`,
  existing `newConversation`).

## 6. Fragen: the dock

Source files: `ui/input-bar.ts`, `voice/talk-input.ts`, `controller.ts`.

One bar, three ways in. **Exactly one filled button at a time**, and it is always the next thing to do:

| Dock state (machine state) | Field | Filled button | Other controls |
|---|---|---|---|
| Ready, field empty (`idle`) | placeholder "Frage eingeben …" | **Mikrofon** | Gebärden (outline) |
| Typing (`idle`, text present) | the text | **Frage senden** | Mikrofon (outline), Gebärden |
| Recording (`recording`) | replaced by the level bar, the seconds, the hint ("Zum Abbrechen wegschieben" or "Tippen zum Beenden") | **Mikrofon**, pressed, in the listening cyan | Esc cancels |
| Understanding (`transcribing`) | "Verstehe …" | none | Abbrechen |
| Review (`review`) | the transcript, editable, unsure words underlined; the read-back row above | **Frage senden** | Neu aufnehmen, Verwerfen |
| Busy (`sending`, `answering`) | empty, usable (barge-in) | none until text is typed | Mikrofon, Gebärden |
| Speaking (`speaking`) | empty, usable | **Mikrofon** | the Stopp button is on Hören |
| Error (`error`) | keeps what was typed | as Ready or Typing | |

### Voice in

- Gestures are unchanged: hold the mic or Space (push to talk), slide 96px away or press Esc to
  cancel; in review mode tap or Space toggles.
- **Recording limits, said on screen.** Speech-in accepts 0.3 to 60 s. Under 300 ms the existing
  hint shows ("Zum Sprechen die Taste gedrückt halten"). The seconds count up beside the level bar;
  from 50 s they are set in the warning colour and at 60 s the recording stops and is sent.
- **Review is the default.** `settings.talkMode` defaults to `review` for new visitors. Reason: on
  Swiss German the transcriber's word error rate is 35.8 % (`FACTS.md`), and "Confirm transcript" is
  layer 1 of the product's six layers. Push-to-talk with immediate send stays one tap away in the
  voice panel.
- **Numbers are always confirmed.** A transcript goes to review when the mode is review, or
  `needs_confirmation` is true (today's rule), **or `read_back.items` is not empty** (new): an
  amount or a negation changes the calculation, so the customer sees it before it is sent, even in
  push-to-talk mode.

### Review

```
 Zur Kontrolle   [Franchise 300 Franken]  [Arztrechnung 1000 Franken ⚠]  [«nicht»]
 Gehört als Basel (gewählt)
┌────────────────────────────────────────────────────────────────────────┐
│ Meine Franchise isch 300 Franke und d Rächnig vom Dokter 1000 …        │
│                       ‾‾‾                                ~~~~          │
└────────────────────────────────────────────────────────────────────────┘
 Unsichere Wörter sind unterstrichen.     [Verwerfen] [Neu aufnehmen] [Frage senden]
```

| Element | Field | Rule |
|---|---|---|
| Unsure words | `words[].flag` | `low`: wavy underline in the error colour; `check`: dotted underline in the warning colour. Two line styles, so the cue does not depend on colour. Existing mirror layer |
| Read-back badges | `read_back.items[]` | amount: `label` + `text`; negation: `«text»`. `confidence < 0.5`: warning badge with an icon (existing threshold). **New:** a tap on a badge selects its `text` in the field, so a wrong number is one tap and a few keys away |
| "Gehört als …" | `dialect.label`, `dialect.source`, `dialect.use_for_voice` | "Gehört als Basel (gewählt)" for `source: ui`; "Gehört als Basel" for `classifier`; nothing for `language` or `fallback`. If a dialect was heard but `use_for_voice` is false: "Die Antwort wird auf Hochdeutsch gesprochen." |
| Actions | machine events | Frage senden = `SEND`; Neu aufnehmen = `RECORD` (accepted in `review`); Verwerfen = `CANCEL` (`leaveReview`) |

### Keyboard in

Enter sends, Shift+Enter is a new line, Space outside a field holds to talk, Esc cancels a recording
or closes sign mode. All existing.

### Sign in

The Gebärden button (icon and word) opens sign mode (section 7). Disabled with a reason when
`features.sign` is false.

## 7. Gebärden: sign language as a full way in

Source files: `sign/panel.ts`, `sign/panel.css`; it mounts `sign-language/frontend`'s `Stage` and
`TranslateView` as they are. The backend is sign-api behind the orchestrator's relay
(`/api/v1/sign/*`).

Sign language is the third input of the demo, so it gets the same weight as the mic: a labelled
"Gebärden" button in the dock (icon and word from 37.5em, never an unlabelled icon), a line in the
empty state, and its own mode of the screen.

### The camera takes the avatar's seat

```
┌───────────────────────────────┬──────────────────────────────────────────────┐
│  GEBÄRDEN (DSGS)        [×]   │  LESEN                                       │
│  ┌─────────────────────────┐  │  ┌────────────────────────────────────────┐  │
│  │  camera, mirrored,      │  │  │ Was ist eine Franchise?       gebärdet │  │
│  │  hands and body drawn   │  │  │ Gebärden: FRANCHISE · WAS              │  │
│  │  as landmarks           │  │  │                                        │  │
│  │        [Aufnahme läuft] │  │  │ Die Franchise ist der Betrag, den …  ¹ │  │
│  └─────────────────────────┘  │  │ Quellen  1 …                           │  │
│  (Satz) Eine Gebärde  Buchst. │  └────────────────────────────────────────┘  │
│  [ Start ]                    │                                              │
│  FRANCHISE 82 %   WAS 64 %    │                                              │
│  ┌─────────────────────────┐  │                                              │
│  │ Was ist eine Franchise? │  │                                              │
│  └─────────────────────────┘  │                                              │
│  [Nochmals]     [Stimmt so]   │                                              │
│  ▸ Diese Gebärden kenne ich   │                                              │
└───────────────────────────────┴──────────────────────────────────────────────┘
```

- **From 64em the pane lies over Hören and stays open.** It is opened with `dialog.show()`
  (not modal), so the sheet beside it stays readable and its source links stay usable. After
  "Stimmt so" the answer appears on the right and the customer can sign the next question at once.
  Esc and the close button end sign mode and bring the avatar back. This is the one behaviour
  change in `panel.ts`: today the panel closes on every confirmed sentence.
- **Under 64em it fills the screen** (`showModal()`, as today) and closes on "Stimmt so", so the
  answer is seen.
- **The camera never records by itself.** Recording starts only after "Start"; in "Automatisch" it
  then begins when the hands appear and ends 1.2 s after they are lowered, 30 s at most
  (`TranslateView` recorder settings). The stage badge always says what is happening, with the
  existing texts: "Kamera aus", "Modelle laden …", "Kamera starten …", "Bereit",
  "Warte auf Hände …", "Aufnahme läuft". Only landmarks leave the browser (`POST /v1/sign-in` takes
  frames of pose, hand and face points), never video; the pane says so in one line under the
  camera: "Es werden nur Bewegungspunkte übertragen, kein Video."
- The title carries the sign language's label from `/v1/config` (`kind: sign`: "DSGS").

### The flow, with what exists

| Step | On screen | Source |
|---|---|---|
| Choose how | Satz, Eine Gebärde, Buchstabieren, each with its hint | `TranslateView` modes (`sentence`, `single`, `spell`) |
| Sign | the landmark overlay on the camera picture; the badge | `Stage`, `overlay.ts` |
| What was recognised | one chip per sign with its confidence; unsure under 60 %; "?" for an unknown sign; the alternatives on hover and focus | `signs[].gloss`, `confidence`, `alternatives` |
| Confirm | the composed German sentence in an editable field under "Habe ich Sie richtig verstanden?"; "Stimmt so" or "Nochmals"; warnings below | `text_de`, `warnings`; `needs_confirmation` is always true for sign input, so nothing is sent unconfirmed |
| Send | `sign-confirmed` becomes a turn with `input_mode: "sign"` | `controller.ts` |

### What the rework adds

1. **The sheet shows the signs.** A signed question carries its via tag "gebärdet" and, new, the
   recognised glosses under it ("Gebärden: FRANCHISE · WAS"), plus "korrigiert" when the customer
   edited the sentence. Both are in the `sign-confirmed` event (`glosses`, `edited`) and are dropped
   today.
2. **"Diese Gebärden kenne ich."** A `<details>` list from `GET /v1/sign/vocabulary` (relayed,
   never called by the app): the signs grouped by `topic` (conversation, questions, insurance,
   health, time), with the note that letters and digits can be spelled. A sign without recorded
   samples (`samples` is 0) is listed in the meta colour with "noch nicht trainiert", so nobody
   tries a sign the recogniser cannot know.
3. **"Gebärden antippen", the way in when the camera fails.** In the same list, tapping signs
   builds a gloss sequence shown as chips; "Satz bilden" sends it to `POST /v1/sign/compose`
   (relayed, never called by the app) and the sentence lands in the same confirm field. Recognition
   of a new signer fails often (sign-api is a nearest-neighbour recogniser over a small sample set);
   with this the demo never dead-ends. Built in `sign/panel.ts` on the existing `SignApi` client.
4. **The answer is made for the eye.** A signed turn is answered as text only (existing rule).
   During the wait the three checks on the sheet are the feedback; nothing depends on sound. Hören
   (when the pane is closed) says "Antwort als Text".
5. **Availability.** `features.sign` false disables the button with the reviewed
   `service_unavailable` text; a failed call inside the pane shows the view's own error line.

Kept as it is and named as limits: the view's own strings are German only (DSGS is the sign
language of German-speaking Switzerland); MediaPipe loads its models from two external hosts on the
first "Start"; an emergency sheet offers a phone call, which the UI cannot replace for a deaf
customer.

## 8. Limits and failures

Every state below exists in the failure matrix (`orchestrator/README.md`) and has a reviewed text
in `config/responses.yaml`. The UI adds no wording of its own for a failure.

| What happens | How the UI knows | What the customer sees |
|---|---|---|
| Speech-in is down | `features.voice` false at load; 503 `speech_in_unavailable` on a try | Mic disabled with the reviewed text as its hint; typing and signing work |
| The recording was not understood | 422 `not_understood` | The reviewed text in the dock's hint line; the dock returns to Ready |
| No microphone permission | `getUserMedia` rejects | Existing `micDenied` line; the field takes focus |
| privacy-filter is down | result with `failures`, template `service_unavailable` | Failed sheet, "Nochmal"; the progress list stopped at row 1 |
| guardrails is down | result: `HANDOVER` | Blocked sheet with the advisor step |
| Apertus or knowledge-api is down | result: `error` template | Blocked sheet with the advisor step |
| The checks rejected the answer | result: `checks_failed` template | Blocked sheet; nothing unchecked is shown |
| answer-engine is down, a circuit is open, or the 60 s deadline passed | `event: error` with `kind`, or HTTP 502/503 | Failed sheet, "Nochmal", "Details" when a `trace_id` came back |
| tts-api is down | `features.speech_out` false; 503 `tts_unavailable` | The sheet stays; Hören says the reviewed text once and "Antwort als Text" |
| The dialect rendering failed its checks | `speech_locale_used` is `de-CH` | "Gesprochen auf Hochdeutsch statt …" (section 4.2) |
| The orchestrator is unreachable | fetch fails | Failed sheet with the built-in text (`virtual:responses`, existing) |

**Availability stays current.** `/v1/config` is fetched at load (today) and again after any failed
call, so a disabled button comes back without a reload.

## 9. Motion

Motion shows a state or real data, nothing else. Durations and easings are the tokens'
(`motion.css`); `--css-motion-multiplier` already turns them off under `prefers-reduced-motion`.

| What moves | Why | How |
|---|---|---|
| The avatar or the orb | listening, thinking, speaking | section 4.1; the avatar's own body language, the orb's loudness |
| The caption's current word | where the voice is | weight change only, when word timings exist |
| A progress row | a stage started or finished | the mark changes, opacity only, short duration |
| A new sheet | the answer is here | once: opacity and a small rise, medium duration, decelerate easing |
| Buttons | they answer the pointer | the tokens' hover and pressed shadows; press scales slightly |
| The mic while recording | recording is on | the level bar follows `recorder.level` |
| A cited source row | where the link landed | background tint for 2 s, then back |

Never: typed-out answers (the text arrives in one event; streaming it would be a fake), skeleton
shimmer, reveals on scroll, bouncing easings (`hover-bounce`, `bounce` stay unused here), animated
height (rows fold at once), a focus ring that animates.

## 10. Accessibility

Kept: keyboard for everything, `role="log"` on the turns, `role="status"` on the state line, focus
rings from `--css-color-border-focus`, labelled icon buttons, reduced motion.

Added by this concept:

- **Captions for the audio** (section 4.2), "Antwort anhören" to replay it, and tones that mark
  the start and end of a recording.
- **A whole path without sound** (section 7): sign in, text out, visual progress.
- **Targets of 2.75rem or more** for every dock and Hören control; the header's icon buttons too.
- **No cue by colour alone:** underline styles for unsure words, an icon on warning badges, words on
  every tone ("Notruf 144", "Nochmal").
- **Announcements:** stage texts through the one status line (polite); a failed or emergency sheet
  through `role="alert"`; the caption is hidden from screen readers while audio plays.
- **Focus:** stays in the dock after an answer; moves to the field on a clarify sheet; returns to
  the Gebärden button when sign mode closes.
- **Text contrast:** `--css-color-text-muted` is not used for text (section 3).
- **`html lang`** follows the UI language (existing); each sheet carries `lang` of its answer.

## 11. Implementation

Each step ends with `pnpm build` (token lint, `tsc`, build) and `pnpm test:e2e` green. No step needs
a backend change.

| Step | What | Files |
|---|---|---|
| 0. Demo assets | Put `female.glb`, `male.glb` (or `mpfb.glb`) and `idle.fbx` in place (section 4.1); without them every avatar step can only be checked on the orb | `avatar/web/avatars/`, `avatar/web/animations/` |
| 1. Frame | Three-row grid (header, Hören + Lesen, dock), 64em switch, Hören on the dark ground, orb recoloured, purple removed (`css-btn--ai` to `.css-btn`, status colours) | `main.ts` (mount), `ui/app.css`, `avatar/orb.css`, `ui/header.ts` (reduced to brand, "KI", Neu beginnen) |
| 2. Sheet | Turns as sheets with a question title; folding into `<details>` rows; uncertainty block; record line; the `clarify` tone | `ui/conversation.ts`, `ui/answer-card.ts`, `ui/i18n.ts` |
| 2b. Sources | Trust line; numbered markers with the peek; full-width source rows with host and count; marker and row light each other up; "Ohne Quellenangabe" | `ui/answer-card.ts`, `ui/app.css` |
| 3. Progress | The pending sheet with three stage rows and "Abbrechen"; elapsed seconds on the state line | `ui/conversation.ts`, `controller.ts` (a `cancel()` that aborts and sends `CANCEL`), `main.ts` |
| 4. Dock | One filled button per state; recording view with level, seconds, the 60 s stop; review actions; badge tap selects text; the `read_back.items` review rule; "Gehört als …" | `ui/input-bar.ts`, `voice/talk-input.ts`, `voice/recorder.ts`, `controller.ts`, `ui/settings.ts` (default `review`) |
| 5. Sound | "Stimme wird vorbereitet …"; caption with the spoken word marked when timings exist; the spoken-variety and sources lines (`X-TTS-Locale-Spoken`, timed `locale`); "Antwort anhören" / "Stopp" per sheet; the two recording tones | `voice/speaker.ts`, `voice/playback.ts` (a start callback), `voice/audio.ts`, `controller.ts` (replay through `Speaker.say`), `api/client.ts`, `api/types.ts` |
| 5b. Avatar | The pane's staging and the 12rem band; loading line and `wave()`; greeting as first caption; `style.later`; Figur with `show(id)` and `gender`; the test that pins `behaviour` | `avatar/adapter.ts`, `avatar/types.ts`, `main.ts`, `ui/settings.ts`, `ui/app.css` |
| 5c. Voice panel | The chip with Sprache, Mundart, Figur, Spracheingabe; sound toggle and Stopp on Hören | new `ui/voice-panel.ts`, `ui/header.ts` |
| 6. Availability | Read `features`; disable controls with their reviewed text; refetch `/v1/config` after a failure | `main.ts`, `api/client.ts`, `ui/input-bar.ts` |
| 7. Sign mode | Dialog over Hören from 64em, open across turns (`show()`), full screen below (`showModal()`); glosses and "korrigiert" on the sheet; the landmarks-only line; vocabulary list; "Gebärden antippen" through `/v1/sign/compose`; labelled dock button | `sign/panel.ts`, `sign/panel.css`, `controller.ts`, `ui/conversation.ts`, `ui/input-bar.ts` |
| 8. Empty state | Heading, line, disclosure, three starter questions in four languages | `ui/conversation.ts`, `ui/i18n.ts` |
| 9. Trace page | Same grounds, type and sheet frame; no structural change | `trace/trace.css` |
| 10. Docs and tests | Update the README's "What it does" and code map; e2e below | `README.md`, `e2e/` |

**Unchanged:** `state/machine.ts` (every transition this concept uses is already in its table),
`api/sse.ts`, `api/errors.ts`, `plugins/`, `avatar/web/*`, `sign-language/frontend/*`, the
orchestrator and every service. Three relayed calls are used for the first time:
`GET /v1/sign/vocabulary`, `POST /v1/sign/compose`, and `gender` on `POST /v1/speech`.

**New strings** (`i18n.ts`, all four languages): the starter questions, the empty-state line and
disclosure, "Abbrechen", "abgebrochen", "Stopp", "Neu aufnehmen", "Verwerfen", "Antwort anhören",
"Das weiss ich nicht sicher", the record-line parts, "Gehört als", "gewählt", "Gesprochen auf",
"statt", "Antwort als Text", "Stimme", "Mundart", "Hochdeutsch", the four language names,
"Diese Gebärden kenne ich", "noch nicht trainiert", "Gebärden antippen", "Satz bilden",
"Gebärden", "korrigiert", "Es werden nur Bewegungspunkte übertragen, kein Video.", "Belegt mit",
"Ohne Quellenangabe", "Stellen", "Stimme wird vorbereitet …", "in der Antwort", "Figur", "Frau",
"Mann". Existing unused keys get a use: `subtitle`, `avatarLoading`. Remove
`youSaid` and `emergencyCall` if still unused after step 2.

**End-to-end tests** (`e2e/app.spec.ts`, against the fake orchestrator):

- Existing assertions keep their selectors where possible (`article.answer`, `.answer__text`,
  `sup.cite a`, `ol.sources > li`, `data-tone`, `body[data-state]`). The test that reads a second
  card after a failed one must open the folded row or address the current sheet.
- New: the three stage rows tick in order; "Abbrechen" ends the turn and the next question is
  answered; a transcript with a `read_back` item goes to review in push-to-talk mode; a result with
  `speech_locale_used: "de-CH"` for a `gsw-BS` turn shows the Hochdeutsch line; `features.voice:
  false` disables the mic; a `CLARIFY` result focuses the field; an emergency sheet does not fold.
- Sources: the trust line names the fixture's publishers; each marker's peek shows its source's
  title; a source row shows its host and its count; a normal answer without citations shows "Ohne
  Quellenangabe".
- Sound: "Antwort anhören" on a folded sheet makes one `/v1/speech` call with that sheet's text,
  locale and style, and a second one stops the first; a muted app makes none.
- Sign: a `sign-confirmed` event produces a sheet with its glosses and no `/v1/speech` call; tapped
  signs call `/v1/sign/compose` and fill the confirm field.
- Avatar (with a fake avatar object): each `TurnResult.style` reaches `speak()` with its mood,
  gesture and behaviour; Figur "Mann" calls `show("m")` and sends `gender: "male"`.

**Done when:**

1. A spoken Swiss German question shows: the transcript to confirm with its amounts, three checks
   during the wait, the answer with its trust line and numbered sources, the uncertainty when there
   is one, a next step, the dialect caption, and which variety was spoken.
2. With the model files in place, the avatar listens, thinks, and speaks with lip sync, and an
   emergency answer looks and sounds different from an explanation.
3. A question signed in DSGS, or tapped from the vocabulary, is confirmed, sent, and answered as
   text with its sources, without leaving sign mode on a desktop.
4. Each row of section 8 can be produced with `make dev` by stopping one service
   (`python3 scripts/dev.py <name>` brings it back) and shows its designed state.
5. The screen holds at 360, 600, 840, 1024 and 1440px wide without sideways scrolling, and every
   control is reachable by keyboard.
6. `pnpm build` and `pnpm test:e2e` pass.

## 12. Not in this concept

These would be good on screen and the UI has no data for them today. They are named so nobody
builds a fake.

| Idea | Why not now | What it would take |
|---|---|---|
| A calculation breakdown (franchise part, co-payment, cap, assumptions, warnings) | answer-engine returns `numbers.calculator`; the orchestrator drops it from `TurnResult` | relay `numbers` in `orchestrator/models.py` and `pipeline.py` |
| A quoted passage, a date or a publisher logo under each source | citations carry title, url, publisher, section only | pass `text`, `updated_at` from knowledge-api's `Passage` |
| Suggested follow-up questions | no such field; `follow_up_question` exists for `CLARIFY` only | an answer-engine feature |
| The answer appearing word by word | the result is one SSE event | token streaming end to end |
| "Dialect recognised automatically" | in the laptop setup the region comes from the picker | the dialect classifier on the GPU box |
| Spoken sources ("laut BAG …") | answer-engine removes citations from `speech_text` | a spoken-attribution rule in answer-engine |
| The avatar signing the answer back | the avatar has no signing; sign language is input only (`kind: sign`) | a signing avatar |
| Lip-accurate mouth shapes | tts-api returns word timings, no visemes | a viseme source |
| A dark theme | the tokens define no dark values | a token set |
| A myCSS login, saved history, real customer data | out of the challenge's scope (no real data) | product work |
