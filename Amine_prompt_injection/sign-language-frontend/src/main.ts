import "./style.css";

import faviconUrl from "@css-voicebot/ui-design-token/assets/brand/css-favicon.svg";
import logoUrl from "@css-voicebot/ui-design-token/assets/brand/css-logo-blue.svg";

import { AnswerPanel } from "./answer";
import { SignApi } from "./api";
import { errorText, h } from "./dom";
import { Stage } from "./stage";
import { button, card, chip, icon, setButton, setChip, tabs, toast } from "./ui";
import { DemoView } from "./views/demo";
import { TrainView } from "./views/train";
import { TranslateView, type SignConfirmedDetail } from "./views/translate";
import { WordByWordView } from "./views/wordbyword";

document.head.append(h("link", { rel: "icon", type: "image/svg+xml", href: faviconUrl }));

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

const nav = tabs<ViewName>({
  label: "Ansicht",
  items: [
    { value: "words", label: "Wort für Wort", icon: "words" },
    { value: "translate", label: "Übersetzen", icon: "message" },
    { value: "demo", label: "Demo", icon: "presentation" },
    { value: "train", label: "Trainieren", icon: "target" },
  ],
  onSelect: (name) => show(name),
});
const side = h("div", { class: "side", id: "view" });
const health = chip({ label: "API …", tone: "neutral", dot: true, class: "health" });
let current: ViewName | null = null;

function show(name: ViewName) {
  if (current === name) return;
  if (current) views[current].deactivate();
  current = name;
  nav.select(name);
  side.replaceChildren(views[name].root);
  void views[name].activate();
}

const camToggle = button({ label: "Kamera an", icon: "camera", variant: "secondary", size: "sm" });
camToggle.addEventListener("click", async () => {
  if (stage.isRunning) {
    stage.stop();
    setButton(camToggle, { label: "Kamera an", icon: "camera" });
  } else {
    await stage.start().catch((e) => {
      stage.setBadge(String(e?.message ?? e), "error");
      toast(errorText(e), { tone: "error", title: "Kamera" });
    });
    setButton(camToggle, stage.isRunning ? { label: "Kamera aus", icon: "camera-off" } : { label: "Kamera an", icon: "camera" });
  }
});

document.querySelector("#app")!.append(
  h(
    "header",
    { class: "app-bar" },
    h(
      "div",
      { class: "app-bar__inner" },
      h(
        "div",
        { class: "brand" },
        h("img", { class: "brand__logo", src: logoUrl, alt: "CSS", width: "64", height: "27" }),
        h("span", { class: "brand__divider", "aria-hidden": "true" }),
        h("div", { class: "brand__text" }, h("h1", { class: "brand__title" }, "Gebärden-Eingabe"), h("span", { class: "brand__sub" }, "Gebärdensprache · DSGS")),
      ),
      nav.root,
      health,
    ),
  ),
  h(
    "main",
    { class: "app-main" },
    h(
      "div",
      { class: "stage-col" },
      card(
        { flush: true, class: "stage-card", tag: "div" },
        stage.root,
        h("div", { class: "stage-toolbar" }, camToggle, h("span", { class: "stage-toolbar__hint" }, icon("eye"), "Spiegelbild · nur Körper- und Handpunkte werden gesendet")),
        stage.slot,
      ),
      answer.root,
    ),
    side,
  ),
  h("footer", { class: "app-footer" }, icon("shield"), "Bild bleibt im Browser · nur Körper- und Handpunkte werden gesendet · Ergebnis immer bestätigen"),
);
show("words");

api
  .health()
  .then((r) => setChip(health, { label: `API ok · ${r.locale}`, tone: "success" }))
  .catch(() => {
    setChip(health, { label: "API nicht erreichbar", tone: "warning" });
    health.title = "sign-api starten: cd sign-language/backend && uv run sign-api serve";
    toast("sign-api starten: cd sign-language/backend && uv run sign-api serve", { tone: "warning", title: "API nicht erreichbar", duration: 8000 });
  });

// Integration hook: other apps (the voicebot UI) listen to this event and send the text to answer-engine.
window.addEventListener("sign-confirmed", (e) => {
  const detail = (e as CustomEvent<SignConfirmedDetail>).detail;
  console.info("sign-confirmed", detail);
  toast(`„${detail.text}“`, { tone: "ai", title: "Bestätigt · an answer-engine gesendet" });
});
