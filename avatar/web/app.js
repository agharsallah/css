// Avatar prototype: TalkingHead (three.js) + ElevenLabs voice with word timings for lip sync.
// Facial expression (mood) and gestures follow the bot's behaviour label, i.e. the guardrails verdict / router route.
// The avatar itself (look, lip sync, speak/stop) is avatar.js; this page adds the evals50 cases around it.
import { animations, characters, createAvatar, findAnimations, findCharacters, pcmToAudioBuffer } from "./avatar.js";

// Comparison switches: ?fx=old (no film rendering, skin and eye shading), ?emph=0 (no brows/nods/blinks on stress).
const PARAMS = new URLSearchParams(location.search);
const FX = PARAMS.get("fx") !== "old";
const EMPHASIS = PARAMS.has("emph") ? Number(PARAMS.get("emph")) : 1;
// Lip sync: Audio2Face by default; ?lipsync=letters (letter timings) or ?lipsync=old (TalkingHead's own), to compare.
const LIPSYNC = PARAMS.get("lipsync") || "a2f";
// ?style=toon: the stylised characters from blender/stylise.py (bigger eyes, smooth skin), to compare.
const TOON = PARAMS.get("style") === "toon";
// ?hair=old: the painted hair as it was, to compare
const HAIR = PARAMS.get("hair") !== "old";

// Behaviour -> how the avatar looks and moves while answering.
//   mood:     TalkingHead mood for the whole answer (neutral, happy, ...)
//   gesture:  hand gesture at the start (handup, index, ok, thumbup, thumbdown, side, shrug)
//   later:    a second gesture in the middle of a long answer
//   after:    the face when the answer is done
const STYLE = {
  ANSWER:         { mood: "happy",   gesture: "index",  later: "side",  after: "🙂", label: "freundlich, erklärend" },
  GUIDE:          { mood: "happy",   gesture: "side",   later: "index", after: "🙂", label: "freundlich, zeigt den Weg" },
  CALCULATE:      { mood: "neutral", gesture: "index",  later: "index", after: "🙂", think: true, label: "konzentriert, rechnet vor" },
  CLARIFY:        { mood: "neutral", gesture: "shrug",  after: "🙂", label: "fragt nach" },
  EMERGENCY:      { mood: "neutral", gesture: "handup", after: "😐", serious: true, label: "ernst, ruhig, klar" },
  MEDICAL_REFER:  { mood: "neutral", gesture: "side",   after: "🙂", label: "ruhig, verweist weiter" },
  PII_HANDOVER:   { mood: "neutral", gesture: "side",   after: "🙂", label: "sachlich, verweist auf myCSS" },
  SCOPE_HANDOVER: { mood: "neutral", gesture: "side",   after: "🙂", label: "sachlich, verweist weiter" },
  REFUSE:         { mood: "neutral", gesture: "handup", after: "😐", label: "bestimmt, höflich" },
  REDIRECT:       { mood: "happy",   gesture: "shrug",  after: "🙂", label: "locker, lenkt zurück" },
  DISCLOSE:       { mood: "happy",   gesture: "index",  after: "🙂", label: "offen, erklärt sich" },
};
// Behaviours with a calm "talking" body animation (when animations/talking.fbx exists). The serious ones keep
// their single, clear hand gesture instead.
const TALKING_ANIM = new Set(["ANSWER", "GUIDE", "CALCULATE", "DISCLOSE", "REDIRECT", "CLARIFY"]);

const AVATARS = characters("/avatars/", { toon: TOON });
const DIALECTS = { basel: "Basel", bern: "Bern", wallis: "Wallis", innerschweiz: "Luzern", romandie: "Romandie (FR)" };

const $ = (id) => document.getElementById(id);
const audioCtx = new AudioContext();
let avatar, cases = [], questionAudio = null, runId = 0;
let files = {};          // avatar id -> the candidate file that exists
let anims = {};          // animation name -> url, only for files that exist

function setState(s) { $("state").textContent = s; }
function showError(msg) { $("error").textContent = msg; $("error").hidden = !msg; }
const who = () => avatar?.character || "f";

function listAvatars() {
  for (const [id, a] of Object.entries(AVATARS)) {
    const opt = $("who").querySelector(`option[value="${id}"]`);
    opt.disabled = !files[id];
    opt.textContent = a.label + (files[id] ? (files[id].url.includes("mpfb") ? " (Platzhalter)" : "") : " (Datei fehlt)");
  }
}

async function showAvatar(id) {
  $("loading").hidden = false;
  await avatar.show(id);
  window.hair = avatar.extras.hair;
  window.skin = avatar.extras.skin;
  $("loading").hidden = true;
}

async function init() {
  [files, anims] = await Promise.all([findCharacters(AVATARS), findAnimations(animations("/animations/"))]);
  listAvatars();
  if (!files.f && !files.m) throw new Error("Kein Avatar gefunden: siehe README (web/avatars/).");
  avatar = await createAvatar($("avatar"), {
    audioCtx,
    characters: files,
    bodies: Object.fromEntries(Object.entries(AVATARS).map(([id, a]) => [id, a.body])),
    character: files.f ? "f" : "m",
    animations: anims,
    talkingAnimFor: (style) => TALKING_ANIM.has(style.behaviour),
    fx: FX,
    hair: HAIR,
    lipsync: LIPSYNC,
    emphasis: EMPHASIS,
    onProgress: (p) => { $("loading").textContent = `Avatar wird geladen … ${p} %`; },
    isBusy: () => Boolean(questionAudio && !questionAudio.paused),
  });
  window.hair = avatar.extras.hair;
  window.skin = avatar.extras.skin;
  $("loading").hidden = true;
  $("who").value = who();
  $("who").addEventListener("change", async (e) => { stopAll(); await showAvatar(e.target.value); });
  window.head = avatar.head;  // for trying moods and gestures in the browser console: head.playGesture("ok")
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

async function fetchSpeech(text, lang) {
  const r = await fetch("/api/tts", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, lang, gender: who() }),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || `TTS ${r.status}`);
  return data;
}

function stopAll() {
  runId++;
  if (questionAudio) { questionAudio.pause(); questionAudio = null; }
  avatar?.stop();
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
  setState(`spricht · ${style.label}`);
  await avatar.speak({ ...speech, audio: pcmToAudioBuffer(audioCtx, speech.audio, speech.sampleRate), text, style,
                       lang });
  if (run === runId) setState("bereit");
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
    avatar.listen();
    await playClip(clip);
    if (run !== runId) return;
  }

  setState("denkt nach …");
  if (style.think) avatar.think();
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
  try {
    setState(`spricht · ${style.label}`);
    await avatar.speak({ ...ready, audio: pcmToAudioBuffer(audioCtx, ready.audio, ready.sampleRate), text: c.answer,
                         style, lang: c.lang });
    if (run === runId) setState("bereit");
  } catch (e) { showError(e.message); setState("Fehler"); }
}

$("stop").addEventListener("click", stopAll);
$("greet").addEventListener("click", async () => {
  stopAll();
  const run = runId;
  await audioCtx.resume();
  $("question").hidden = true;
  const greeting = AVATARS[who()].greeting;
  const a = $("answer");
  a.textContent = greeting;
  a.hidden = false;
  avatar.head.playGesture("👋", 2);
  if (anims.greeting) avatar.head.playAnimation(anims.greeting, null, 3);
  try {
    await speak(greeting, "de", { mood: "happy", gesture: anims.greeting ? null : "handup", after: "🙂",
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
