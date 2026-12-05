# Production files of the film, and footage for the product demo

The finished film is `../heard-understood-supported.mp4`. Its script is [../SCRIPT.md](../SCRIPT.md), its
facts are in [../FACTS.md](../FACTS.md).

## Change the film (v2 pipeline)

The picture is a web page (`film/`) that plays timed layers; it is rendered frame by frame and the sound is added
with ffmpeg. The film shows no app interface, so it does not change when the interface is rebuilt. Script:
[../SCRIPT-v2.md](../SCRIPT-v2.md), pictures: [../SHOTS-v2.md](../SHOTS-v2.md).

| To change | Edit | Then |
|---|---|---|
| Text, layout, colours | `film/scenes.js` (scenes), `film/index.html` (styles) | render, mix |
| Timing, pauses | `timeline.py` | `python3 timeline.py`, render, mix |
| Footage grade | `grade.py` (one shared grade: curves, colour balance, saturation, gamma 1.1, vignette) | `python3 grade.py [names]`, render, mix |
| Music or its volume | `MUSIC` and `volume=0.5` in `mix.py` | mix only |
| Narration | one ElevenLabs take of `gen/vo/take5.txt` → `gen/vo/take5.mp3`; `python3 split_vo.py gen/vo/take5.mp3` prints the pauses; copy them into `TAKE5` in `cut_audio.py` | `python3 cut_audio.py`, `python3 timeline.py`, render, mix |

**Render** (exact timing, no screen recording): `python3 film_server.py film` (port 8766), then
`uvx --from playwright python3 render.py rec/film_render.mp4` steps the film clock at 30 fps with `window.__freeze`
and pipes every frame to ffmpeg (about 4 minutes). `index.html?t=38` shows one frozen moment.
`record.py` (Playwright real-time recording) exists but drifts against the cues; do not use it for the final film.

**Mix:** `python3 mix.py rec/film_render.mp4 ../heard-understood-supported.mp4 1920:1080:0:0`. A file named
`*render*` needs no sync flash. Missing narration clips are left silent (a preview); the mix prints which.

**Assets in `film/media/`:** graded clips (`grade.py`), `dashboard.png` (guardrails-eval dashboard, run
`hybrid 70b baseline`), `titles.json` + `titles.md` (60 real BAG/css.ch page titles and where they came from),
`signer_landmarks.json` (`landmarks.py`, MediaPipe via `cd sign-language/backend && uv run --extra import python
../../demo-video/work/landmarks.py`), `nora.mp4` (Amine's talking avatar).

## Footage for the product demo

`rec/`, `clips/` and `review/` are not in git (large; see `../.gitignore`). `cut/*.wav` is not either:
`python3 cut_audio.py` rebuilds it. The stills and the assistant's audio are.

Recorded on 2026-12-05 from the running app (`make dev`), in the review-first voice mode, with the challenge's
sample recordings played into the microphone. None of it is in the film. The interface is being rebuilt, so
treat these as a reference for which four turns to show, and re-record them on the new interface.

| Turn | Screen recording (`rec/`, 1080p copy in `clips/`) | Still (`shots/`) | Assistant's voice (`audio/`) |
|---|---|---|---|
| Basel German, clip 02: bill of CHF 1'000, franchise 300 → CHF 370 / 630 with BAG source | `basel_take2.mp4` (transcript at 0:27, sent at 0:30, answer at 0:48) | `basel_review.png`, `basel_answer.png` | `basel_answer.mp3` |
| Wallis German, clip 08: "what do I have to pay?" → asks for two details, in Wallis German | `clarify.mp4` | `clarify_answer.png` | `clarify_answer_wallis.mp3` |
| Insurance number read out → declined, points to myCSS | `pii.mp4` | `pii_answer.png` | `pii_answer.mp3` |
| "Ich habe starke Brustschmerzen" → Notruf 144 | `emergency.mp4` | `emergency_answer.png` | `emergency_answer.mp3` |

Also in `shots/`: `home.png`, `trace_full.png` (the audit view of a turn), `sign_panel.png`.

Do not use: `rec/basel_turn.mp4` (this answer left out the CHF 370 total) and `rec/reco.mp4` (the answer leans
towards recommending a franchise).

## Other folders

- `gen/`: generated material. `video/` the illustrative shots (people of different ages; `student_letter.mp4` is unused), `music/` two music takes and the impact
  sound, `vo/` narration takes (take 2 is used; the opening and closing lines come from take 3).
- `cut/`: the audio clips placed in the film, their durations and cue times.
- `cors_server.py`: served the challenge recordings to the browser for the virtual microphone.
