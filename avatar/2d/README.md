# 2D avatar

The voicebot's avatar: three characters, full body, drawn as SVG in a cartoon style (dark outline, cel shading,
after the character sheet) and animated in code. No model file, no WebGL, no dependency, no build step; about
35 kB of JavaScript, shown at first paint. The camera shows the whole figure before the conversation and moves
closer (to the hips) once it starts; after 25 s of quiet it goes back to the full figure (`frame("full" | "close")`
sets it by hand).

| Character | Region | Gender (TTS voice) |
|---|---|---|
| **Lea** | Deutschschweiz | female |
| **Chloé** | Romandie | female |
| **Luca** | Ticino | male |

Every character speaks every language; each greets in the UI language before the first question
(`characters.js`, `greetings`). Clothes use the CSS palette (ui-design-token primitives). The characters are
original drawings, made for this project.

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
MEDICAL_REFER, HANDOVER = empathetic; REFUSE, SCOPE_HANDOVER, REDIRECT = apologetic; PII_HANDOVER = serious), then
the TTS tone (serious), then `style.avatar.mood` (happy) and the warm tone. The gestures of
`config/responses.yaml` map to arm movements (two-joint arms, three hand shapes): `index` = the forearm up, index
finger raised; `handup` = an open hand raised; `side` = an open hand up to the side and a head turn; `shrug` =
shoulders up, both hands open, brows and tilt.

**Lip sync** (`visemes.js`): every letter of a word gets a mouth shape (13 shapes, with the digraphs that change
the mouth: sch, ch, ou, ei, ...). The letter timestamps of the voice (`wchars`) place each one; without them the
letters are spread over the word, and without word timings the words over the audio. How far the mouth opens
follows the loudness of the voice at that moment (an AnalyserNode). The lips always close fully on p, b and m. The
mouth leads the sound by 45 ms.

`prefers-reduced-motion`: head and body movements at 30 %; lip sync and blinks stay.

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
| `characters.js` | the three characters: colours, hair style, greetings |
| `rig.js` | the drawing: layered SVG and `apply(pose)` (head, gaze, lids, brows, parametric mouth, arms and hands, breathing, shrug, weight shift, camera) |
| `visemes.js` | letters to mouth shapes, the shape timeline of timed speech |
| `avatar2d.js` | the behaviour: modes, emotions, movements, gestures, lip sync, the API |
| `index.html`, `demo.js`, `demo.css` | the demo page |
