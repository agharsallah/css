# web

The voicebot app: one screen with the avatar (left), the conversation (right) and one input bar (bottom).
It works with voice, keyboard and sign language. The browser talks **only** to the orchestrator (`/api/*`).

```
input bar ──▶ /api/v1/transcribe (voice) ──▶ /api/v1/turn (SSE: privacy → guard → answer → result) ──▶ answer card
                                                                    └──▶ /api/v1/speech (audio, second call) ──▶ avatar
sign panel ──▶ /api/v1/sign/* (sign-api relay) ──▶ sign-confirmed ──▶ /api/v1/turn (input_mode: sign, text only)
```

## Run it

```sh
cd web
pnpm install                # the repo is one pnpm workspace (pnpm-workspace.yaml at the root)
pnpm dev                    # http://localhost:5180, /api -> the orchestrator (default http://127.0.0.1:8060)
pnpm build                  # token lint + typecheck (tsc) + production build in dist/ (index.html, trace.html)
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

- **Typing** always works (Enter sends, Shift+Enter is a new line).
- **Push to talk** (default): hold the mic button or Space, release to send; slide away (or Escape) to cancel. The
  transcript is sent on its own and shown as the user's bubble, unless Speech-in says `needs_confirmation`: then
  it goes to review.
- **Review first** (settings): tap to record, tap to stop; the transcript lands in the text field, still editable,
  with the unsure words (`words[].flag`) underlined and the amounts and negations to check (`read_back`) above it.
- **Locale picker** (`/v1/config`): "Automatic" uses the detected dialect; a picked locale wins (sent to Speech-in as
  `dialect`/`lang` and to `/v1/turn` as `locale`).
- **Sign language**: the hand button opens a panel with sign-language/frontend's camera stage and "Übersetzen" view
  (its `SignApi` pointed at `/api/v1/sign`). On `sign-confirmed` the sentence is sent with `input_mode: "sign"`;
  the answer is shown as text, no audio.
- **Answer card**: the text with numbered sources, the uncertainty note, the next step (an emergency is a red
  `tel:` button, e.g. "Notruf 144"), "Details" (the turn's audit page, `trace.html`), "Nochmal" when a step failed.
- **Speech**: the text is shown first; the audio is a second call. The voice orb plays the mp3 stream as it arrives
  (MediaSource); the 3D avatar gets PCM + word timings (`timed: true`) for lip sync. Typed questions come back
  without `speech_text` (answer-engine skips the spoken rendering): then the screen text is read, without its
  citation markers. Mute button in the header. tts-api down: the answer stays as text, with one short notice.
- **Barge-in**: a new recording or Send aborts whatever is in flight (the turn's fetch, so the orchestrator cancels
  its downstream calls; the audio; the avatar).
- **Errors**: every failure shows a message from `config/responses.yaml` in the conversation's language, with
  "Nochmal" where trying again can help. The input stays usable. No English error or stack trace on screen.
- **Avatar**: the voice orb shows at once. If a model file exists (`avatar/web/avatars/*.glb`, served at
  `/avatars/` by `plugins/avatar-files.ts`) and WebGL works, the 3D avatar (`avatar/web/avatar.js`, a lazy chunk with
  three.js) is loaded after first paint and takes over. States: listen (recording), think (privacy, guard, answer),
  speak (with `style.avatar` mood and gesture), idle.
- **Accessibility**: everything by keyboard, `role=log` + `aria-live` on the conversation, `role=status` on the
  state line, focus rings from the tokens, `prefers-reduced-motion` respected, labelled icon buttons.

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
browser download. Checked: the answer card shows exactly the result's numbers and numbered sources, EMERGENCY shows
the `tel:144` button, a failed step (or a turn that does not finish) shows its message and the next question is
answered, `trace.html` shows a trace's spans in time-line order and a session's turns. Every test also asserts the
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
  ui/                header (locale picker, mute, settings), conversation, answer-card, input-bar (review mirror),
                     settings (localStorage), i18n (the screen's own words, de/fr/it/en), dom, app.css
  voice/             recorder (MediaRecorder), talk-input (push-to-talk / review gestures, Space), playback
                     (streamed mp3, stop), speaker (which speech call, avatar or orb), audio (context, level meter)
  avatar/            adapter (orb first, 3D when available), orb (+ orb.css), types
  sign/              panel (lazy: mounts sign-language/frontend's Stage + TranslateView in a dialog)
  trace/             trace.html: main (routing, loading), model (spans -> waterfall rows, facts; pure),
                     turn-view, session-view, text (the page's words), trace.css
e2e/                 Playwright smoke tests, the fake orchestrator, contract fixtures
plugins/             responses.ts (virtual:responses from config/responses.yaml), avatar-files.ts (/avatars/)
dev/                 mock-transcribe.ts (dev only)
scripts/             check-tokens.mjs (no colour or spacing literals in src/: part of `pnpm build`)
```

- **Fast first paint**: the main chunk is about 18 kB gzip. three.js + TalkingHead (the avatar, about 250 kB gzip)
  and MediaPipe (the sign panel) are separate chunks, loaded only when used.
- **Messages from one place**: the failure texts the UI shows on its own (`service_unavailable`,
  `speech_in_unavailable`, `not_understood`, `tts_unavailable`) are read from `config/responses.yaml` at build time
  (`virtual:responses`), so they also show when the orchestrator is unreachable. Every other message comes in the
  `TurnResult`, already localized.
- **Tokens only**: colours, spacing, radii, shadows and motion come from `ui-design-token` (`--css-*`, `.css-btn`,
  `.css-card`, `.css-badge`); the AI accent is `--css-gradient-ai-sia`.
- The audit page of a turn ("Details") is `trace.html` (above); the raw record stays at `/api/v1/traces/{id}`.
