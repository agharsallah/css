# 2D avatar

The voicebot's avatar: three characters, the character sheet's own drawings (`art/source/sheet.jpg`), animated in
code: blinks, gaze, brows, a lip-synced mouth, breathing, nods, tilts and leans. No model file, no WebGL, no
dependency, no build step: three portraits of ~65 kB (WebP) and ~25 kB of JavaScript. The camera shows the bust
before the conversation and moves closer (head and shoulders) once it starts; after 25 s of quiet it goes back
(`frame("full" | "close")` sets it by hand). The portrait fades into the stage at the bottom (and at the sides
when close).

| Character | Region | Gender (TTS voice) |
|---|---|---|
| **Lea** | Deutschschweiz | female |
| **Chloé** | Romandie | female |
| **Luca** | Ticino | male |

Every character speaks every language; each greets in the UI language before the first question
(`characters.js`, `greetings`). The characters were drawn for this project (a generated character sheet).

## The art

`art/prepare.py` turns the sheet into the layers the rig animates, once (outputs committed):

```bash
uv run --with numpy --with scipy --with pillow python avatar/2d/art/prepare.py
```

Per character it cuts the portrait out of the sheet's background, lifts the brows out as their own images (they
move), paints the brows and the mouth out of the portrait (a smooth fill from the skin around them; around Luca's
beard only the mouth's own lines and his small lower lip, so the beard stays the drawing's), finds the eyes (the eye white) and samples the colours the drawn parts need: the lids'
skin, the lips, the line. The mouth is anchored on the sheet's own line (its seam and how far its corners curve up); Luca's lower lip
is measured (gap, size, colour) and drawn by the rig, moving with the jaw. It writes `<id>.webp`, `<id>-brow-l|r.webp` and `anchors.js` (positions in the
portrait's pixels). The boxes it starts from (brows, eyes, mouth) are at the top of the script: a new sheet = new
boxes.

## Demo

```bash
cd avatar && python3 -m http.server 8099     # then http://127.0.0.1:8099/2d/
```

It shows every mode, emotion, reaction and gesture, and speaks real cached answers (`../cache/`, ElevenLabs audio
with word and letter timings: no key, no credit). `?c=chloe` / `?c=luca` picks the character.

## What it does

| When | What the character does |
|---|---|
| idle | breathes, shifts its weight, blinks (now and then twice), small eye movements; every 7-14 s a glance, a head tilt, a smile or a deep breath |
| listen | leans in, brows up, eyes on the customer; a nod (sometimes two) when the customer pauses after speaking (`level`) |
| think | a small "got it" nod, then looks up to the side, a slight frown, thought dots; often a hand to the chin |
| speak | lip sync, head beats on some words, a brow flash on long words, blinks in the pauses; the answer's gesture at the start and a second one halfway through a long answer |
| after | a nod and a smile, or a slow nod after a serious answer |

The face of an answer (`emotionFor`) comes from what the app already sends: the label first (EMERGENCY = concerned;
MEDICAL_REFER, HANDOVER = empathetic; SCOPE_HANDOVER = apologetic; REFUSE, PII_HANDOVER = serious; REDIRECT = warm,
as their tones in `config/responses.yaml`), then
the TTS tone (serious), then `style.avatar.mood` (happy) and the warm tone. A bust has no hands, so each gesture of
`config/responses.yaml` is what the head, brows and shoulders do with it: `index` = a lean in, brows up, a firm nod;
`handup` = upright and still, eyes open; `side` = a look and a turn to the side; `shrug` = shoulders up, brows up, a
tilt and a small smile; `chin` (thinking) = the head down to one side, eyes up; `wave` = a smile, brows and a
tilted nod.

**Lip sync** (`visemes.js`): every letter of a word gets a mouth shape (13 shapes, with the digraphs that change
the mouth: sch, ch, ou, ei, ...). The letter timestamps of the voice (`wchars`) place each one; without them the
letters are spread over the word, and without word timings the words over the audio. Digits get the vowel of
the spoken number, so "144" moves the mouth. How far the mouth opens
follows the loudness of the voice at that moment (an AnalyserNode). The lips always close fully on p, b and m. The
mouth leads the sound by 45 ms.

`prefers-reduced-motion` (followed live): head, body, breathing and gestures at 25 %; lip sync and blinks stay.

## API

```js
import { createAvatar2d, pcmToAudioBuffer } from "css-avatar/2d/avatar2d.js";

const avatar = createAvatar2d(el, { character: "lea", audioCtx });   // el: any sized box; the SVG fills it
avatar.listen(levelFn);        // the customer speaks; levelFn() = loudness 0..1 (or null when typing)
avatar.think();
await avatar.speak({ audio, words, wtimes, wdurations, wchars, text,
                     style: { mood, gesture, tone, behaviour, later } });   // plays the audio itself
avatar.speaking(levelFn, style);   // or: the app plays a stream, the mouth follows its level
avatar.stop();                     // barge-in
avatar.wave(); avatar.feel("empathetic"); avatar.react("nod"); avatar.gesture("index"); avatar.frame("close");
await avatar.show("luca");
```

Types: `avatar2d.d.ts`. `web/src/avatar/adapter.ts` wraps it as the app's `AvatarView` (kind `"2d"`).

## Files

| File | What |
|---|---|
| `characters.js` | the three characters: name, region, gender, their art files, greetings |
| `art/` | the portraits and brows (WebP), `anchors.js` (where the parts sit, their colours), `prepare.py`, `source/sheet.jpg` |
| `rig.js` | the drawing: the portrait as layered SVG and `apply(pose)` (lean, tilt, nod, breathing, shrug; gaze, lids, brows, a parametric mouth in the sheet's style, blush, thought dots; the camera and its fades) |
| `visemes.js` | letters to mouth shapes, the shape timeline of timed speech |
| `avatar2d.js` | the behaviour: modes, emotions, movements, gestures, lip sync, the API |
| `index.html`, `demo.js`, `demo.css` | the demo page |
