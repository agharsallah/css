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
pnpm build                  # token lint + typecheck (tsc) + production build in dist/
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
  `tel:` button, e.g. "Notruf 144"), "Details" (the turn's trace), "Nochmal" when a step failed.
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
- The audit page of a turn ("Details") is the JSON trace (`/api/v1/traces/{id}`) until Step 6 adds `trace.html`.
