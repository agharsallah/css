# sign-language

Sign language in for the voicebot. A deaf customer signs to the **front camera**, and the app shows the German
sentence it understood for them to confirm. Starts with Swiss German Sign Language (DSGS, `sgg-CH`).

| Folder | What |
|---|---|
| [backend/](backend/README.md) | **sign-api** (uv, FastAPI, port 8050): landmarks → signs → German. Reusable by any client. |
| [frontend/](frontend/README.md) | Web app (pnpm, Vite, TypeScript): front camera, MediaPipe in the browser, Wort für Wort, Translate, Demo and Train tabs. |

## Run it

```bash
cd sign-language/backend && uv sync && uv run sign-api serve       # http://127.0.0.1:8050/docs
cd sign-language/frontend && pnpm install && pnpm dev               # http://localhost:5173
```

0. **No recording needed to start:** `uv sync --extra import && uv run sign-api import-signsuisse` imports about
   100 reference signs from the Signsuisse DSGS dictionary. Then `uv run sign-api demo-clips` builds the clips
   for the **Demo** tab (insurance questions, see [DEMO.md](DEMO.md)).
1. **Trainieren:** set a signer code (e.g. `s01`, never a name), pick a sign, press "5 Aufnahmen" and sign after
   each countdown. Do this for a few signs, ideally with 2–3 people.
2. **Genauigkeit prüfen:** the score is cross-validated (by person, once there are 2+ signer codes).
3. **Wort für Wort** (best for new users): press Start, sign **one** word, lower your hands, then tap the right
   word among the top 4 (or keys 1–4; "Nochmal" = R; ▶ shows how the sign is made). Repeat, then **Satz bilden**
   (Enter): Apertus writes the sentence, you confirm it. "Versicherungs-Wörter" limits recognition to the ~25
   demo words. "Aus Korrekturen lernen" saves each pick as a sample in your own signing, so recognition improves
   as you use it (delete takes under Trainieren).
4. **Übersetzen:** whole sentences in one take: press Start and sign. Recording starts when your hands appear and ends when you lower them.
   Correct the sentence if needed, then confirm it.

The camera needs `localhost` or https. The picture never leaves the browser: only body and hand landmarks are
sent to the API.

## Scope and honesty

This is **option A**: recognition of a fixed, insurance-focused set of signs, plus fingerspelling and digits. It
is not open translation of DSGS. Research systems for open sign language translation still score only a few
BLEU points on DSGS. The design follows from that:

- The output always needs confirmation (`needs_confirmation: true`), and low-confidence signs are marked.
- Quality comes from the recorded samples. Record with deaf signers from the target region, with their consent.
  Do not rely only on hearing team members who learned a few signs.
- DSGS signs vary by region. The vocabulary is a starting list, not a standard.

## Integrating with the voicebot

- **Other UIs:** call `POST /v1/sign-in` with MediaPipe landmarks (see the [backend README](backend/README.md)),
  or embed the frontend and listen for the `sign-confirmed` window event. Its `detail` is
  `{text, glosses, locale, edited}`.
- **Pipeline:** send the confirmed `text` through `privacy-filter`, then to `answer-engine` (`POST /v1/answer`)
  like a Speech-in transcript. Display the answer as text. Speech output does not help this user.

## Extending

| Want | Do |
|---|---|
| More signs | `backend/config/vocabulary.yaml`, then `import-signsuisse` or record samples |
| Signs from other videos | `uv run sign-api import-videos <folder>/<GLOSS>/*.mp4` |
| A stronger model | a new class in `backend/src/sign_api/recognizers/`, registered in `__init__.py` |
| Fluent German | `SIGN_API_COMPOSER__NAME=apertus` |
| Another landmark source (native app, other model) | implement `LandmarkTracker` in `frontend/src/landmarks/` |
| Another sign language | add it to `config/locales.yaml` with `kind: sign`, plus its own vocabulary and samples |
