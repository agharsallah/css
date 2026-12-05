# sign-language frontend

> Amine's redesign: a standalone copy of `sign-language/frontend` with the CSS design tokens. Run it with
> `npx -y pnpm@9 install && npx -y pnpm@9 dev --port 5174` (the original app keeps port 5173).


Web app for sign-api. It uses the front camera (`facingMode: "user"`) and runs MediaPipe Pose and Hand
landmarkers in the browser (WebAssembly, GPU when available). Only the landmarks go to the API.

```bash
pnpm install
pnpm dev          # http://localhost:5173, proxies /v1 and /health to http://127.0.0.1:8050
pnpm build        # typecheck + production build in dist/
```

Settings: copy `.env.example` to `.env`. With `VITE_SIGN_API_URL` empty, the app calls its own origin, and the
dev server proxies to `SIGN_API_PROXY_TARGET`. For a deployed build, set `VITE_SIGN_API_URL` to the API and add
the app's origin to `server.cors_origins` in `backend/config/sign.yaml`. The MediaPipe models load from Google's
CDN by default. Set `VITE_HAND_MODEL_URL` / `VITE_POSE_MODEL_URL` / `VITE_MEDIAPIPE_WASM_URL` to serve them
yourself (offline demos).

## Look: CSS design tokens

The app uses the CSS Insurance Switzerland style from [`ui-design-token/`](../../ui-design-token/README.md)
(MuseoSans, brand blue, SIA purple for AI actions, myCSS elevations, radii, motion). The tokens are used in
place, never copied. `vite.config.ts` aliases the package name to the repo folder and lets the dev server read
it (`server.fs.allow`):

```css
/* src/style.css */
@import "@css-voicebot/ui-design-token/css";   /* -> ui-design-token/css/index.css (tokens + MuseoSans @font-face) */
```

The brand SVGs are imported the same way (`@css-voicebot/ui-design-token/assets/brand/...`). Once a pnpm
workspace links the package (see `E2E_PLAN.md`), the alias can go and the imports stay the same.

Rules: styles use only token custom properties (`--css-color-*`, `--css-space-*`, `--css-radius-*`,
`--css-shadow-*`, `--css-duration-*`, `--css-easing-*`), no colour literals. Canvas drawing (overlay, sign
player) reads the same tokens through `src/ui/tokens.ts`; only the per-finger colours of the sign guide are
fixed. Durations come from the motion tokens, which are 0 ms under `prefers-reduced-motion`; looping
decorations are switched off there too. Focus rings use `--css-focus-ring-primary`. Below 600 px the tabs
become a bottom navigation bar.

## UI components (`src/ui/`)

No framework: each component is a function that returns an element and imports its own stylesheet, so
`import { button } from "./ui"` is all another app (e.g. `web/`) needs.

| Module | Exports |
|---|---|
| `button.ts` | `button({label, icon, variant, size, kbd})`, `iconButton`, `setButton`. Variants: primary, secondary, ghost, ai (SIA gradient: Apertus / answer-engine actions), danger, link |
| `card.ts` | `card({title, subtitle, icon, tone, actions}, ...children)`, `cardHeader`, `section`. Tones: default, subtle, ai, dark |
| `segmented.ts` | `segmented({label, options, value, onChange})`: radio group with a sliding thumb |
| `tabs.ts` | `tabs({items, onSelect})`: header tabs, bottom navigation on phones |
| `chip.ts` | `chip({label, meta, tone, confidence, onRemove})`, `setChip`, `badge` |
| `meter.ts` | `meter({value, label, tone, size, caption})`, `setMeter`, `confidenceTone` (green ≥ 60 %, amber ≥ 30 %) |
| `toast.ts` | `toast(message, {tone, title, duration})`: stacked, self-dismissing, in a live region |
| `feedback.ts` | `emptyState`, `skeleton`, `spinner`, `alert`, `setStatus` (status line with spinner) |
| `field.ts` | `field(label, control, hint)`, `switchField` (checkbox as switch), `selectField` |
| `icons.ts` | `icon(name)`: inline SVG icons in `currentColor` |
| `tokens.ts` | `token("--css-…", fallback)`, `withAlpha`: token values for canvas drawing |

## Code map

| File | What |
|---|---|
| `src/main.ts` | app shell: header (logo, tabs, API status), camera card, answer card, active view, toasts |
| `src/style.css` | token import, base styles, app layout, stage and view styles |
| `src/ui/` | the components above |
| `src/api.ts` | typed client for sign-api (`SignApi`), usable on its own |
| `src/types.ts` | wire format, mirrors `backend/src/sign_api/models.py` |
| `src/camera.ts` | front camera open/close |
| `src/landmarks/` | `LandmarkTracker` interface + the MediaPipe implementation. Assigns hands to the **signer's** left/right using the pose wrists |
| `src/stage.ts` | camera + tracker + overlay loop, with the "camera off" and loading states; views subscribe to landmark frames |
| `src/recorder.ts` | turns frames into clips (manual, or auto: hands up → start, hands down → stop) |
| `src/answer.ts` | sends a confirmed sentence to answer-engine and shows the answer |
| `src/player/` | `SignPlayer` (slow motion, frame steps, step-by-step sign guide), avatar renderer, sign descriptions |
| `src/views/wordbyword.ts` | Wort für Wort: one sign per take, pick from the top 4, `POST /v1/compose`, confirm |
| `src/views/translate.ts` | sign → glosses → sentence → confirm (fires `sign-confirmed` on `window`) |
| `src/views/demo.ts` | insurance scenarios as landmark clips: watch, recognise + answer, practise |
| `src/views/train.ts` | record samples per sign, delete bad takes, run the accuracy check |

The video is shown mirrored, which is what people expect from a selfie view. Landmarks are computed on the
unmirrored image.
