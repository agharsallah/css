# sign-api

Sign language in: landmarks of a signer from a camera → recognised signs (glosses) → a German sentence.
It is the sign-language counterpart of Speech-in (`detection-transcription/`). It starts with Swiss German Sign
Language (DSGS, locale `sgg-CH`).

**Scope (option A):** a fixed list of signs that matter in insurance calls, plus fingerspelling and digits. This
is not open translation of any signing. The answer always carries `needs_confirmation: true`. Show the sentence
to the user and act on it only once they confirm it.

```bash
uv sync
uv run sign-api serve          # http://127.0.0.1:8050, OpenAPI docs at /docs
uv run sign-api vocab          # signs and how many samples each has
uv run sign-api eval           # cross-validated accuracy on the recorded samples
uv run pytest -q && uv run ruff check src tests
```

## Use existing sign videos (no word-by-word recording)

```bash
uv sync --extra import                          # MediaPipe for Python (same models as the web app)
uv run sign-api import-signsuisse --dry-run     # which dictionary entries match our vocabulary
uv run sign-api import-signsuisse               # ~100 reference signs, ~25 MB, one request per second
uv run sign-api import-videos path/to/videos --signer s07   # your own: <folder>/<GLOSS>/*.mp4
```

- **Signsuisse** (DSGS dictionary of the Swiss Federation of the Deaf, SGB-FSS). Each vocabulary sign is matched
  to its headword. Every regional variant (WECHSELN 1–4) becomes a sample with `signer: signsuisse`. Only the
  landmarks are kept and the video is deleted. Matching and overrides live in `config/sources/signsuisse.yaml`.
  Re-running skips entries that are already imported. **Rights:** reuse needs SGB-FSS's written consent, so this
  is for the internal demo until they agree.
- Imported and recorded samples work together. Your own takes add signers and make it more robust.
- Fingerspelling is not in the dictionary as separate entries. Record letters yourself.

## Demo clips

`uv run sign-api demo-clips` chains the samples of each scenario in `config/demo.yaml` into a replayable clip for
the frontend's Demo tab (`../frontend/public/demo/`). See [../DEMO.md](../DEMO.md).

## API

| Method | Path | What |
|---|---|---|
| `POST` | `/v1/sign-in` | landmarks of a clip → `glosses`, `signs[]` (with alternatives and times), `text_de` |
| `POST` | `/v1/compose` | glosses the user picked one by one → `text_de` (Apertus, or the template) |
| `GET` | `/v1/vocabulary` | signs, with their sample counts |
| `GET` / `POST` | `/v1/samples` | list samples / record one sample for a gloss |
| `DELETE` | `/v1/samples/{id}` | remove a bad sample |
| `POST` | `/v1/eval` | leave-one-out accuracy (leave-one-signer-out with 2+ signers) |
| `GET` | `/health` | status, recognizer, composer |

```jsonc
// POST /v1/sign-in
{ "locale": "sgg-CH", "mode": "sentence", "aspect": 1.333,   // aspect = image width / height
  "frames": [ { "t": 0, "pose": [[x,y,z,v] ×33], "right_hand": [[x,y,z] ×21], "left_hand": null }, ... ] }
// ->
{ "locale": "sgg-CH", "glosses": ["ICH","FRANCHISE","WECHSELN"], "text_de": "Ich Franchise wechseln.",
  "confidence": 0.71, "needs_confirmation": true, "signs": [...], "warnings": [] }
```

- `POST /v1/sign-in` also takes `glosses` (only consider these signs: fewer choices, fewer mistakes) and `top_n`
  (alternatives per sign). The frontend's "Wort für Wort" tab sends `mode: "single"`, the demo words and
  `top_n: 4`, lets the user pick, then calls `POST /v1/compose`.
- The API takes **landmarks, not video**. The frontend runs MediaPipe in the browser, so the picture of the
  person never leaves their device. Any client that produces MediaPipe Pose (33 points) and Hand (21 points)
  landmarks can call it: a mobile app, a kiosk, or offline video processed with MediaPipe in Python.
- `left_hand` / `right_hand` are the **signer's** hands, not the sides of the image.
- `locale` accepts any spelling `css_config` knows (`DSGS`, `sgg`, `sgg-CH`), but it must be `kind: sign`.

## How it works, and where to extend it

```
frames ─► features.py ─► segment.py ─► recognizers/<name> ─► composers/<name> ─► SignInResponse
          body-relative   sentence:     dtw_knn (default)     template (offline)
          hands + shape   pauses        your model here       apertus (LLM German)
                          spell: holds
```

| Change | Where |
|---|---|
| Add a sign | `config/vocabulary.yaml`, then record about 5–10 samples in the frontend's Train tab |
| New recognizer (e.g. a GRU/transformer trained on HF Jobs) | subclass `Recognizer` in `src/sign_api/recognizers/`, register it in `__init__.py`, set `recognizer.name` |
| Better German | `composer.name: apertus` (uses `apertus-client`; it falls back to the template sentence if the gateway is down) |
| Another sign language (e.g. DGS `gsg-DE`) | it must be in `config/locales.yaml` with `kind: sign`; point `locale`, `vocabulary_file` and `samples_dir` at its own files |
| Left-handed signers | `features.left_handed: true` (mirrors them onto the right-handed samples) |
| Features (face, z, velocities) | `features.py`. Samples are stored as raw landmarks, so re-run `sign-api eval` without recording again |

Every setting is in `config/sign.yaml` and can be overridden with `SIGN_API_<SECTION>__<KEY>` (e.g.
`SIGN_API_COMPOSER__NAME=apertus`).

## The default recognizer: DTW nearest neighbours

Each segment is stretched to 24 frames and compared with every recorded sample using dynamic time warping. A sign
scores its closest sample (`k: 1`): its regional variants are different movements, and averaging them would blur
each one. It needs no training run and works from a few samples per sign, which suits
recording data during a hackathon. Accuracy depends almost entirely on the samples:

- Record **several signers**, with different clothes, light and distance. `sign-api eval` switches to
  leave-one-signer-out as soon as samples carry 2 or more `signer` ids. That is the number to report.
- Calibrate `recognizer.min_confidence` and `max_distance` on `eval` output before a demo.
- Signs that differ mainly in mouthing or facial expression will be confused (the face is off by default).
- **Sentence mode cuts at lowered hands** (out of view, or wrists resting below the signing space for ~0.4 s).
  Holds inside a sign stay inside it. `segmentation.split_on_still: true` also cuts at still raised hands, which
  is faster but splits signs that contain a hold.

## Data and privacy

`data/samples/` holds people's body and hand movements: it is personal data. It is git-ignored. Record only with
consent, store a pseudonymous `signer` id and never a name.
