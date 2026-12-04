import "./style.css";

import { AnswerPanel } from "./answer";
import { SignApi } from "./api";
import { h } from "./dom";
import { Stage } from "./stage";
import { DemoView } from "./views/demo";
import { TrainView } from "./views/train";
import { TranslateView, type SignConfirmedDetail } from "./views/translate";
import { WordByWordView } from "./views/wordbyword";

const api = new SignApi();
const stage = new Stage();
const views = {
  words: new WordByWordView(stage, api),
  translate: new TranslateView(stage, api),
  demo: new DemoView(stage, api),
  train: new TrainView(stage, api),
};
const answer = new AnswerPanel();
type ViewName = keyof typeof views;

const tabs = h("nav", { class: "tabs", role: "tablist" });
const side = h("div", { class: "side" });
const health = h("span", { class: "health" }, "API …");
let current: ViewName | null = null;

function show(name: ViewName) {
  if (current === name) return;
  if (current) views[current].deactivate();
  current = name;
  tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.view === name)));
  side.replaceChildren(views[name].root);
  void views[name].activate();
}

for (const [name, label] of [["words", "Wort für Wort"], ["translate", "Übersetzen"], ["demo", "Demo"], ["train", "Trainieren"]] as [ViewName, string][]) {
  const b = h("button", { type: "button", role: "tab", "data-view": name }, label);
  b.addEventListener("click", () => show(name));
  tabs.append(b);
}

const camToggle = h("button", { type: "button" }, "Kamera an");
camToggle.addEventListener("click", async () => {
  if (stage.isRunning) {
    stage.stop();
    camToggle.textContent = "Kamera an";
  } else {
    await stage.start().catch((e) => stage.setBadge(String(e?.message ?? e), "error"));
    camToggle.textContent = stage.isRunning ? "Kamera aus" : "Kamera an";
  }
});

document.querySelector("#app")!.append(
  h("header", {}, h("h1", {}, "Gebärden-Eingabe"), tabs, health),
  h("main", {}, h("div", { class: "stage-wrap" }, stage.root, stage.slot, camToggle, answer.root), side),
  h("footer", {}, "Bild bleibt im Browser · nur Körper- und Handpunkte werden gesendet · Ergebnis immer bestätigen"),
);
show("words");

api
  .health()
  .then((r) => {
    health.textContent = `API ok · ${r.locale}`;
    health.dataset.ok = "1";
  })
  .catch(() => (health.textContent = "API nicht erreichbar (sign-api serve)"));

// Integration hook: other apps (the voicebot UI) listen to this event and send the text to answer-engine.
window.addEventListener("sign-confirmed", (e) => console.info("sign-confirmed", (e as CustomEvent<SignConfirmedDetail>).detail));
