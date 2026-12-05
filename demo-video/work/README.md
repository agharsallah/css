# Production files of the film, and footage for the product demo

The finished film is `../heard-understood-supported.mp4`. Its script is [../SCRIPT.md](../SCRIPT.md), its
facts are in [../FACTS.md](../FACTS.md).

## Change the film

The picture is a web page (`film/`) that plays timed layers; it is recorded from the browser and the sound is
added with ffmpeg. The film shows no app interface, so it does not change when the interface is rebuilt.

| To change | Edit | Then |
|---|---|---|
| Text, layout, colours | `film/scenes.js` (scenes), `film/index.html` (styles) | record, mix |
| Timing, pauses | `timeline.py` | `python3 timeline.py`, record, mix |
| Music or its volume | `MUSIC` and `volume=0.5` in `mix.py` (`gen/music/music_b.mp3` is a second take) | mix only |
| Narration | Generate new speech, set the cut points in `cut_audio.py` | `python3 cut_audio.py`, `python3 timeline.py`, record, mix |

**Record:** `python3 film_server.py film` (serves the page on port 8766), open
`http://127.0.0.1:8766/index.html?zoom=0.6666667` in Chrome with a 1280x720 viewport at device scale 1.5, wait
for `await window.__ready`, start a screen recording of the tab, call `window.__start()`, stop when
`window.__done` is true. `index.html?t=38` with `window.__freeze(38)` shows one moment without playing.

**Mix:** `python3 mix.py rec/film_v8.mp4 ../heard-understood-supported.mp4 [crop]`. The film starts with a
white flash; the mix finds it and lines the sound up with it. `crop` (default `1536:864:0:0`) is the area of
the page inside the recording: Chrome's recorder did not fill its frame, so look at one frame of a new
recording and adjust it if needed.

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
