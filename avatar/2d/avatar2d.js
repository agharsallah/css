// The 2D avatar: what the character does, frame by frame. rig.js draws; this decides the numbers.
//
//   idle    breathing, blinks, small eye movements, now and then a glance, a head tilt or a smile
//   listen  leans in, brows up, eyes on the customer; a small nod when they pause
//   think   looks up to the side, a slight frown, thought dots
//   speak   lip sync (letter timings of the voice + its loudness), head beats on stressed words, the answer's
//           emotion and its gesture (config/responses.yaml `avatar`), then a closing nod
//
// The same calls as the 3D avatar (avatar/web/avatar.js) so web/ can use either: listen, think, speak, stop, wave,
// show. No dependencies, no build step.

import { CHARACTERS2D, CHARACTER_IDS } from "./characters.js";
import { buildRig, REST, REST_ARM } from "./rig.js";
import { SHAPES, shapeAt, shapeTimeline } from "./visemes.js";

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
const smooth = (u) => u * u * (3 - 2 * u);
/** 0 -> 1 -> 0 over u in 0..1: rises over `a`, holds, falls over the last `r` */
const env = (u, a = 0.2, r = 0.25) => (u < a ? smooth(u / a) : u > 1 - r ? smooth((1 - u) / r) : 1);
const bell = (u) => Math.sin(Math.PI * clamp(u, 0, 1));
/** seconds of quiet after which the camera goes back to the full figure */
const FULL_AFTER_S = 25;

/** Base faces. Added to REST. */
export const EMOTIONS = {
  neutral: { smile: 0.18 },
  happy: { smile: 0.85, cheek: 0.45, browL: 0.15, browR: 0.15 },
  warm: { smile: 0.42, cheek: 0.2, headTilt: 3 },
  empathetic: { smile: 0.1, browInner: 0.55, headTilt: 4, eyeOpen: -0.04 },
  serious: { smile: 0, browFurrow: 0.15, browInner: 0.2 },
  concerned: { smile: -0.1, browInner: 0.75, browFurrow: 0.12 },
  apologetic: { smile: 0.06, browInner: 0.6, headTilt: -4, gazeY: 0.12 },
  surprised: { browL: 0.9, browR: 0.9, eyeOpen: 0.22, smile: 0.1 },
};

/** The answer's face from its style (TurnResult.style + the label): reviewed responses keep their tone. */
export function emotionFor(style = {}) {
  const b = style.behaviour;
  if (b === "EMERGENCY") return "concerned";
  if (b === "MEDICAL_REFER" || b === "HANDOVER") return "empathetic";
  if (b === "REFUSE" || b === "SCOPE_HANDOVER" || b === "REDIRECT") return "apologetic";
  if (b === "PII_HANDOVER" || style.serious || style.tone === "serious") return "serious";
  if (style.mood === "happy") return "happy";
  if (style.tone === "warm") return "warm";
  return "neutral";
}

// how fast each number follows its target (seconds); not listed: 0.12
const TAU = {
  open: 0.045, wide: 0.06, round: 0.06, gazeX: 0.07, gazeY: 0.07, headX: 0.3, headY: 0.18, headTilt: 0.35,
  headTurn: 0.3, bodyY: 0.4, lean: 0.6, shrug: 0.15, think: 0.25, smile: 0.18, sway: 0.8, zoom: 0.55,
  armRs: 0.13, armRe: 0.11, armLs: 0.13, armLe: 0.11,
};

/** Spread the words of `text` over `ms` (voices without word timings), longer words longer. */
export function spreadWords(text, ms) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  const total = words.reduce((s, w) => s + w.length + 1, 0) || 1;
  let t = 0;
  const wtimes = [], wdurations = [];
  for (const w of words) {
    const d = ((w.length + 1) / total) * ms;
    wtimes.push(t);
    wdurations.push(d * 0.88);
    t += d;
  }
  return { words, wtimes, wdurations };
}

/**
 * createAvatar2d(el, { character: "lea" | "chloe" | "luca", audioCtx }) -> the avatar.
 * `el` gets the SVG; size it with CSS (the SVG fills it, feet at the bottom).
 */
export function createAvatar2d(el, opts = {}) {
  const audioCtx = opts.audioCtx ?? new AudioContext();
  const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const motionScale = reduced ? 0.3 : 1;

  let charId = CHARACTERS2D[opts.character] ? opts.character : CHARACTER_IDS[0];
  let rig = buildRig(el, CHARACTERS2D[charId]);

  const cur = { ...REST };
  let mode = "idle";
  let modeSince = 0;
  let emotion = "neutral";
  let actions = [];             // { t0, dur, fn(u, p) }
  let nextBlink = 1.5, nextSaccade = 0.5, nextBeat = 6, nextThinkGaze = 0;
  let saccade = { x: 0, y: 0 };
  let thinkGaze = { x: -0.55, y: -0.65 };
  let listenSide = 1;

  // listening: back-channel nods on the customer's pauses
  let levelFn = null;
  let voiced = 0, silent = 0, lastNod = 0;

  // speaking
  let speech = null;            // { src, startAt, timeline, words, wtimes, lastWord, resolve, level }
  let peak = 0.02;
  const analyser = audioCtx.createAnalyser();
  analyser.fftSize = 512;
  analyser.connect(audioCtx.destination);
  const buf = new Float32Array(analyser.fftSize);

  const now = () => performance.now() / 1000;

  function act(dur, fn) {
    actions.push({ t0: now(), dur, fn });
  }
  function clearGestures() {
    actions = actions.filter((a) => !a.gesture);
  }
  function gestureAct(dur, fn) {
    clearGestures();
    actions.push({ t0: now(), dur, fn, gesture: true });
  }

  // --- small movements --------------------------------------------------------------------------------------
  const moves = {
    nod: (amount = 1) => act(0.55, (u, p) => { p.headY += 5 * amount * bell(u); p.headTilt += 0.8 * amount * bell(u); }),
    doubleNod: () => act(0.95, (u, p) => { p.headY += 3.8 * Math.abs(Math.sin(2 * Math.PI * u)); }),
    slowNod: () => act(1.1, (u, p) => { p.headY += 3.5 * bell(u); p.eyeOpen -= 0.15 * bell(u); }),
    tilt: (deg = pick([-5, 5])) => act(2.2, (u, p) => { p.headTilt += deg * env(u, 0.3, 0.35); }),
    glance: () => {
      const x = pick([-0.75, 0.75]), y = rand(-0.3, 0.15);
      act(1.3, (u, p) => { const e = env(u, 0.12, 0.2); p.gazeX += x * e; p.gazeY += y * e; p.headTurn += x * 0.25 * e; });
    },
    smile: () => act(1.6, (u, p) => { const e = env(u, 0.25, 0.4); p.smile += 0.45 * e; p.cheek += 0.35 * e; }),
    breathDeep: () => act(2.4, (u, p) => { p.bodyY -= 2.5 * bell(u); p.headY -= 1.5 * bell(u); }),
    browFlash: () => act(0.5, (u, p) => { p.browL += 0.45 * bell(u); p.browR += 0.45 * bell(u); }),
    surprised: () => act(1.0, (u, p) => {
      const e = env(u, 0.1, 0.5);
      p.browL += 0.9 * e; p.browR += 0.9 * e; p.eyeOpen += 0.22 * e; p.headY -= 2 * e;
      if (!speech) { p.open += 0.22 * e; p.round += 0.5 * e; }
    }),
  };

  // --- gestures (config/responses.yaml `gesture`) -----------------------------------------------------------
  // The arms (rig.js). Targets are absolute (degrees, clockwise; the elbow relative to the upper arm); the R arm
  // (viewer's right) does the single-hand gestures: its forearm swings out and up (negative), across the body
  // (positive). `e` blends from the rest pose to the target.
  const raiseR = (p, e, s, el, hand) => {
    p.armRs += (s - REST_ARM.Rs) * e; p.armRe += (el - REST_ARM.Re) * e;
    if (e > 0.45) p.handR = hand;
  };
  const raiseL = (p, e, s, el, hand) => {
    p.armLs += (s - REST_ARM.Ls) * e; p.armLe += (el - REST_ARM.Le) * e;
    if (e > 0.45) p.handL = hand;
  };
  const gestures = {
    index: () => gestureAct(2.0, (u, p) => {
      const e = env(u, 0.2, 0.25);
      raiseR(p, e, -35, -160 + 5 * Math.sin(u * Math.PI * 4) * e, 2);
      p.browL += 0.25 * e; p.browR += 0.25 * e; p.headTilt += 2 * e;
    }),
    handup: () => gestureAct(2.0, (u, p) => {
      const e = env(u, 0.18, 0.25);
      raiseR(p, e, -30, -150, 1);
    }),
    side: () => gestureAct(1.9, (u, p) => {
      const e = env(u, 0.24, 0.3);
      raiseR(p, e, -8, -142, 1);
      p.headTurn += 0.35 * e; p.headTilt += 2 * e;
    }),
    shrug: () => gestureAct(1.5, (u, p) => {
      const e = env(u, 0.25, 0.35);
      p.shrug += e; p.browL += 0.5 * e; p.browR += 0.5 * e; p.headTilt += 5 * e; p.smile += 0.15 * e;
      raiseR(p, e, -6, -26, 1); raiseL(p, e, 6, 26, 1);
    }),
    // a hand to the chin (thinking)
    chin: () => gestureAct(3.2, (u, p) => {
      const e = env(u, 0.18, 0.2);
      raiseR(p, e, 10, 161, 0);
    }),
  };

  function wave() {
    gestureAct(2.4, (u, p) => {
      const e = env(u, 0.16, 0.2);
      raiseR(p, e, -40, -165 + 18 * Math.sin(u * Math.PI * 8) * e, 1);
      p.smile += 0.4 * e; p.cheek += 0.3 * e; p.browL += 0.2 * e; p.browR += 0.2 * e; p.headTilt += 3 * e;
    });
  }

  // --- modes -------------------------------------------------------------------------------------------------
  // the camera: the full figure before the conversation, closer (to the hips) once it starts; back to the full
  // figure after a quiet while
  let framing = 0;
  let framed = 0;
  function setMode(m) {
    mode = m;
    modeSince = now();
    if (m !== "idle") { framing = 1; framed = now(); }
  }

  function endSpeech(stopped) {
    if (!speech) return;
    const s = speech;
    speech = null;
    try { s.src?.stop(); } catch { /* already ended */ }
    s.src?.disconnect();
    const style = s.style || {};
    if (!stopped) {
      // the closing face: a nod, a smile unless the answer was serious
      const e = emotionFor(style);
      if (e === "concerned" || e === "serious" || e === "apologetic") moves.slowNod();
      else { moves.nod(0.8); moves.smile(); }
      setTimeout(() => { if (mode === "idle" && !speech) emotion = "neutral"; }, 2500);
    } else {
      emotion = "neutral";
    }
    setMode("idle");
    s.resolve?.();
  }

  // --- the frame ---------------------------------------------------------------------------------------------
  let raf = 0, last = now();
  function frame() {
    raf = requestAnimationFrame(frame);
    const t = now();
    const dt = Math.min(0.05, t - last);
    last = t;
    const p = { ...REST };
    for (const [k, v] of Object.entries(EMOTIONS[emotion] ?? {})) p[k] += v;

    // the camera
    if (mode === "idle" && !speech && framing && t - Math.max(framed, modeSince) > FULL_AFTER_S) framing = 0;
    p.zoom = framing;

    // life: breathing, a slow drift of the head, the weight shifting from one foot to the other
    p.breath = Math.sin((t * 2 * Math.PI) / 4.2);
    p.sway += (Math.sin(t * 0.21) * 0.9 + Math.sin(t * 0.53 + 2) * 0.3) * motionScale;
    p.headTilt += (Math.sin(t * 0.37) * 1.2 + Math.sin(t * 0.91 + 1) * 0.5) * motionScale;
    p.headX += Math.sin(t * 0.29 + 2) * 1.2 * motionScale;
    p.headTurn += Math.sin(t * 0.23) * 0.06;

    // small eye movements
    if (t > nextSaccade) {
      const r = mode === "speak" ? 0.12 : 0.18;
      saccade = { x: rand(-r, r), y: rand(-r * 0.6, r * 0.6) };
      nextSaccade = t + rand(0.6, 2.4);
    }
    p.gazeX += saccade.x;
    p.gazeY += saccade.y;

    const inMode = t - modeSince;
    if (mode === "idle") {
      if (t > nextBeat && !speech) {
        pick([moves.glance, moves.tilt, moves.smile, moves.breathDeep, moves.glance])();
        nextBeat = t + rand(7, 14);
      }
    } else if (mode === "listen") {
      const e = smooth(clamp(inMode / 0.5, 0, 1));
      p.lean += 0.65 * e; p.browL += 0.2 * e; p.browR += 0.2 * e; p.headTilt += 3 * listenSide * e; p.smile += 0.06;
      p.gazeX *= 0.5; p.gazeY *= 0.5;
      const lv = levelFn ? clamp(levelFn(), 0, 1) : 0;
      p.browL += lv * 0.15; p.browR += lv * 0.15;
      if (lv > 0.1) { voiced += dt; silent = 0; } else { silent += dt; }
      if (voiced > 0.7 && silent > 0.35 && t - lastNod > 1.8) {
        (Math.random() < 0.3 ? moves.doubleNod : moves.nod)(0.7);
        lastNod = t; voiced = 0;
      }
    } else if (mode === "think") {
      const e = smooth(clamp(inMode / 0.4, 0, 1));
      if (t > nextThinkGaze) {
        thinkGaze = pick([{ x: -0.55, y: -0.65 }, { x: -0.3, y: -0.75 }, { x: 0.45, y: -0.55 }, { x: -0.6, y: -0.4 }]);
        nextThinkGaze = t + rand(1.4, 2.6);
      }
      p.gazeX += thinkGaze.x * e; p.gazeY += thinkGaze.y * e;
      p.browFurrow += 0.22 * e; p.browR += 0.3 * e; p.mouthSide += 0.4 * e; p.smile -= 0.08 * e;
      p.headTilt -= 4 * e; p.headTurn += thinkGaze.x * 0.2 * e;
      p.think = smooth(clamp((inMode - 0.35) / 0.4, 0, 1));
    } else if (mode === "speak") {
      p.lean += 0.25; p.smile *= 0.6;
    }

    // the mouth
    if (speech) {
      let amp = 0;
      if (speech.level) amp = clamp(speech.level(), 0, 1);
      else {
        analyser.getFloatTimeDomainData(buf);
        let s = 0;
        for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
        const rms = Math.sqrt(s / buf.length);
        peak = Math.max(peak * 0.997, rms, 0.02);
        amp = clamp((rms / peak) * 1.15, 0, 1);
      }
      const ms = (audioCtx.currentTime - (speech.startAt ?? 0)) * 1000;
      let shape;
      if (speech.timeline?.length) {
        shape = SHAPES[shapeAt(speech.timeline, ms + 45)] ?? SHAPES.sil;   // a little ahead: the mouth leads the sound
      } else {
        // no timings: alternate shapes with the loudness
        shape = amp < 0.08 ? SHAPES.sil : pick([SHAPES.aa, SHAPES.E, SHAPES.O, SHAPES.DD, SHAPES.I]);
        if (t - (speech.lastShapeAt ?? 0) < 0.11) shape = speech.lastShape ?? shape;
        else { speech.lastShape = shape; speech.lastShapeAt = t; }
      }
      p.open = shape.close ? 0 : shape.open * (amp < 0.05 ? 0.25 : 0.4 + 0.75 * amp);
      p.wide = shape.wide; p.round = shape.round;
      if (shape.close) p.smile -= 0.05;

      // head beats on stressed words, brows on long ones, blinks in the gaps
      if (speech.wtimes) {
        let w = speech.lastWord;
        while (w + 1 < speech.wtimes.length && speech.wtimes[w + 1] <= ms) w++;
        if (w !== speech.lastWord) {
          speech.lastWord = w;
          const word = speech.words[w] || "";
          const gap = w > 0 ? speech.wtimes[w] - (speech.wtimes[w - 1] + (speech.wdurations?.[w - 1] ?? 0)) : 0;
          if (gap > 280 && Math.random() < 0.6) nextBlink = t;
          if (word.length > 6 && Math.random() < 0.3) moves.browFlash();
          else if (Math.random() < 0.22) moves.nod(rand(0.3, 0.6) * motionScale);
          else if (Math.random() < 0.12) moves.tilt(rand(-3, 3) * motionScale);
        }
      }
    }

    // actions (movements, gestures)
    actions = actions.filter((a) => {
      const u = (t - a.t0) / a.dur;
      if (u >= 1) return false;
      a.fn(clamp(u, 0, 1), p);
      return true;
    });

    // follow the targets
    for (const k of Object.keys(p)) {
      if (k === "breath" || k === "handR" || k === "handL") { cur[k] = p[k]; continue; }
      const tau = TAU[k] ?? 0.12;
      cur[k] += (p[k] - cur[k]) * (1 - Math.exp(-dt / tau));
    }

    // blinks: crisp, applied after the smoothing
    let blink = 1;
    if (t > nextBlink) {
      const u = (t - nextBlink) / 0.16;
      if (u >= 1) nextBlink = t + (Math.random() < 0.15 ? 0.25 : rand(2.2, 5.5));
      else blink = 1 - bell(u);
    }
    rig.apply({ ...cur, eyeOpen: cur.eyeOpen * blink });
  }
  raf = requestAnimationFrame(frame);

  // --- the API -----------------------------------------------------------------------------------------------
  const avatar = {
    get character() { return charId; },
    characters: CHARACTER_IDS,
    get audioCtx() { return audioCtx; },
    /** the current pose (read-only copy; tests and the demo) */
    get pose() { return { ...cur }; },
    get mode() { return mode; },

    /** the customer speaks (or types: no level) */
    listen(level = null) {
      if (speech) endSpeech(true);
      levelFn = level;
      voiced = 0; silent = 0;
      listenSide = Math.random() < 0.5 ? -1 : 1;
      emotion = "neutral";
      setMode("listen");
    },
    /** the answer is being prepared */
    think() {
      if (speech) endSpeech(true);
      levelFn = null;
      moves.nod(0.5);                            // "got it"
      setMode("think");
      if (Math.random() < 0.6) setTimeout(() => { if (mode === "think") gestures.chin(); }, 500);
    },
    idle() {
      if (speech) endSpeech(true);
      levelFn = null;
      setMode("idle");
    },
    /** a face for a while (or until the next answer): neutral, happy, warm, empathetic, serious, concerned, ... */
    feel(name) {
      if (EMOTIONS[name]) emotion = name;
    },
    /** the camera: "full" (the whole figure) or "close" (to the hips); the modes set it on their own */
    frame(kind) {
      framing = kind === "close" ? 1 : 0;
      framed = now();
    },
    /** a one-off reaction: nod, doubleNod, smile, surprised, glance, tilt, browFlash */
    react(kind) {
      moves[kind]?.();
    },
    gesture(name) {
      gestures[name]?.();
    },
    wave,

    /** the app plays a stream; the mouth follows `level` (0..1) */
    speaking(level, style = {}) {
      if (speech) endSpeech(true);
      emotion = emotionFor(style);
      gestures[style.gesture]?.();
      speech = { level, style, timeline: null, startAt: audioCtx.currentTime };
      setMode("speak");
    },

    /**
     * Speak `audio` (an AudioBuffer) lip-synced; resolves when done or stopped.
     * { audio, words, wtimes, wdurations, wchars, text, style: { mood, gesture, tone, serious, behaviour, later } }
     */
    async speak({ audio, words, wtimes, wdurations, wchars, text, style = {} }) {
      if (speech) endSpeech(true);
      if (audioCtx.state === "suspended") await audioCtx.resume();
      const timed = words?.length && wtimes ? { words, wtimes, wdurations, wchars }
        : spreadWords(text, audio.duration * 1000);
      const src = audioCtx.createBufferSource();
      src.buffer = audio;
      src.connect(analyser);
      const startAt = audioCtx.currentTime + 0.05;
      emotion = emotionFor(style);
      levelFn = null;
      setMode("speak");
      peak = 0.02;
      return new Promise((resolve) => {
        speech = { src, startAt, timeline: shapeTimeline(timed), words: timed.words, wtimes: timed.wtimes,
                   wdurations: timed.wdurations, lastWord: -1, resolve, style };
        const mine = speech;
        src.onended = () => { if (speech === mine) endSpeech(false); };
        src.start(startAt);
        gestures[style.gesture]?.();
        if (style.later && audio.duration > 6) {
          setTimeout(() => { if (speech === mine) gestures[style.later]?.(); }, (audio.duration * 1000) / 2);
        }
      });
    },

    /** barge-in: stop at once */
    stop() {
      endSpeech(true);
      clearGestures();
      levelFn = null;
      setMode("idle");
    },

    /** show another character */
    async show(id) {
      if (!CHARACTERS2D[id] || id === charId) return;
      charId = id;
      rig.dispose();
      rig = buildRig(el, CHARACTERS2D[id]);
      rig.apply(cur);
      moves.smile();
    },

    dispose() {
      cancelAnimationFrame(raf);
      endSpeech(true);
      analyser.disconnect();
      rig.dispose();
    },
  };
  return avatar;
}

/** 16-bit PCM (base64, mono) -> AudioBuffer, as the orchestrator's /v1/speech returns it with `timed: true`. */
export function pcmToAudioBuffer(audioCtx, b64, sampleRate) {
  const bin = atob(b64);
  const n = bin.length >> 1;
  const out = audioCtx.createBuffer(1, Math.max(1, n), sampleRate);   // an empty voice still gives a buffer
  const ch = out.getChannelData(0);
  for (let i = 0; i < n; i++) {
    let v = bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8);
    if (v >= 0x8000) v -= 0x10000;
    ch[i] = v / 0x8000;
  }
  return out;
}

export { CHARACTERS2D, CHARACTER_IDS };
