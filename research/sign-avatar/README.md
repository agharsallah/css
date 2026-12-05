# Real DSGS signs on the 3D avatar (2026-12-05)

Question: after [sign-hand-test](../sign-hand-test/README.md) showed that a video model invents the fingers, can
we show **real** Swiss German Sign Language signs on our avatar, with the handshapes intact?

## How

1. `make_clip.py` chains real dictionary signs from **Signsuisse** (SGB-FSS) for a short version of the A-038
   answer, with `sign_api.demo.build_clip` (the same chaining as the sign-language Demo tab). The signs are
   MediaPipe landmarks (33 pose points, 21 points per hand) from `sign-api import-signsuisse`.
2. `index.html` puts them on `avatar/web/avatars/female.glb` (three.js, Mixamo rig with finger bones):
   - **Arms:** upper arm and forearm aimed along shoulder→elbow→wrist. MediaPipe's depth for arms is unreliable,
     so the depth comes from bone lengths instead (a segment that looks short points towards the camera).
   - **Wrist:** the full orientation from the palm, using wrist→middle knuckle and index→little-finger knuckle.
     Half the twist goes to the forearm.
   - **Fingers:** every joint aimed along its two landmarks (15 joints per hand).
   - **Smoothing and gaps:** landmarks are smoothed over ±2 frames, a lost hand is held for 5 frames, and
     rotations are eased between frames.
   - **Check:** `window.debugAngles(i)` gives the angle between each solved bone and its landmark target. It is
     0° for arms, palms and fingers, and ≤25° for the palm-width axis.
3. `capture.py` renders every frame in headless Chrome and encodes `outputs/a038_dsgs_avatar.mp4`.

```powershell
cd sign-language/backend; uv run sign-api import-signsuisse; cd ../..        # once, ~100 signs
uv run --project sign-language/backend python research/sign-avatar/make_clip.py
uv run --with playwright python research/sign-avatar/capture.py               # ~3 min, uses the installed Chrome
python -m http.server  # then http://localhost:8000/research/sign-avatar/ for a live preview
```

## Result

`outputs/a038_dsgs_avatar.mp4`: 1280×720, 31 s, 14 signs, silent:

> NEIN · FRANCHISE BEZAHLEN · RECHNUNG BEZAHLEN NICHT BRIEF · KRANKENKASSE WECHSELN NICHT · KRANKENKASSE FRAGEN ·
> PRAEMIE HELFEN

An inset shows the source landmarks of each frame, so viewers can compare them with the avatar.

- **What it shows:** the hand positions (chin, chest, temple), the movements, and the handshapes of the real
  signs, which video models lose.
- **What it is not:** a translation. A-038 is about 70 words; the vocabulary has about 60 signs, so this is a
  summary. We chose the gloss order ourselves; a deaf signer has not checked it.
- **What it lacks:** mouthing and facial expression. Both carry grammar in DSGS. The avatar's face only blinks.
- **Rights:** Signsuisse content belongs to the SGB-FSS. The video is for internal use until they consent
  (see `sign-language/DEMO.md`): keep it in this private repo, do not publish it. `clip.json` is git-ignored.
- **Product claim:** the product takes sign language as input only. The video carries a label saying that
  answers in sign language are not a product feature yet.
