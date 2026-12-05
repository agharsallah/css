// A reusable 3D avatar: TalkingHead (three.js) with the studio look, hair, skin and film rendering of this folder,
// and lip sync from word timings. The demo page (app.js) and the voicebot app (web/) both use it.
//
//   const avatar = await createAvatar(el, { characters: found, character: "f" });
//   avatar.listen();                      // the user speaks: eye contact, neutral face
//   avatar.think();                       // the answer is being prepared
//   await avatar.speak({ audio, words, wtimes, wdurations, style, lang });   // resolves when done or stopped
//   avatar.stop();                        // barge-in: stop speaking and every gesture at once
//   avatar.wave();                        // the greeting wave
//   await avatar.sign({ text });          // "sign" an answer (demo hand shapes, as long as the text); stop() ends it
//   avatar.dance({ bpm, clock });         // dance until stop() (the app's /hidden page)
//
// Body language (motion.js): a calm customer adviser on a breathing idle (animations.idle), hands clasped, small
// hand beats on the stressed syllables of friendly answers, a nod after informative ones. Without the idle file:
// TalkingHead's own body movement and hand gestures.
//
// audio is an AudioBuffer (pcmToAudioBuffer() makes one from 16-bit PCM). words null: the words of `text` are
// spread over the audio's length (spreadWords()). style: { mood, gesture, later?, after?, serious?, anim?,
// behaviour? } (behaviour: the bot's label, e.g. ANSWER; it picks the beats and the nod).
import { TalkingHead } from "talkinghead";
import { LipsyncDe } from "talkinghead/lipsync-de.mjs";
import { LipsyncEn } from "talkinghead/lipsync-en.mjs";
import { LipsyncFr } from "talkinghead/lipsync-fr.mjs";
import { HEAD_LIGHT_OPTIONS, applyLook, startIdleLife, studioLights } from "./look.js";
import { applyHair } from "./hair.js";
import { applySkin } from "./skin.js";
import { applyRender } from "./render.js";
import { speakWithLipsync, stressPeaks } from "./lipsync.js";
import { makeMotion } from "./motion.js";

export { characters, animations, exists, findCharacters, findAnimations, webglAvailable } from "./characters.js";

// TalkingHead's lip-sync languages; others use the closest one (Italian is read with English rules).
const LIPSYNC_LANG = { de: "de", fr: "fr", en: "en", it: "en" };
const lipsyncLang = (lang) => LIPSYNC_LANG[(lang || "de").slice(0, 2)] || "de";

// Behaviours whose answers get small hand beats on the stressed words; the serious ones (EMERGENCY, REFUSE,
// handovers) keep their single, clear hand gesture instead.
export const BEAT_BEHAVIOURS = new Set(["ANSWER", "GUIDE", "CALCULATE", "DISCLOSE", "REDIRECT", "CLARIFY"]);
// Behaviours that end with a short nod: the friendly, informative answers.
export const NOD_BEHAVIOURS = new Set(["ANSWER", "GUIDE", "CALCULATE", "DISCLOSE"]);
// How long a signed answer lasts: per word, within [min, max] ms (a demo: long answers are not signed in full).
const SIGN_MS_PER_WORD = 380;
const SIGN_MS = [3000, 14000];

// 16-bit little-endian mono PCM (base64) -> AudioBuffer
export function pcmToAudioBuffer(audioCtx, b64, sampleRate) {
  const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
  const pcm = new Int16Array(bytes.buffer, 0, bytes.length >> 1);
  const buf = audioCtx.createBuffer(1, Math.max(1, pcm.length), sampleRate);
  const ch = buf.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
  return buf;
}

// A voice without word timings (Piper): spread the words over the audio, each in proportion to its letters,
// with a short pause between words. Good enough for lip sync; the mouth still follows the loudness.
export function spreadWords(text, durationMs) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  if (!words.length || !(durationMs > 0)) return { words: [], wtimes: [], wdurations: [] };
  const weight = words.map((w) => w.length + 2);
  const total = weight.reduce((a, b) => a + b, 0);
  const wtimes = [], wdurations = [];
  let t = 0;
  for (const w of weight) {
    const d = (durationMs * w) / total;
    wtimes.push(Math.round(t));
    wdurations.push(Math.max(1, Math.round(d * 0.85)));
    t += d;
  }
  return { words, wtimes, wdurations };
}

export async function createAvatar(el, opts = {}) {
  const {
    audioCtx = new AudioContext(),
    characters: found,          // { id: {url, baseline, retarget} } from findCharacters()
    bodies = {},                // { id: "F" | "M" }
    character,                  // which one to show first (default: the first found)
    animations: anims = {},     // { idle } url that exists (findAnimations(animations())); {}: TalkingHead's own
    talkingAnimFor = (style) => BEAT_BEHAVIOURS.has(style.behaviour),  // hand beats for this answer
    nodAfter = (style) => NOD_BEHAVIOURS.has(style.behaviour),         // a nod when this answer is done
    fx = true,                  // film rendering, skin and eye shading
    hair = true,                // the hair shading (false: the painted hair as it was)
    lipsync = "a2f",            // "a2f" (when the answer has it) | "letters" | "old" (TalkingHead's own)
    emphasis = 1,               // brows, nods, blinks on stressed syllables (0: off)
    onProgress = () => {},      // (percent) while a model loads
    isBusy = () => false,       // extra "busy" check for the idle movements (e.g. a question clip playing)
  } = opts;
  if (!found || !Object.keys(found).length) throw new Error("no avatar file");

  const head = new TalkingHead(el, {
    audioCtx,
    lipsyncModules: [],          // loaded below, statically: bundlers cannot follow TalkingHead's dynamic import
    lipsyncLang: "de",
    cameraView: "upper",
    avatarMood: "neutral",
    cameraZoomEnable: true,
    modelFPS: 30,
    avatarIdleHeadMove: 0.6,
    ...HEAD_LIGHT_OPTIONS,
  });
  head.lipsync.de = new LipsyncDe();
  head.lipsync.en = new LipsyncEn();
  head.lipsync.fr = new LipsyncFr();

  let current = null;
  const extras = {};    // the hair and skin controls of the shown character (for trying values in the console)
  let speaking = null;  // { done(), run } of the answer being spoken
  let run = 0;
  let motion = null;    // body language (motion.js), once the first character is shown

  async function show(id) {
    const f = found[id];
    if (!f) throw new Error(`no file for avatar ${id}`);
    await head.showAvatar(
      { url: f.url, body: bodies[id] || "F", avatarMood: "neutral", lipsyncLang: "de", baseline: f.baseline,
        retarget: f.retarget },
      (ev) => { if (ev.lengthComputable) onProgress(Math.round((100 * ev.loaded) / ev.total)); },
    );
    // Narrower shoulders: the arm joints move towards the collar bones, and the mesh follows. (The clips animate
    // only rotations and the hips' position, so this holds.)
    if (f.shoulders) {
      for (const n of ["LeftArm", "RightArm"]) head.armature.getObjectByName(n)?.position.multiplyScalar(f.shoulders);
    }
    applyLook(head);
    extras.hair = hair ? applyHair(head, id, studioLights()) : undefined;
    if (fx) {
      extras.skin = applySkin(head, studioLights());
      applyRender(head);
    }
    current = id;
  }

  function stop() {
    run++;
    head.stopSpeaking();
    head.stopGesture(300);
    if (motion) motion.idle();
    else head.stopAnimation();
    head.setMood("neutral");
    speaking?.done();
    speaking = null;
  }

  function listen() {
    stop();
    head.makeEyeContact(15000);
  }

  // The answer is being prepared: calm, neutral face, in the stance (no thinking pose: it read as game motion).
  function think({ gesture = null } = {}) {
    if (speaking) stop();
    head.setMood("neutral");
    if (gesture) motion.gesture(gesture, 1.4);
  }

  function wave() {
    if (speaking) stop();
    head.setMood("happy");
    motion.wave();
  }

  // The answer to a signed question, "signed" (a demo: standard hand shapes, not DSGS) for about as long as the
  // text would take: SIGN_MS_PER_WORD a word, within SIGN_MS. Resolves when done, or at once on stop().
  function sign({ text = "", ms } = {}) {
    if (speaking) stop();
    const words = String(text).split(/\s+/).filter(Boolean).length;
    const length = ms ?? Math.min(SIGN_MS[1], Math.max(SIGN_MS[0], words * SIGN_MS_PER_WORD));
    head.setMood("happy");
    head.makeEyeContact(length);
    return motion.sign(length).then(() => { head.setMood("neutral"); });
  }

  // The hidden fun mode: dance until stop(). opts: { bpm, clock } (clock: ms since a beat of the music).
  function dance(opts = {}) {
    if (speaking) stop();
    head.setMood("happy");
    motion.dance(opts);
  }

  // speech: { audio: AudioBuffer, words?, wtimes?, wdurations?, wchars?, a2f?, text?, style, lang }
  function speak(speech) {
    if (speaking) stop();  // a new answer replaces the one being spoken (a gesture started just before stays)
    const mine = ++run;
    const style = { mood: "neutral", ...(speech.style || {}) };
    const lang = lipsyncLang(speech.lang);
    const buffer = speech.audio;
    const timed = speech.words?.length ? speech : { ...speech, ...spreadWords(speech.text, buffer.duration * 1000) };
    const total = timed.wtimes.length ? timed.wtimes.at(-1) + timed.wdurations.at(-1) : buffer.duration * 1000;
    const markers = [], mtimes = [];
    // On the breathing idle the hands beat on the stressed syllables; otherwise TalkingHead's hand gestures.
    const beats = motion.canTalk && style.anim !== false && talkingAnimFor(style);
    if (!beats && style.later && total > 7000) {  // a second gesture halfway through a long answer
      markers.push(() => motion.gesture(style.later, 2.5, true));
      mtimes.push(Math.round(total * 0.45));
    }
    return new Promise((resolve) => {
      speaking = { done: resolve };
      head.setMood(style.mood);
      head.speakMarker(() => {
        if (mine !== run) return;
        if (!(beats && motion.talk(stressPeaks(buffer))) && style.gesture) {
          motion.gesture(style.gesture, style.serious ? 3.5 : 2.5);
        }
        head.makeEyeContact(total);
      });
      if (lipsync === "old") {
        head.speakAudio({ audio: buffer, words: timed.words, wtimes: timed.wtimes, wdurations: timed.wdurations,
                          markers, mtimes }, { lipsyncLang: lang });
      } else {
        speakWithLipsync(head, timed, buffer, lang, markers, mtimes, lipsync, emphasis);
      }
      head.speakMarker(() => {
        if (mine !== run) return;
        motion.done(nodAfter(style));
        head.setMood("neutral");
        if (style.after) head.playGesture(style.after, 2);
        speaking = null;
        resolve();
      });
    });
  }

  await show(character && found[character] ? character : Object.keys(found)[0]);
  motion = makeMotion(head, anims);
  await motion.preload();
  const stopIdle = startIdleLife(head, () => head.isSpeaking || motion.signing || motion.dancing || isBusy());
  const onVisibility = () => (document.hidden ? head.stop() : head.start());
  document.addEventListener("visibilitychange", onVisibility);

  return {
    head,
    audioCtx,
    extras,
    get character() { return current; },
    get motion() { return motion; },  // for tuning in the console: avatar.motion.pose
    show: async (id) => { stop(); await show(id); motion.buildTemplates(); motion.idle(); },
    listen,
    think,
    wave,
    sign,
    dance,
    speak,
    stop,
    dispose() {
      stop();
      stopIdle();
      document.removeEventListener("visibilitychange", onVisibility);
      head.dispose();
    },
  };
}
