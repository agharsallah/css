# web

The voicebot app, "Hören, Lesen, Fragen" (design: [UI_CONCEPT.md](UI_CONCEPT.md)): one screen with **Hören** (the
avatar on a dark ground, what it says, its voice), **Lesen** (one sheet per question, the only part that scrolls) and
**Fragen** (the dock: one field, one filled button). From 64em Hören and Lesen sit side by side (2fr / 3fr); below,
Hören is a strip under the header (a 12rem band, foldable, when the 2D or 3D avatar runs). It works with voice, keyboard
and sign language. The browser talks **only** to the orchestrator (`/api/*`).

```
dock ──▶ /api/v1/transcribe (voice) ──▶ /api/v1/turn (SSE: privacy → guard → answer → result) ──▶ sheet (Lesen)
                                                                    └──▶ /api/v1/speech (audio, second call) ──▶ Hören
sign panel ──▶ /api/v1/sign/* (sign-api relay) ──▶ sign-confirmed ──▶ /api/v1/turn (input_mode: sign, text only)
```

## Run it

```sh
cd web
pnpm install                # the repo is one pnpm workspace (pnpm-workspace.yaml at the root)
pnpm dev                    # http://localhost:5180, /api -> the orchestrator (default http://127.0.0.1:8060)
pnpm build                  # token lint + typecheck (tsc) + production build in dist/ (index.html, trace.html, hidden.html)
pnpm test:e2e               # UI smoke tests in the system Chrome against a faked orchestrator (no service needed)
```

| Variable | Default | |
|---|---|---|
| `WEB_API_PROXY_TARGET` | `http://127.0.0.1:8060` | where `/api` goes (dev and preview) |
| `WEB_PORT` | `5180` | dev / preview port |
| `WEB_MOCK_TRANSCRIBE` | unset | `1`: the dev-only transcribe fake below (`pnpm dev:mock`) |
| `CSS_RESPONSES_FILE` | unset | a `config/responses.yaml` overlay, as for the services (build time) |

**Trying voice without Speech-in** (its models run on Hugging Face Jobs, not on a laptop): `pnpm dev:mock` adds a
fake of `POST /api/v1/transcribe` (`dev/mock-transcribe.ts`; `apply: "serve"`, never in a build). Script the next
transcript, then record as usual; with nothing scripted the request goes to the real orchestrator:

```sh
curl -s localhost:5180/__mock/transcribe -H 'Content-Type: application/json' \
     -d '{"text": "Meine Franchise ist ~300 Franken", "locale": "gsw-BS", "language": "de", "needs_confirmation": true}'
```

`~word` = a low-confidence word, `?word` = a word to check (underlined in review). `GET /__mock/transcribe` shows
what is queued and the recordings received (size and type).

## What it does

- **Empty state**: what the bot is for, the AI disclosure, three starter questions, and a line per service that is
  down (`/v1/config` features; refetched after a failure).
- **The sheet** (one per question, `ui/answer-card.ts`): while the turn runs, the question, three rows that tick
  with the SSE `stage` events (Persönliche Daten schützen, Sicherheit prüfen, Quellen durchsuchen) and "Abbrechen".
  Then, in this order: the emergency call (`tel:`, e.g. "Notruf 144"), the trust line ("Belegt mit 2 Quellen: BAG,
  CSS") or "Ohne Quellenangabe", the text with numbered markers (hover/focus: a peek with title, publisher, host; a
  tap jumps to the source row and marks it), "Das weiss ich nicht sicher", the next step, the sources (one row per
  source: title, publisher · section · host, how many places cite it), the record line (personal data removed,
  sources, answer time) and the actions (Antwort anhören, Nochmal, Details = `trace.html`). Five tones: emergency,
  failed, blocked, clarify, normal. A new question folds the previous sheet into a `<details>` row (an emergency
  stays open). "Neu beginnen" in the header ends the session (`DELETE /v1/sessions/{id}`).
- **The dock** (`ui/input-bar.ts`): typing always works (Enter sends, Shift+Enter is a new line). **Review first**
  (default): tap the mic, tap to stop; the transcript lands in the field with the unsure words underlined (two
  styles), the amounts and negations to check (`read_back.items`) as badges above (a tap selects them in the
  field), the dialect widget and Verwerfen / Neu aufnehmen / Frage senden. **Push to talk** (voice panel): hold the
  button or Space, release to send; a transcript with `needs_confirmation` or `read_back.items` still goes to
  review. Recording shows the level and seconds, warns at 50 s, stops at 60 s. One filled button per state.
- **Hören** (`ui/hoeren.ts`): the state, the caption of what is said (`speech_text`, the current word marked with
  the timings; none for typed questions), the variety that speaks ("Gesprochen auf Hochdeutsch statt Mundart
  (Basel)", from the TTS reply), "Stimme wird vorbereitet …", "Stopp", the mute toggle, and the voice chip.
- **Voice panel** (`ui/voice-panel.ts`): Sprache (Automatisch or a language), Mundart (the Swiss German regions of
  `config/locales.yaml`), Figur (Lea, Chloé, Luca; 3D: Frau, Mann; the character's gender is sent as `gender` to `/v1/speech`), Spracheingabe
  (review first or push to talk). A picked locale goes to Speech-in and to `/v1/turn` as `locale`. With
  Automatisch the chip names the region Speech-in found in this conversation ("Automatisch (Bern)").
- **Dialect widget** (`ui/dialect-chip.ts`): which Swiss German region the answer's voice will use, shown in review
  (above the field) and in the head of a spoken turn's sheet. It says "Bärndütsch erkannt" with a three-bar
  confidence cue (Speech-in's `dialect.source` `text` or `classifier`: a validated region above 0.7; "sicher" from
  0.85), "Schweizerdeutsch – Region?" when the region is unknown (`gsw`; Speech-in's `dialect.suggested`, else the
  region detected earlier in the conversation, is checked and tagged "Vorschlag" in the menu, never used for the
  voice), "Bärndütsch gewählt" or "Hochdeutsch gewählt" after a choice. A menu button (`aria-haspopup="menu"`,
  `menuitemradio` rows, 44 px targets; arrows, Home/End, Enter/Space, Escape back to the button) lists Hochdeutsch
  and every dialect of `/v1/config` by its own name (`name` before " (", the region beside it), plus "Automatisch
  erkennen" once something was chosen. A choice is the session's dialect: `settings.locale` (localStorage), sent as
  the picker hint to Speech-in and as the turn's `locale`, so no later detection overrides it. In review it also
  changes this turn (`dialect: {locale, confidence: 1, source: "user"}`); on a sheet it offers "Auf Baseldytsch
  anhören": `POST /v1/respeak` with the answer's `speech_text_standard`, then `/v1/speech` with the returned
  `trace_id` (the dialect voice), and "Antwort anhören" replays that version. Typed turns show no widget, only a
  quiet "Mundart: Baseldytsch" when one was picked. Detection is often unsure on real speech: correcting is one
  tap (see [detection-transcription/README.md](../detection-transcription/README.md) for the scores).
- **Visual card** (`ui/answer-card.ts`, renderer from `extra_generation/web`, workspace package
  `extra-generation-web`): when the turn offers `visual: {form, rule}`, the sheet shows a quiet placeholder under
  the text ("Grafik wird erstellt …") and calls `POST /v1/visual` while the speech starts; the reply's Visual JSON is
  drawn with `renderVisual()` (validated, tokens only). `ok: false`, an error or a 404 removes the placeholder: the
  answer stands alone, no message. The call is not aborted by a new question (the folded sheet still gets its
  picture). No offer, no slot.
- **Speech**: the text is shown first; the audio is a second call. One voice at a time: a new question, "Stopp",
  or another sheet's "Antwort anhören" stops the one playing. Muted: no speech call, no recording tones.
  tts-api down: the answer stays as text, with one short notice.
- **Sign language** (`sign/panel.ts`): "Gebärden" opens a dialog over Hören from 64em (stays open across turns),
  full screen below. It mounts sign-language/frontend's camera stage and "Übersetzen" view (its `SignApi` pointed
  at `/api/v1/sign`), plus the signs it knows by topic (`/v1/sign/vocabulary`, untrained ones marked) and "Gebärden
  antippen" (tapped signs -> `/v1/sign/compose` -> a sentence to confirm). On `sign-confirmed` the sentence is sent
  with `input_mode: "sign"`; the sheet shows the glosses (and "korrigiert"); the answer is text only. The 3D
  avatar "signs" it meanwhile (a demo: standard two-handed hand shapes, ~0.4 s a word within 3-14 s, no call) and
  the pane steps aside until it is done; "Gebärden" brings the camera back sooner. The orb changes nothing.
- **`/hidden`** (`hidden.html`, `src/hidden/`; not linked): the avatar dances, full figure, to a groove made in the
  browser with WebAudio ("Musik an", Space). Figure and camera switches. No orchestrator call.
- **Avatar**: the 2D avatar (`avatar/2d/`, the character sheet's portraits animated in SVG by code, in the main
  chunk plus one ~65 kB WebP per character: no model file, no WebGL) shows at once, waves and shows its greeting: Lea, Chloé or Luca. It plays each answer's timed speech itself,
  lip-synced (letter timings + loudness); the face follows the answer (`style.avatar`, `style.tts.tone` and the
  label: EMERGENCY concerned, SCOPE_HANDOVER apologetic, REFUSE serious, ...), with its gesture and a later one on long answers. States:
  listen (nods on the customer's pauses), think, speak, idle (breathing, blinks, glances). The 3D avatar only on
  **`?avatar=3d`**: if a model file exists (`avatar/web/avatars/*.glb`, served at `/avatars/` by
  `plugins/avatar-files.ts`) and WebGL works, `avatar/web/avatar.js` (a lazy chunk) loads after first paint (a
  progress line in Hören) and waves when it takes over; else the voice orb stays.
- **Barge-in**: a new recording or Send aborts whatever is in flight (the turn's fetch, the audio, the avatar).
- **Errors**: every failure shows a message from `config/responses.yaml` (in the `TurnResult`, or
  `virtual:responses` when the orchestrator is unreachable), with "Nochmal" where trying again can help. The input
  stays usable. No English error or stack trace on screen.
- **Accessibility**: everything by keyboard, `role=log` + `aria-live` on the conversation, `role=status` on Hören's
  state, `role=alert` on emergency and failed sheets, 2.75rem targets, labelled icon buttons, focus rings from the
  tokens, the caption hidden from screen readers while it plays (the sheet holds the text), `prefers-reduced-motion`
  respected.

## Audit page: `trace.html`

A second page of the same build (same tokens, same API client), for the team: who answered what, how, how fast.

- `trace.html?trace_id=<id>` (`GET /api/v1/traces/{id}`): the turn's verdict, label, behaviour, template used,
  checks, tokens of every model call, Apertus calls, failed steps; then a **waterfall** of its spans on one time
  line (`speech_in`, `privacy`, `guardrails`, `answer` with `answer.understand`, `answer.retrieve`,
  `answer.compose` and its tool calls `answer.tool.*`, `answer.dialect`, `tts`): children indented under their
  parent, per span its ms, ok or error kind, model, tokens, tool calls (counts and page ids), verdict, checks,
  template, and the rest of its detail behind "Details". answer-engine's steps are placed on its own clock (their
  `start_ms` counts from their top-level span's start, tool calls included).
- `trace.html?session_id=<id>` (`GET /api/v1/traces?session_id=`): the conversation's turns, newest first; each is a
  link that opens its waterfall in place (history keeps the address; Back works). The app's "Details" link opens
  `trace.html?trace_id=<id>&session_id=<sid>`: the list with that turn open.
- Masked text only, as the trace holds it, and always as text (never as HTML). Failures show reviewed texts
  (`config/responses.yaml`), an unknown trace says so.

## Tests

`pnpm test:e2e` (Playwright, `playwright.config.ts`) starts its own dev server on :5199 (`WEB_E2E_PORT`) whose `/api`
proxy points at a closed port, and fakes the orchestrator by intercepting `/api/*` (`e2e/fake-orchestrator.ts`).
Fixtures (`e2e/fixtures.ts`) follow the real `TurnResult` and trace contracts; reviewed texts come from
`config/responses.yaml`, locales from `config/locales.yaml`. It uses the installed Chrome (`channel: "chrome"`): no
browser download, a fake microphone (Chrome's fake media device). Checked: the sheet shows exactly the result's
numbers and numbered sources; the three checks tick in order; cancelling a pending turn; EMERGENCY shows the
`tel:144` button and does not fold; a failed step (or a turn that does not finish) shows its message and the next
question is answered; the trust line, peeks, source rows and markers; CLARIFY focuses the field; one filled button;
`features.voice` false; a voice transcript with amounts goes to review (badges, flags, the dialect widget); the
dialect widget (a detected region in review and on the sheet, sent as the turn's hint; unsure preselects the
suggestion; a correction re-speaks the answer, becomes the next turn's hint and speech locale, and typed turns only
note it; keyboard only); Hören's
variety line; replay on a folded sheet and one voice at a time; muted = no speech call; a signed sentence (glosses,
text only, dialog stays open); tapped signs composed; the avatar's style, label, later gesture and Figur (with a
fake `avatar.js`); `trace.html` shows a trace's spans in time-line order and a session's turns. Every test also asserts the
page made no request the fake did not expect. `E2E_SHOTS_DIR=<dir>` saves screenshots of the audit page.

## Code map

```
src/
  main.ts            wires the modules, mounts the layout, loads /v1/config, starts the avatar upgrade
  controller.ts      user actions -> state machine -> orchestrator calls -> screen, audio, avatar; barge-in
  state/machine.ts   the one state machine: idle → recording → transcribing → review → sending → answering
                     → speaking → idle, plus error (pure, no DOM)
  api/               client.ts (typed orchestrator client, AbortSignal everywhere), sse.ts (SSE parser over
                     fetch), errors.ts (ApiFailure: one place for failures), messages.ts (localized failure texts),
                     types.ts (the contract)
  ui/editorial.css   the look (Swiss editorial) on top of app.css: large light type, hairlines, numbered rows and
                     sheets, the 2D avatar's light stage (full height from 64em), one floating dock, an entrance
                     once; app.css keeps the structure and the states
  ui/                header (brand, KI, Neu beginnen), hoeren (avatar, state, caption, spoken variety, Stopp, mute),
                     voice-panel (Sprache, Mundart, Figur, Spracheingabe), conversation (Lesen: empty state, sheets,
                     folding), answer-card (the sheet: stages, parts, sources, tones, visual card), input-bar (the dock: field,
                     review, recording), dialect-chip (the dialect widget), settings (localStorage), i18n (the screen's own words, de/fr/it/en), dom
                     (h(), icons), app.css (the layout)
  voice/             recorder (MediaRecorder), talk-input (push-to-talk / review gestures, Space), playback
                     (streamed mp3, stop), speaker (which speech call, avatar or orb), audio (context, level meter,
                     recording tones)
  avatar/            adapter (2D by default; 3D on ?avatar=3d; the orb as the fallback), orb (+ orb.css), types
  sign/              panel (lazy: sign-language/frontend's Stage + TranslateView in a dialog, vocabulary by topic,
                     tapped signs -> compose)
  trace/             trace.html: main (routing, loading), model (spans -> waterfall rows, facts; pure),
                     turn-view, session-view, text (the page's words), trace.css
e2e/                 Playwright smoke tests, the fake orchestrator, contract fixtures
plugins/             responses.ts (virtual:responses from config/responses.yaml), avatar-files.ts (/avatars/)
dev/                 mock-transcribe.ts (dev only)
scripts/             check-tokens.mjs (no colour or spacing literals in src/: part of `pnpm build`)
```

- **Fast first paint**: the main chunk is about 43 kB gzip, the 2D avatar included. three.js + TalkingHead (the 3D
  avatar, about 250 kB gzip, plus its .glb files) and MediaPipe (the sign panel) are separate chunks, loaded only
  when used.
- **Messages from one place**: the failure texts the UI shows on its own (`service_unavailable`,
  `speech_in_unavailable`, `not_understood`, `tts_unavailable`) are read from `config/responses.yaml` at build time
  (`virtual:responses`), so they also show when the orchestrator is unreachable. Every other message comes in the
  `TurnResult`, already localized.
- **Tokens only**: colours, spacing, radii, shadows and motion come from `ui-design-token` (`--css-*`, `.css-btn`,
  `.css-card`, `.css-badge`, `.css-alert`). No purple: the AI gradient and `css-btn--ai` are not used.
- The audit page of a turn ("Details") is `trace.html` (above); the raw record stays at `/api/v1/traces/{id}`.
