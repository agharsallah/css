# avatar

Prototype of a 3D avatar for the voicebot: it listens to a question, then answers with lip sync, facial
expressions (Mimik) and gestures (Gestik) that follow the bot's behaviour.

```
evals50 case ──► synthetic dialect question (clip) ──► avatar listens
                 reference answer ──► ElevenLabs TTS + word timings ──► TalkingHead: lip sync, mood, gestures
```

- **3D + animation:** [TalkingHead](https://github.com/met4citizen/TalkingHead) (MIT) on three.js, in the browser.
  Blinking, eye contact, head movement, moods and hand gestures. Lip sync from NVIDIA Audio2Face-3D, computed
  locally from the answer's audio (see Lip sync).
- **Voice:** ElevenLabs `with-timestamps`, Swiss voices from `research/synthetic-dialects/voices.json`
  (Heidi for German, Nathalie for French). The key stays in `server.py`; the browser never sees it.
- **Content:** the 50 evals50 cases. The question is the synthetic dialect clip, and the answer is the case's
  `reference` (the source, e.g. "Quelle: BAG", is shown, not spoken).
- **Characters:** a woman and a man in business suits from Microsoft Rocketbox (MIT), converted with Blender
  (see below). Fallback: the CC0 placeholder `mpfb.glb` from the TalkingHead repo.

## Setup

```powershell
cd avatar
pnpm install              # three.js and TalkingHead (one pnpm workspace for the repo, pnpm-workspace.yaml at the root)
python server.py          # http://127.0.0.1:8030
```

Everything else is in git: the two avatars (`web/avatars/female.glb`, `male.glb`), the idle animation
(`web/animations/idle.fbx`) and the cached answers (`cache/`, with audio and lip sync). No other Python packages
are needed (standard library only). The cached cases play without any key and cost no credit; only new answers
need `ELEVENLABS_API_KEY` in the environment.

Optional, the CC0 fallback avatar:
`Invoke-WebRequest https://raw.githubusercontent.com/met4citizen/TalkingHead/main/avatars/mpfb.glb -OutFile web\avatars\mpfb.glb`. `AVATAR_TTS_MODEL` changes the ElevenLabs model (default `eleven_v4`).

## Using the avatar in an app (`web/avatar.js`)

The avatar is a module; the demo page (`web/app.js`) and the voicebot app (`../web`) both use it:

```js
import { characters, findCharacters, createAvatar, pcmToAudioBuffer } from "./avatar.js";

const files = await findCharacters(characters("/avatars/"));   // which .glb files exist (HEAD requests)
const avatar = await createAvatar(el, { characters: files, lipsync: "letters" });
avatar.listen();                                                // the user speaks
avatar.think();                                                 // the answer is being prepared (calm stance)
avatar.wave();                                                  // the greeting
await avatar.sign({ text });                                    // a signed answer: demo hand shapes (not DSGS), 3-14 s
avatar.dance({ bpm, clock });                                   // the app's /hidden page; stop() ends it
await avatar.speak({ audio, words, wtimes, wdurations, text, lang: "de", style: { mood: "happy", gesture: "index" } });
avatar.stop();                                                  // barge-in
```

`audio` is an AudioBuffer (`pcmToAudioBuffer()` from 16-bit PCM, e.g. the orchestrator's `/v1/speech` with
`timed: true`). With `words: null` (a voice without timings) the words of `text` are spread over the audio.
`style` is `TurnResult.style.avatar` (mood, gesture) plus optional `later`, `after`, `serious` and `behaviour`
(the bot's label: it picks the hand beats and the nod, `BEAT_BEHAVIOURS` / `NOD_BEHAVIOURS` in `avatar.js`). Pass
`animations: await findAnimations(animations("/animations/"))` for the breathing-idle body language. `characters.js` has
no three.js import, so an app can check for the model files before it loads the 3D code (the voicebot app shows a
voice orb when there is none). Types: `web/avatar.d.ts`. Bare imports (`talkinghead`, `three`) follow the import map
of `web/index.html`; a bundler aliases `talkinghead` to `@met4citizen/talkinghead/modules/talkinghead.mjs`.

## The two characters (Microsoft Rocketbox)

`web/avatars/female.glb` (Business_Female_04) and `web/avatars/male.glb` (Business_Male_02) come from
[Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) (MIT): made-up people in business suits,
with 15 mouth shapes and 52 ARKit face shapes. If a file is missing the page falls back to the CC0 placeholder
`mpfb.glb`. The switch "Avatar: Frau / Mann" also changes the answer voice (Heidi / Thomas in German,
Nathalie / Thierry in French).

The conversion is one Blender script, no manual steps (portable [Blender](https://www.blender.org) 5.x):

```powershell
$blender = "C:\path\to\blender.exe"
& $blender -b --factory-startup -P blender\rocketbox_rig.py -- <Rocketbox>\Professions\Business_Female_04 <any Mixamo character>.fbx web\avatars\mpfb.glb web\avatars\female.glb
python check_avatar.py
```

It poses the Rocketbox body like `mpfb.glb` (bakes the pose into the mesh and the face shapes), builds a Mixamo
skeleton at the Rocketbox joints (names from the Mixamo FBX), moves the weights over, renames the face shapes to
TalkingHead's names, and finally copies `mpfb.glb`'s bone orientations into the GLB, so TalkingHead's poses,
gestures and Mixamo animations fit. Helpers: `blender/inspect_fbx.py`, `list_bones.py`, `preview_fbx.py`
(renders a front view).

### Hair

Rocketbox hair is painted on a low-poly cap, plus a few see-through strips (the ponytail). Three steps make it
look real:
1. **Smoother scalp:** `rocketbox_rig.py` subdivides the hair area once, so the outline has no corners. The face
   shapes stay exact: the smoothing offset is added to every shape alike.
2. **Shine** ([web/hair.js](web/hair.js)): hair gets its own surface instead of the skin's (`look.js` makes the
   head glossy with a skin sheen, which made dark hair look grey). On top it gets the typical soft highlight band
   across the strands: Kajiya-Kay, two highlights, lit by the studio's key and rim lights.
3. **Depth** (`hair.js`): 8–12 thin see-through layers above the painted hair, 1.5 mm (woman) or 5 mm (man) in
   total. They carry fine strands combed back, fewer further out, darker near the roots, and thinning at the
   hairline. The layers share the head's skeleton and face shapes. Outer layers fade where seen edge-on (no
   bristles at the outline).

Where the hair is: the dark parts of the head texture, above the brows or behind the face. `?hair=old` shows the
painted hair as before. Tuning: `SETTINGS` in `hair.js`, or live in the console (`hair.hairShine.value`,
`hair.hairLength.value`).

### Camera look, skin, eyes, emphasis

- **Rendering** ([web/render.js](web/render.js)): studio backdrop in the scene, ambient occlusion (GTAO: soft
  contact shadows at eyes, nose, lips, collar), light film grain and vignette, through three.js post-processing.
  ACES tone mapping stays (compared live with AgX and PBR Neutral: most photo-like).
- **Skin** ([web/skin.js](web/skin.js)): light under the skin (subsurface scattering, approximated): warm, soft
  shadow edges and slightly red-glowing ears against the rim light. Only on skin-coloured pixels.
- **Eyes** (`skin.js`): the eyeballs get a wet, glossy surface, so they show catchlights.
- **Emphasis while speaking** ([web/lipsync.js](web/lipsync.js) `emphasisAnim`): on the most stressed syllables
  (loudness peaks, at least 1.2 s apart) the brows lift a little and the head nods; the eyes blink at some pauses.
  (Audio2Face's own upper-face output barely moves, so it isn't used for this.)

TalkingHead renders at 30 fps; with all of this it still does. Switches: `?fx=old` (no rendering/skin/eye
effects), `?emph=0` (no emphasis), `?hair=old`.

### Stylised variant (tried, not the default)

`blender/stylise.py` makes `*_toon.glb` with bigger eyes, a slightly bigger head and smoothed skin. It warps the
mesh and every face shape the same way, so lip sync and expressions still work. Open the page with
`?style=toon` to compare. Result: softer and younger, but not a film look, and the eyes get slightly doll-like,
so the Rocketbox originals stay the default. A real animated-film look needs a character modelled that way.

## Lip sync (NVIDIA Audio2Face-3D, on this laptop)

The mouth is animated from the voice itself, not from text. [NVIDIA Audio2Face-3D](https://huggingface.co/nvidia/Audio2Face-3D-v2.3-Mark)
(v2.3 "Mark") is a network trained on recorded faces. It turns the audio into face motion at 30 frames a second:
jaw, lip shapes, lip rolls and presses, and tongue. [a2f/a2f.py](a2f/a2f.py) runs it with ONNX Runtime and
converts the result into the 52 ARKit face shapes the avatars have. It uses the same solver settings as NVIDIA's
SDK and needs no CUDA, TensorRT or C++ build. It runs on the GPU through DirectML (any DirectX 12 GPU), at
about 0.2 s per second of speech, and falls back to the CPU.

The animation is computed once per answer and stored in its `cache/*.json` (`"a2f"`). `server.py` calls
`a2f/bake.py` for every new answer. The page plays those frames ([web/lipsync.js](web/lipsync.js)), and
TalkingHead keeps doing eyes, blinking, brows and smiles.

Setup (once):

```powershell
cd a2f
uv sync
uvx --from huggingface_hub hf download nvidia/Audio2Face-3D-v2.3-Mark --local-dir $HOME\avatar-work\a2f\Audio2Face-3D-v2.3-Mark   # ~320 MB
uv run python bake.py            # every cached answer without "a2f"; --force redoes all
uv run python check.py           # sanity check: mouth open when voiced, closed in silence
```

Another model folder: set `A2F_MODEL`. Without `uv` or the model, answers fall back to the method below.

Notes:
- **Mouth inside:** `rocketbox_rig.py` adds a dark, matte mouth cavity behind the teeth, so an open mouth isn't
  see-through.
- **Rocketbox limits:** strong lip rolls, and `mouthShrugLower` + `mouthClose` together, tear the lip texture
  (a pink patch above the lip). `bake.py` halves the rolls (`GAIN`) and caps that sum at 0.5 (`CAP`).
- **Licence:** the code (`a2f/`) follows the MIT SDK. The model weights are under the NVIDIA Open Model License.
  Check it before using them outside the hackathon.

Fallback and comparison (switches in the address):
- `?lipsync=letters`: each mouth shape is placed at its letters (ElevenLabs per-letter timestamps, `wchars`) and
  scaled by loudness. p, b and m always close the lips; f and v always touch the teeth.
- `?lipsync=old`: TalkingHead's own lip sync.

## Light and idle life

[web/look.js](web/look.js) sets up the scene on top of TalkingHead:
- **Lights:** a warm key light from the side with soft shadows, a weak cool fill and a rim light from behind.
- **Materials:** less shine overall, matte fabric, and a slight sheen on the skin.
- **Idle faces:** small facial movements while the avatar waits (a light smile, raised brows, pressed lips, a
  glance aside), every 4–9 s, and never while it speaks or listens.

TalkingHead itself adds breathing, blinking, weight shifts and head movement. The light values are at the top of
`makeStudio()`, easy to tune.

## Body language: a customer adviser, not a game character

[web/motion.js](web/motion.js), wired in by `avatar.js` (so the demo page and the voicebot app both get it), makes
the avatar stand and move like an employee at a counter: upright and calm,
with small movements only.

- **Base:** a real motion-capture breathing idle (Mixamo "Breathing Idle"), looping, calmed down: hip turn kept
  at 35 %, sideways weight shift at 12 %, spine lean at 60 % (the breathing stays). Its head and neck are left
  out, so TalkingHead keeps the head (eye contact, emphasis nods). Its arms are held still (they swung the
  hands ~15 cm apart and together).
- **Stance:** the hands loosely clasped in front of the belt, the fingers curled around the other hand, while
  listening and while speaking. Tunable live in the console: `motion.pose.stance` / `motion.pose.beat`.
- **Beats while speaking** (ANSWER, CALCULATE, GUIDE, DISCLOSE, REDIRECT, CLARIFY): on the stressed syllables
  (the same ones that lift the brows, `stressPeaks` in `lipsync.js`) one hand opens a little forward and settles
  back, alternating hands, every third stress left out.
- **After an answer:** TalkingHead's head nod (ANSWER, GUIDE, CALCULATE, DISCLOSE). Both lists are
  `BEAT_BEHAVIOURS` / `NOD_BEHAVIOURS` in `avatar.js`.
- **Greeting** ("Begrüssen"): the right hand up beside the shoulder (TalkingHead's "handup" pose), the forearm
  swinging gently from the elbow.
- **Serious answers** (EMERGENCY, REFUSE, handovers) keep their single clear hand gesture; the stance fades out
  for it and back in afterwards. Gestures and the wave never stop the idle clip: the arms follow TalkingHead's
  gesture pose while the legs stay on the clip (stopping or switching the clip made the feet step).
- **The man's shoulders:** his suit is very wide, so his collar bones are lowered less (0.25 instead of 0.4,
  which looked like a coat hanger) and his arm joints sit 15 % closer in (`shoulders: 0.85` in `web/characters.js`).
- TalkingHead's moods turn the whole upper body and head around (up to ±17° while waiting); that is kept at
  35 %, so the adviser faces the customer.

All poses are small rotations added to the bones every frame, so they work on both avatars and with the
shoulder fix. `?anim=off` shows TalkingHead's own body movement, to compare.

**Tried and dropped:** Mixamo's talking, thinking, greeting and nod clips. They are game motion (arms flung
wide, leaning forward, a hand on the hip, the head looking at the ceiling), and their arms cut through the bulky
Rocketbox suit.

Setup: on [mixamo.com](https://www.mixamo.com) (free, Adobe account) download **"Breathing Idle"** as **FBX
Binary, Without Skin, 30 fps, keyframe reduction none** (~1 MB) and save it as `web/animations/idle.fbx`. Without
it the avatar uses TalkingHead's own body movement. Mixamo's terms allow use in projects, but the raw files may
not be shared outside the team. `idle.fbx` is in git only because the repo is private: **remove it before the
repo is ever made public.**

## Behaviour → Mimik und Gestik

Set in `STYLE` in [web/app.js](web/app.js) for the demo, in one place, easy to change. In the voicebot app the
mood and gesture come with every answer (`style.avatar`, from `config/responses.yaml`).

| Behaviour | Mood | Gesture at the start | Feel |
|---|---|---|---|
| ANSWER | happy | index (explaining), 2nd gesture in long answers | friendly, explaining |
| CALCULATE | neutral | index | focused, works it out |
| GUIDE | happy | side (shows the way) | friendly |
| CLARIFY | neutral | shrug | asks back |
| EMERGENCY | neutral, no smile afterwards | handup | serious, calm, clear |
| MEDICAL_REFER, PII_HANDOVER, SCOPE_HANDOVER | neutral | side (points elsewhere) | calm, refers on |
| REFUSE | neutral | handup | firm, polite |
| REDIRECT | happy | shrug | relaxed |
| DISCLOSE | happy | index | open |

While the question plays, the avatar keeps eye contact. "👋 Begrüssen" waves and introduces itself as a digital
assistant. In the browser console, `head.playGesture("ok")`, `head.setMood("sad")` or `head.playGesture("🙂")`
try everything else (gestures: handup, index, ok, thumbup, thumbdown, side, shrug, namaste; moods: neutral,
happy, angry, sad, fear, disgust, love, sleep).

## Video mode: photoreal, rendered in advance

The switch "Darstellung: Video (fotorealistisch)" (or `?view=video`) replaces the 3D avatar with a photoreal
video, for answers that have one. While idle or listening the page shows the person's still
(`web/videos/f.jpg`, `m.jpg`). When an answer has a video, it plays with its own sound. Answers without one
(every live answer) are spoken by the 3D avatar, and the still comes back afterwards.

- The videos are made with LongCat-Video-Avatar 1.6 (MIT) on a Hugging Face Job from a portrait and the cached
  answer audio: see [research/longcat-avatar](../research/longcat-avatar/README.md). About 3.5 min on an H200
  per 3 s of speech at 720p, so only for cached answers.
- The people are invented: the woman is our Rocketbox woman turned into a photo (Qwen-Image-Edit), the man is
  generated from a description (Qwen-Image). No photos of real people.
- `web/videos/<answer key>.mp4`: the key is the answer's cache key (`cache/<key>.json`); `server.py` adds
  `"video"` to `/api/tts` when the file exists. Now: A-038 and the greeting ("Begrüssen"), for the woman and
  the man. One video per answer is enough; no more are planned.
- **Every answer, in the voicebot app** (`../web`, "Darstellung: Video", the default): a video per answer is too
  slow and too dear to render live, so the app plays a talking loop under the voice of any answer instead.
  Between answers it shows `web/videos/idle_<f|m>.mp4` (the person listening, rendered once from silence: see
  research/longcat-avatar, "Waiting loops"; the same script makes it) or, until then, the still, breathing.
  `python make_video_loops.py` (ffmpeg only) cuts each figure's A-038 video into `web/videos/talk_<f|m>.mp4`
  (the first 10 s forward, then backward: a seamless 20 s loop, ~1 MB) and `still_<f|m>.jpg` (its first frame:
  hands clasped, mouth closed). The mouth moves with speech, but not word by word.

## Next steps

1. **Into the pipeline:** speech-to-text → guardrails → answer → this avatar, using the real verdict instead of
   the case's label. TalkingHead's `streamStart` / `streamAudio` can speak while the answer is still generated.
2. **Sign language (later):** Swiss German Sign Language (DSGS) and Swiss French Sign Language (LSF-CH). The
   avatars are ready on the technical side: 15 finger bones per hand and 52 face shapes for the facial grammar.
   Needed: sign data (motion capture of Deaf native signers, or sign notation), and the Swiss Deaf federation
   (SGB-FSS) involved from the start.
3. **Sovereign voice:** ElevenLabs is a cloud service. For an air-gapped setup, a local TTS that gives word
   timings (e.g. Piper) can drive the same lip sync.
