/** /hidden: the fun page. The 3D avatar dances, full figure, to a groove made in the browser (music.ts). Nothing
 * here calls the orchestrator: no model, no voice, no credit. Not linked from the app; served at /hidden by
 * plugins/hidden-route.ts (and at /hidden.html). Space toggles the music. */

import "@css-voicebot/ui-design-token/css";
import "@css-voicebot/ui-design-token/css/base";
import "@css-voicebot/ui-design-token/css/components";
import "./hidden.css";

import { animations, characters, findAnimations, findCharacters, webglAvailable } from "css-avatar/web/characters.js";

import { h } from "../ui/dom";
import { Groove } from "./music";

type View = "full" | "mid" | "upper";
const VIEWS: View[] = ["full", "mid", "upper"];
const VIEW_LABEL: Record<View, string> = { full: "Ganz", mid: "Halb", upper: "Nah" };

const stage = h("div", { class: "party__stage" });
const status = h("p", { class: "party__status", role: "status" }, "Avatar wird geladen …");
const musicBtn = h("button", { type: "button", class: "css-btn css-btn--invert", disabled: true }, "Musik an");
const figureBtn = h("button", { type: "button", class: "css-btn css-btn--invert", disabled: true }, "Figur");
const viewBtn = h("button", { type: "button", class: "css-btn css-btn--invert", disabled: true }, "Ansicht");
const back = h("a", { class: "party__back", href: "/" }, "Zurück zum Assistenten");

document.querySelector("#app")!.append(
  h("main", { class: "party" },
    stage,
    h("div", { class: "party__bar" }, musicBtn, figureBtn, viewBtn, status, back)));

async function start(): Promise<void> {
  if (!webglAvailable()) {
    status.textContent = "Ohne WebGL tanzt hier niemand.";
    return;
  }
  const chars = characters("/avatars/");
  const [found, anims] = await Promise.all([findCharacters(chars), findAnimations(animations("/animations/"))]);
  const ids = Object.keys(chars).filter((id) => id in found);
  if (!ids.length) {
    status.textContent = "Keine Avatar-Datei gefunden (avatar/web/avatars/*.glb).";
    return;
  }
  const ctx = new AudioContext();
  const groove = new Groove(ctx);
  const mod = await import("css-avatar/web/avatar.js");
  const avatar = await mod.createAvatar(stage, {
    audioCtx: ctx,
    characters: found,
    bodies: Object.fromEntries(Object.entries(chars).map(([id, c]) => [id, c.body])),
    character: ids[0],
    animations: anims,
    fx: true,
    lipsync: "letters",
    onProgress: (p) => { status.textContent = `Avatar wird geladen … ${p} %`; },
  });
  (window as unknown as { avatar: unknown }).avatar = avatar;  // for tuning in the console: avatar.motion.dancePose
  const head = avatar.head as { setView(view: View): void };
  let view: View = "full";
  head.setView(view);

  const dance = () => avatar.dance(groove.playing ? { bpm: groove.bpm, clock: groove.clock } : { bpm: groove.bpm });
  dance();
  status.textContent = "";

  const toggleMusic = async () => {
    if (groove.playing) groove.stop();
    else await groove.start();
    musicBtn.textContent = groove.playing ? "Musik aus" : "Musik an";
    musicBtn.setAttribute("aria-pressed", String(groove.playing));
    dance();  // back on the beat of the music (or on its own)
  };
  musicBtn.addEventListener("click", () => void toggleMusic());
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || (e.target as HTMLElement).closest("button, a")) return;
    e.preventDefault();
    void toggleMusic();
  });

  figureBtn.hidden = ids.length < 2;
  const label = () => { figureBtn.textContent = `Figur: ${chars[avatar.character === "m" ? "f" : "m"]?.label}`; };
  label();
  figureBtn.addEventListener("click", async () => {
    figureBtn.disabled = true;
    await avatar.show(avatar.character === "m" ? "f" : "m");
    status.textContent = "";  // onProgress wrote the loading line
    head.setView(view);
    dance();
    label();
    figureBtn.disabled = false;
  });

  const viewLabel = () => { viewBtn.textContent = `Ansicht: ${VIEW_LABEL[VIEWS[(VIEWS.indexOf(view) + 1) % VIEWS.length]!]}`; };
  viewLabel();
  viewBtn.addEventListener("click", () => {
    view = VIEWS[(VIEWS.indexOf(view) + 1) % VIEWS.length]!;
    head.setView(view);
    viewLabel();
  });

  for (const b of [musicBtn, figureBtn, viewBtn]) b.disabled = false;
}

start().catch((e) => {
  console.warn("hidden: no dance", e);
  status.textContent = "Der Avatar konnte nicht geladen werden.";
});
