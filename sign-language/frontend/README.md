# sign-language frontend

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

## Code map

| File | What |
|---|---|
| `src/api.ts` | typed client for sign-api (`SignApi`), usable on its own |
| `src/types.ts` | wire format, mirrors `backend/src/sign_api/models.py` |
| `src/camera.ts` | front camera open/close |
| `src/landmarks/` | `LandmarkTracker` interface + the MediaPipe implementation. Assigns hands to the **signer's** left/right using the pose wrists |
| `src/stage.ts` | camera + tracker + overlay loop; views subscribe to landmark frames |
| `src/recorder.ts` | turns frames into clips (manual, or auto: hands up → start, hands down → stop) |
| `src/views/translate.ts` | sign → glosses → sentence → confirm (fires `sign-confirmed` on `window`) |
| `src/views/train.ts` | record samples per sign, delete bad takes, run the accuracy check |

The video is shown mirrored, which is what people expect from a selfie view. Landmarks are computed on the
unmirrored image.
