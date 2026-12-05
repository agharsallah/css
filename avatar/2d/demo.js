// Demo of the 2D avatar: the three characters, every mode, emotions, gestures and real cached answers
// (avatar/cache: ElevenLabs audio with word and letter timings, no credit spent).
import { CHARACTERS2D, CHARACTER_IDS, createAvatar2d, EMOTIONS, pcmToAudioBuffer } from "./avatar2d.js";
import { ART } from "./art/anchors.js";

const SAMPLES = [
  { label: "Answer: franchise", file: "fa6d17d85886b97b5c3b00f4", style: { mood: "happy", gesture: "index", behaviour: "CALCULATE" } },
  { label: "Emergency 144", file: "0661528d3103088038e2b25a", style: { mood: "neutral", gesture: "handup", tone: "serious", behaviour: "EMERGENCY" } },
  { label: "Cannot do that", file: "1643dcf9f1b9d9f5120e952b", style: { mood: "neutral", gesture: "shrug", behaviour: "SCOPE_HANDOVER" } },
  { label: "Greeting", file: "0922fdf1ab0163c17f53dad2", style: { mood: "happy", gesture: "side", behaviour: "ANSWER" } },
];

const q = new URLSearchParams(location.search);
document.getElementById("app").innerHTML = `
<div class="demo">
  <section class="stage"><div class="label"><b></b><span></span></div><div class="mode"></div><div class="figure"></div></section>
  <section class="panel">
    <div><h1>2D avatar</h1><p>The character sheet's own drawings, animated in code: blinks, gaze, brows, a lip-synced
      mouth (the voice's letter timings and loudness), breathing, nods, tilts. The sample answers are cached
      recordings (a female voice).</p></div>
    <div class="group"><h2>Character</h2><div class="row chars"></div></div>
    <div class="group"><h2>Mode</h2><div class="row modes"></div></div>
    <div class="group"><h2>Speak (real cached answers)</h2><div class="row samples"></div></div>
    <div class="group"><h2>Emotion</h2><div class="row emotions"></div></div>
    <div class="group"><h2>Reactions and gestures</h2><div class="row reactions"></div></div>
  </section>
</div>`;

const $ = (s) => document.querySelector(s);
const avatar = createAvatar2d($(".figure"), { character: q.get("c") || "lea" });
window.avatar = avatar;

function button(parent, label, onClick, attrs = {}) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = label;
  Object.entries(attrs).forEach(([k, v]) => b.setAttribute(k, v));
  b.addEventListener("click", onClick);
  parent.append(b);
  return b;
}
const setMode = (m) => { $(".mode").textContent = m; document.querySelectorAll(".modes button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.m === m))); };
function label() {
  const c = CHARACTERS2D[avatar.character];
  $(".label b").textContent = c.name;
  $(".label span").textContent = `${c.region} · ${c.gender === "male" ? "male" : "female"}`;
  document.querySelectorAll(".chars button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === c.id)));
}

for (const id of CHARACTER_IDS) {
  const c = CHARACTERS2D[id];
  const b = button($(".chars"), "", async () => { await avatar.show(id); label(); }, { "data-id": id });
  const thumb = document.createElement("span");
  thumb.className = "thumb";
  thumb.setAttribute("aria-hidden", "true");
  // the face: centred between the eyes, from the brows to the chin
  const a = ART[id], e = a.eyes, size = (a.mouth.cy - e[0].cy) * 3.2;
  const cx = (e[0].cx + e[1].cx) / 2, cy = (e[0].cy + a.mouth.cy) / 2;
  thumb.style.backgroundImage = `url(${c.art.base})`;
  thumb.style.backgroundSize = `${(a.w / size) * 34}px auto`;
  thumb.style.backgroundPosition = `${-((cx - size / 2) / size) * 34}px ${-((cy - size / 2) / size) * 34}px`;
  b.append(thumb, c.name);
}

// a simulated voice level for "listen": bursts of speech with pauses
let t0 = performance.now();
const fakeLevel = () => { const t = (performance.now() - t0) / 1000; return (t % 2.6) < 1.7 ? 0.3 + 0.3 * Math.abs(Math.sin(t * 9)) : 0.01; };
button($(".modes"), "Idle", () => { avatar.idle(); setMode("idle"); }, { "data-m": "idle" });
button($(".modes"), "Listen", () => { t0 = performance.now(); avatar.listen(fakeLevel); setMode("listen"); }, { "data-m": "listen" });
button($(".modes"), "Think", () => { avatar.think(); setMode("think"); }, { "data-m": "think" });
button($(".modes"), "Camera: full", () => avatar.frame("full"));
button($(".modes"), "Camera: close", () => avatar.frame("close"));

const cache = new Map();
let sampleRun = 0;
async function load(file) {
  if (!cache.has(file)) cache.set(file, fetch(new URL(`../cache/${file}.json`, import.meta.url)).then((r) => r.json()));
  return cache.get(file);
}
for (const s of SAMPLES) {
  button($(".samples"), s.label, async () => {
    const mine = ++sampleRun;                     // a newer click wins the mode badge
    const d = await load(s.file);
    avatar.think(); setMode("think");
    await new Promise((r) => setTimeout(r, 900));
    if (mine !== sampleRun) return;
    setMode("speak");
    await avatar.speak({
      audio: pcmToAudioBuffer(avatar.audioCtx, d.audio, d.sampleRate),
      words: d.words, wtimes: d.wtimes, wdurations: d.wdurations, wchars: d.wchars ?? null, text: d.words.join(" "),
      style: s.style,
    });
    if (mine === sampleRun) setMode("idle");
  });
}
for (const e of Object.keys(EMOTIONS)) button($(".emotions"), e, () => avatar.feel(e));
button($(".reactions"), "wave", () => avatar.wave());
for (const r of ["nod", "doubleNod", "smile", "surprised", "glance", "tilt"]) button($(".reactions"), r, () => avatar.react(r));
for (const g of ["index", "handup", "side", "shrug", "chin"]) button($(".reactions"), `gesture: ${g}`, () => avatar.gesture(g));

label();
setMode("idle");
setTimeout(() => avatar.wave(), 600);
