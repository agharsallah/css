// Avatar prototype: TalkingHead (three.js) + ElevenLabs voice with word timings for lip sync.
// Facial expression (mood) and gestures follow the bot's behaviour label, i.e. the guardrails verdict / router route.
import { TalkingHead } from "talkinghead";
import { HEAD_LIGHT_OPTIONS, applyLook, startIdleLife, studioLights } from "./look.js";
import { applyHair } from "./hair.js";
import { applySkin } from "./skin.js";
import { applyRender } from "./render.js";
import { speakWithLipsync, stressPeaks } from "./lipsync.js";
import { makeMotion } from "./motion.js";

// Comparison switches: ?fx=old (no film rendering, skin and eye shading), ?emph=0 (no brows/nods/blinks on stress).
const PARAMS = new URLSearchParams(location.search);
const FX = PARAMS.get("fx") !== "old";
const EMPHASIS = PARAMS.has("emph") ? Number(PARAMS.get("emph")) : 1;

// Lip sync: Audio2Face by default; ?lipsync=letters (letter timings) or ?lipsync=old (TalkingHead's own), to compare.
const LIPSYNC = new URLSearchParams(location.search).get("lipsync") || "a2f";
// ?style=toon: the stylised characters from blender/stylise.py (bigger eyes, smooth skin), to compare.
const TOON = new URLSearchParams(location.search).get("style") === "toon" ? "_toon" : "";

// Behaviour -> how the avatar looks and moves while answering.
//   mood:     TalkingHead mood for the whole answer (neutral, happy, ...)
//   gesture:  hand gesture at the start (handup, index, ok, thumbup, thumbdown, side, shrug)
//   later:    a second gesture in the middle of a long answer
//   after:    the face when the answer is done
const STYLE = {
  ANSWER:         { mood: "happy",   gesture: "index",  later: "side",  after: "🙂", label: "freundlich, erklärend" },
  GUIDE:          { mood: "happy",   gesture: "side",   later: "index", after: "🙂", label: "freundlich, zeigt den Weg" },
  CALCULATE:      { mood: "neutral", gesture: "index",  later: "index", after: "🙂", label: "konzentriert, rechnet vor" },
  CLARIFY:        { mood: "neutral", gesture: "shrug",  after: "🙂", label: "fragt nach" },
  EMERGENCY:      { mood: "neutral", gesture: "handup", after: "😐", serious: true, label: "ernst, ruhig, klar" },
  MEDICAL_REFER:  { mood: "neutral", gesture: "side",   after: "🙂", label: "ruhig, verweist weiter" },
  PII_HANDOVER:   { mood: "neutral", gesture: "side",   after: "🙂", label: "sachlich, verweist auf myCSS" },
  SCOPE_HANDOVER: { mood: "neutral", gesture: "side",   after: "🙂", label: "sachlich, verweist weiter" },
  REFUSE:         { mood: "neutral", gesture: "handup", after: "😐", label: "bestimmt, höflich" },
  REDIRECT:       { mood: "happy",   gesture: "shrug",  after: "🙂", label: "locker, lenkt zurück" },
  DISCLOSE:       { mood: "happy",   gesture: "index",  after: "🙂", label: "offen, erklärt sich" },
};
// Behaviours whose answers get small hand beats on the stressed words (motion.js). The serious ones keep their
// single, clear hand gesture instead.
const TALKING_ANIM = new Set(["ANSWER", "GUIDE", "CALCULATE", "DISCLOSE", "REDIRECT", "CLARIFY"]);

// Rocketbox characters (MIT) converted by blender/rocketbox_rig.py. With the arms down, Rocketbox's suit shoulders
// stay square and high; turning the collar bones down a little (radians) gives a natural slope.
const lowerShoulders = (a) => ({ baseline: {}, retarget: { LeftShoulder: { ry: a }, RightShoulder: { ry: -a } } });
// The first file that exists is used: the Rocketbox character, else the CC0 placeholder.
const AVATARS = {
  f: { label: "Frau", body: "F", candidates: [{ url: `/avatars/female${TOON}.glb`, ...lowerShoulders(0.3) }, { url: "/avatars/mpfb.glb", baseline: {} }],
       greeting: "Grüezi! Ich bin die digitale Assistentin der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und " +
                 "Prämien. Wie kann ich Ihnen helfen?" },
  // The man's suit is very wide: lowered less (0.4 made a coat-hanger slope) and the arms set 15 % closer in.
  m: { label: "Mann", body: "M", candidates: [{ url: `/avatars/male${TOON}.glb`, ...lowerShoulders(0.25), shoulders: 0.85 }],
       greeting: "Grüezi! Ich bin der digitale Assistent der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und " +
                 "Prämien. Wie kann ich Ihnen helfen?" },
};
// Body language (motion.js) rests on Mixamo's "Breathing Idle" (FBX, "Without Skin"), see README; used if the file
// exists. ?anim=off: TalkingHead's own body movement and hand gestures only, to compare.
const ANIMS = PARAMS.get("anim") === "off" ? {} : { idle: "/animations/idle.fbx" };
// Behaviours that end with a short nod: the friendly, informative answers.
const NOD_AFTER = new Set(["ANSWER", "GUIDE", "CALCULATE", "DISCLOSE"]);
const DIALECTS = { basel: "Basel", bern: "Bern", wallis: "Wallis", innerschweiz: "Luzern", romandie: "Romandie (FR)" };

const $ = (id) => document.getElementById(id);
const audioCtx = new AudioContext();
let head, motion, cases = [], questionAudio = null, runId = 0;
let who = "f";           // which avatar is shown; its gender also picks the answer voice

// Video mode (switch "Darstellung", or ?view=video): photoreal videos rendered in advance with LongCat-Video-Avatar
// (research/longcat-avatar), web/videos/<answer key>.mp4; the server says which answer has one. While idle or
// listening the avatar's still is shown. Answers without a video, and avatars without a still, use the 3D avatar.
const STILLS = { f: "/videos/f.jpg", m: "/videos/m.jpg" };
let view = PARAMS.get("view") === "video" ? "video" : "3d";
const videoMode = () => view === "video" && !!STILLS[who];

function showStage(mode) {
  document.querySelector(".stage").classList.toggle("video", mode === "video");
  $("video").hidden = mode !== "video";
}

// Back to rest: the still in video mode, else the 3D avatar.
function videoRest() {
  const v = $("video");
  v.pause();
  v.removeAttribute("src");
  if (videoMode()) { v.poster = STILLS[who]; v.load(); showStage("video"); } else showStage("3d");
}

function playVideo(url, style, run) {
  const v = $("video");
  v.src = url;
  showStage("video");
  setState(`spricht · ${style.label} · Video`);
  v.onended = () => { if (run === runId) { videoRest(); setState("bereit"); } };
  return v.play();
}
const files = {};        // avatar id -> the candidate that exists
const anims = {};        // animation name -> url, only for files that exist

async function exists(url) {
  try { return (await fetch(url, { method: "HEAD" })).ok; } catch { return false; }
}

async function findFiles() {
  for (const [id, a] of Object.entries(AVATARS)) {
    for (const c of a.candidates) if (await exists(c.url)) { files[id] = c; break; }
    const opt = $("who").querySelector(`option[value="${id}"]`);
    opt.disabled = !files[id];
    opt.textContent = a.label + (files[id] ? (files[id].url.includes("mpfb") ? " (Platzhalter)" : "") : " (Datei fehlt)");
  }
  for (const [name, url] of Object.entries(ANIMS)) if (await exists(url)) anims[name] = url;
}

async function showAvatar(id) {
  const a = AVATARS[id], f = files[id];
  $("loading").hidden = false;
  await head.showAvatar(
    { url: f.url, body: a.body, avatarMood: "neutral", lipsyncLang: "de", baseline: f.baseline, retarget: f.retarget },
    (ev) => { if (ev.lengthComputable) $("loading").textContent = `Avatar wird geladen … ${Math.round(100 * ev.loaded / ev.total)} %`; },
  );
  // Narrower shoulders: the arm joints move towards the collar bones, and the mesh follows. (The clips animate
  // only rotations and the hips' position, so this holds.)
  if (f.shoulders) for (const n of ["LeftArm", "RightArm"]) head.armature.getObjectByName(n)?.position.multiplyScalar(f.shoulders);
  applyLook(head);
  // ?hair=old: the painted hair as it was, to compare
  if (new URLSearchParams(location.search).get("hair") !== "old") window.hair = applyHair(head, id, studioLights());
  if (FX) {
    window.skin = applySkin(head, studioLights());
    applyRender(head);
  }
  $("loading").hidden = true;
  who = id;
}

function setState(s) { $("state").textContent = s; }
function showError(msg) { $("error").textContent = msg; $("error").hidden = !msg; }

async function init() {
  head = new TalkingHead($("avatar"), {
    audioCtx,
    lipsyncModules: ["de", "fr"],
    lipsyncLang: "de",
    cameraView: "upper",
    avatarMood: "neutral",
    cameraZoomEnable: true,
    modelFPS: 30,
    avatarIdleHeadMove: 0.6,
    ...HEAD_LIGHT_OPTIONS,
  });
  await findFiles();
  if (!files.f && !files.m) throw new Error("Kein Avatar gefunden: siehe README (web/avatars/).");
  await showAvatar(files.f ? "f" : "m");
  $("who").value = who;
  motion = makeMotion(head, anims);
  window.motion = motion;  // for tuning in the console: motion.pose
  await motion.preload();
  $("who").addEventListener("change", async (e) => {
    stopAll(); await showAvatar(e.target.value); motion.idle(); videoRest();
  });
  $("view").value = view;
  $("view").addEventListener("change", (e) => { view = e.target.value; stopAll(); });
  videoRest();
  startIdleLife(head, () => head.isSpeaking || (questionAudio && !questionAudio.paused));
  window.head = head;  // for trying moods and gestures in the browser console: head.playGesture("ok")
  document.addEventListener("visibilitychange", () => (document.hidden ? head.stop() : head.start()));
}

async function loadCases() {
  cases = await (await fetch("/api/cases")).json();
  const box = $("cases");
  for (const [key, name] of Object.entries(DIALECTS)) {
    const group = cases.filter((c) => c.dialect === key);
    if (!group.length) continue;
    box.insertAdjacentHTML("beforeend", `<h2>${name}</h2>`);
    for (const c of group) {
      const b = document.createElement("button");
      b.className = "case";
      b.dataset.id = c.id;
      b.innerHTML = `<b>${c.id}</b><span class="badge ${c.behaviour}">${c.behaviour}</span>` +
        `<span class="q"></span>`;
      b.querySelector(".q").textContent = c.question;
      b.addEventListener("click", () => play(c, b));
      box.appendChild(b);
    }
  }
}

// ElevenLabs PCM (base64, 16-bit little endian, mono) -> AudioBuffer
function toAudioBuffer(b64, rate) {
  const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
  const pcm = new Int16Array(bytes.buffer, 0, bytes.length >> 1);
  const buf = audioCtx.createBuffer(1, pcm.length, rate);
  const ch = buf.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
  return buf;
}

async function fetchSpeech(text, lang) {
  const r = await fetch("/api/tts", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, lang, gender: who }),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || `TTS ${r.status}`);
  return data;
}

function stopAll() {
  runId++;
  if (questionAudio) { questionAudio.pause(); questionAudio = null; }
  head?.stopSpeaking();
  head?.stopGesture(300);
  motion?.idle();
  head?.setMood("neutral");
  videoRest();
  setState("bereit");
}

function playClip(url) {
  return new Promise((resolve) => {
    questionAudio = new Audio(url);
    questionAudio.addEventListener("ended", resolve);
    questionAudio.addEventListener("error", resolve);
    questionAudio.play().catch(resolve);
  });
}

async function speak(text, lang, style, run) {
  const speech = await fetchSpeech(text, lang);
  if (run !== runId) return;
  if (videoMode()) {
    if (speech.video) return playVideo(speech.video, style, run);
    showStage("3d");  // no video for this answer: the 3D avatar answers, then the still comes back
  }
  const total = speech.wtimes.length ? speech.wtimes.at(-1) + speech.wdurations.at(-1) : 0;
  const audio = {
    audio: toAudioBuffer(speech.audio, speech.sampleRate),
    words: speech.words, wtimes: speech.wtimes, wdurations: speech.wdurations,
    markers: [], mtimes: [],
  };
  // With Mixamo talking clips the body moves naturally on its own; otherwise TalkingHead's hand gestures.
  const bodyAnim = motion.canTalk && style.anim !== false && TALKING_ANIM.has(style.behaviour);
  if (!bodyAnim && style.later && total > 7000) {  // a second gesture halfway through a long answer
    audio.markers.push(() => motion.gesture(style.later, 2.5, true));
    audio.mtimes.push(Math.round(total * 0.45));
  }
  head.setMood(style.mood);
  head.speakMarker(() => {
    setState(`spricht · ${style.label}`);
    if (!(bodyAnim && motion.talk(stressPeaks(audio.audio))) && style.gesture) {
      motion.gesture(style.gesture, style.serious ? 3.5 : 2.5);
    }
    head.makeEyeContact(total);
  });
  if (LIPSYNC === "old") head.speakAudio(audio, { lipsyncLang: lang });
  else speakWithLipsync(head, speech, audio.audio, lang, audio.markers, audio.mtimes, LIPSYNC, EMPHASIS);
  head.speakMarker(() => {
    if (run !== runId) return;
    motion.done(NOD_AFTER.has(style.behaviour));
    head.setMood("neutral");
    if (style.after) head.playGesture(style.after, 2);
    if (videoMode()) videoRest();
    setState("bereit");
  });
}

async function play(c, button) {
  stopAll();
  const run = runId;
  showError("");
  document.querySelectorAll(".case.active").forEach((el) => el.classList.remove("active"));
  button?.classList.add("active");
  await audioCtx.resume();
  const style = { ...(STYLE[c.behaviour] || STYLE.ANSWER), behaviour: c.behaviour };

  // The answer is fetched while the question plays, so there is no pause after it.
  const answerReady = fetchSpeech(c.answer, c.lang).catch((e) => e);

  $("answer").hidden = true;
  const q = $("question");
  q.innerHTML = "";
  q.append(c.question);
  if (c.question_std && c.question_std !== c.question) {
    const s = document.createElement("small");
    s.textContent = c.question_std;
    q.append(s);
  }
  q.hidden = false;

  const clip = c.clips[$("qvoice").value] || Object.values(c.clips)[0];
  if (clip && !$("skipq").checked) {
    setState(`hört zu · ${DIALECTS[c.dialect]}`);
    head.setMood("neutral");
    head.makeEyeContact(15000);
    await playClip(clip);
    if (run !== runId) return;
  }

  setState("denkt nach …");
  const ready = await answerReady;
  if (run !== runId) return;
  if (ready instanceof Error) { showError(ready.message); setState("Fehler"); return; }

  const a = $("answer");
  a.innerHTML = "";
  a.append(c.answer);
  if (c.source) {
    const s = document.createElement("span");
    s.className = "src";
    s.textContent = `Quelle: ${c.source}`;
    a.append(document.createElement("br"), s);
  }
  a.hidden = false;
  try { await speak(c.answer, c.lang, style, run); } catch (e) { showError(e.message); setState("Fehler"); }
}

$("stop").addEventListener("click", stopAll);
$("greet").addEventListener("click", async () => {
  stopAll();
  const run = runId;
  await audioCtx.resume();
  $("question").hidden = true;
  const greeting = AVATARS[who].greeting;
  const a = $("answer");
  a.textContent = greeting;
  a.hidden = false;
  head.setMood("happy");
  motion.wave();
  try {
    await speak(greeting, "de", { mood: "happy", gesture: null, after: "🙂",
                                  label: "begrüsst", behaviour: "GREETING" }, run);
  } catch (e) { showError(e.message); }
});

try {
  await Promise.all([init(), loadCases()]);
} catch (e) {
  $("loading").textContent = "Fehler beim Laden – siehe Konsole";
  showError(String(e?.message || e));
  console.error(e);
}
