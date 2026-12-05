// Playground: pick an example or edit the JSON, see the chart or deck it makes, or the errors that stop it.
// ?example=cost-sharing.slides&slide=3&width=390 opens that example, at that slide, in that preview width;
// &hover=2 points at category 2 (screenshots of the tooltip).
import "@css-voicebot/ui-design-token/css";
import "@css-voicebot/ui-design-token/css/base";
import "./playground.css";

import logoUrl from "@css-voicebot/ui-design-token/assets/brand/css-logo-blue.svg?url";
import faviconUrl from "@css-voicebot/ui-design-token/assets/brand/css-favicon.svg?url";

import { renderVisual } from "./visual.ts";

// every examples/*.json, as written (raw text, so the editor shows the file itself)
const files = import.meta.glob<string>("../../examples/*.json", { eager: true, query: "?raw", import: "default" });

type Kind = "bar" | "line" | "donut" | "slides" | "json";

interface Example {
  name: string;
  raw: string;
  title: string;
  kind: Kind;
  detail: string;
}

function describe(raw: string): Pick<Example, "title" | "kind" | "detail"> {
  try {
    const v = JSON.parse(raw) as { title?: string; kind?: string; chart?: { type?: Kind }; slides?: unknown[] };
    if (v.kind === "slides") return { title: v.title ?? "", kind: "slides", detail: `${v.slides?.length ?? 0} Folien` };
    const type = v.chart?.type ?? "json";
    const names: Record<string, string> = { bar: "Balken", line: "Linie", donut: "Ring" };
    return { title: v.title ?? "", kind: type, detail: names[type] ?? "Diagramm" };
  } catch {
    return { title: "", kind: "json", detail: "JSON" };
  }
}

const examples: Example[] = Object.entries(files)
  .map(([path, raw]) => ({ name: path.split("/").pop()?.replace(/\.json$/, "") ?? path, raw, ...describe(raw) }))
  .sort((a, b) => a.name.localeCompare(b.name));

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, s?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (s !== undefined) e.textContent = s;
  return e;
}

function button(cls: string, label: string): HTMLButtonElement {
  const b = el("button", cls, label);
  b.type = "button";
  return b;
}

/** A small drawing of each kind, for the example list (CSS draws it; no icon files). */
function glyph(kind: Kind): HTMLSpanElement {
  const g = el("span", `pg-glyph pg-glyph-${kind}`);
  g.setAttribute("aria-hidden", "true");
  const parts = { bar: 3, line: 1, donut: 1, slides: 2, json: 0 }[kind];
  for (let i = 0; i < parts; i += 1) g.append(el("i"));
  return g;
}

const params = new URLSearchParams(location.search);
const icon = document.createElement("link");
icon.rel = "icon";
icon.href = faviconUrl;
document.head.append(icon);

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) throw new Error("#app missing");

// ---- app bar ----
const bar = el("header", "pg-bar");
const brand = el("div", "pg-brand");
const logo = el("img", "pg-logo");
logo.src = logoUrl;
logo.alt = "CSS";
const name = el("div", "pg-name");
name.append(el("strong", undefined, "extra_generation"), el("span", undefined, "Diagramme und Folien aus JSON"));
brand.append(logo, name);
const flow = el("ol", "pg-flow");
flow.setAttribute("aria-label", "Ablauf");
["Brain: Text", "LLM: JSON", "Prüfung", "Anzeige"].forEach((s, i) => {
  const li = el("li", i === 3 ? "is-here" : undefined, s);
  flow.append(li);
});
bar.append(brand, flow);

// ---- left: examples and the editor ----
const side = el("aside", "pg-side");
const exHead = el("h2", "pg-label", "Beispiele");
const list = el("div", "pg-examples");
list.setAttribute("role", "listbox");
list.setAttribute("aria-label", "Beispiele");
const cards = examples.map((ex, i) => {
  const b = el("button", "pg-example");
  b.type = "button";
  b.setAttribute("role", "option");
  const words = el("span", "pg-example-text");
  words.append(el("span", "pg-example-title", ex.title || ex.name), el("span", "pg-example-meta", `${ex.detail} · ${ex.name}.json`));
  b.append(glyph(ex.kind), words);
  b.addEventListener("click", () => load(i));
  list.append(b);
  return b;
});

const editor = el("section", "pg-editor");
const edBar = el("div", "pg-editor-bar");
const edTitle = el("span", "pg-editor-title", "visual.json");
const fmt = button("pg-tool", "Formatieren");
const reset = button("pg-tool", "Zurücksetzen");
edBar.append(edTitle, fmt, reset);
const area = el("textarea", "pg-json");
area.spellcheck = false;
area.setAttribute("aria-label", "Visual JSON");
area.setAttribute("autocomplete", "off");
const status = el("div", "pg-status");
status.setAttribute("role", "status");
editor.append(edBar, area, status);
// ---- left: generate with Apertus (POST /api/v1/visual -> extra-generation serve on :8045) ----
const gen = el("form", "pg-gen");
gen.setAttribute("aria-label", "Mit Apertus erzeugen");
function field(label: string, control: HTMLElement, hint?: string): HTMLLabelElement {
  const l = el("label", "pg-field");
  l.append(el("span", "pg-field-label", label), control);
  if (hint) l.append(el("span", "pg-field-hint", hint));
  return l;
}
const genText = el("textarea", "pg-input pg-input-text");
genText.rows = 4;
genText.required = true;
genText.value =
  "Bei einer Rechnung von CHF 1'000 und Franchise CHF 300 zahlen Sie CHF 370: CHF 300 Franchise und CHF 70 " +
  "Selbstbehalt. Die CSS übernimmt CHF 630.";
const genForm = el("select", "pg-input");
for (const [value, label] of [
  ["auto", "Automatisch"],
  ["bar", "Balken"],
  ["line", "Linie"],
  ["donut", "Ring"],
  ["chart", "Diagramm (beliebig)"],
  ["slides", "Folien"],
]) {
  const o = el("option", undefined, label);
  o.value = value ?? "";
  genForm.append(o);
}
const genLocale = el("input", "pg-input");
genLocale.value = "de-CH";
genLocale.setAttribute("autocomplete", "off");
const genData = el("textarea", "pg-input pg-input-code");
genData.rows = 3;
genData.placeholder = '{"customer": 370, "insurer": 630}';
genData.spellcheck = false;
const genRow = el("div", "pg-gen-row");
genRow.append(field("Form", genForm), field("Sprache", genLocale));
const genGo = el("button", "pg-tool pg-tool-strong", "Mit Apertus erzeugen");
genGo.type = "submit";
const genStatus = el("p", "pg-gen-status");
genStatus.setAttribute("role", "status");
gen.append(
  field("Antwort (Text der Antwort)", genText),
  genRow,
  field("Zahlen (JSON, optional)", genData, "Nur diese Zahlen und die im Text darf Apertus zeichnen."),
  genGo,
  genStatus,
);
side.append(exHead, list, el("h2", "pg-label", "Mit Apertus erzeugen"), gen, el("h2", "pg-label", "JSON"), editor);

// ---- right: the preview ----
const main = el("main", "pg-main");
const tools = el("div", "pg-preview-bar");
const widths = el("div", "pg-segmented");
widths.setAttribute("role", "radiogroup");
widths.setAttribute("aria-label", "Vorschaubreite");
const sizes = [
  { id: "wide", label: "Breit" },
  { id: "768", label: "768" },
  { id: "390", label: "390" },
];
const sizeBtns = sizes.map((s) => {
  const b = button("pg-seg-btn", s.label);
  b.setAttribute("role", "radio");
  b.addEventListener("click", () => setWidth(s.id));
  widths.append(b);
  return b;
});
const replay = button("pg-tool pg-tool-strong", "Neu abspielen");
tools.append(el("h2", "pg-label pg-label-inline", "Vorschau"), el("span", "pg-grow"), widths, replay);

const voice = el("div", "pg-voice");
voice.setAttribute("aria-live", "polite");
const voiceIcon = el("span", "pg-voice-icon");
voiceIcon.setAttribute("aria-hidden", "true");
voiceIcon.append(el("i"), el("i"), el("i"));
const voiceText = el("p", "pg-voice-text");
voice.append(voiceIcon, el("span", "pg-voice-label", "Stimme"), voiceText);

const canvas = el("div", "pg-canvas");
const stage = el("div", "pg-stage");
canvas.append(stage);
main.append(tools, voice, canvas);

const layout = el("div", "pg-layout");
layout.append(side, main);
app.append(bar, layout);

// ---- behaviour ----
let current = 0;
let slide = Math.max(0, Number(params.get("slide") ?? 1) - 1);

function render(animate: boolean): void {
  let parsed: unknown;
  try {
    parsed = JSON.parse(area.value);
  } catch (e) {
    stage.replaceChildren();
    voice.hidden = true;
    showErrors([`JSON: ${(e as Error).message}`]);
    return;
  }
  voice.hidden = true;
  const r = renderVisual(stage, parsed, {
    animate,
    startSlide: slide,
    onSlide: (i, text) => {
      slide = i;
      voice.hidden = !text;
      voiceText.textContent = text ?? "";
    },
  });
  if (r.ok) {
    pointAt(params.get("hover"));
    status.className = "pg-status pg-ok";
    const what = r.visual.kind === "chart" ? `Diagramm · ${describe(area.value).detail}` : `${r.visual.slides.length} Folien`;
    status.replaceChildren(el("span", "pg-dot"), el("span", undefined, `Gültig · ${what} · ${r.visual.locale}`));
  } else {
    showErrors(r.errors);
  }
}

/** ?hover=2 points at category (or slice) 2 after drawing: for screenshots of the hover state. */
function pointAt(n: string | null): void {
  if (n === null) return;
  const targets = stage.querySelectorAll(".vg-hit, .vg-legend-values li");
  targets[Number(n)]?.dispatchEvent(new PointerEvent("pointerenter"));
}

function showErrors(errors: string[]): void {
  status.className = "pg-status pg-bad";
  const ul = el("ul");
  errors.slice(0, 12).forEach((e) => {
    const [path, ...msg] = e.split(": ");
    const li = el("li");
    li.append(el("code", undefined, path ?? ""), document.createTextNode(` ${msg.join(": ")}`));
    ul.append(li);
  });
  const head = el("p", "pg-status-head");
  head.append(el("span", "pg-dot"), el("span", undefined, `Wird nicht angezeigt · ${errors.length} ${errors.length === 1 ? "Fehler" : "Fehler"}`));
  status.replaceChildren(head, ul);
}

/** Opens example i; a new example starts at its first slide, the first one at the URL's ?slide=. */
function load(i: number, keepSlide = false): void {
  current = i;
  if (!keepSlide) slide = 0;
  cards.forEach((c, j) => c.setAttribute("aria-selected", String(j === i)));
  edTitle.textContent = `${examples[i]?.name ?? "visual"}.json`;
  area.value = examples[i]?.raw ?? "{}";
  render(true);
}

function setWidth(id: string): void {
  canvas.dataset["width"] = id;
  sizeBtns.forEach((b, j) => b.setAttribute("aria-checked", String(sizes[j]?.id === id)));
}

let timer = 0;
area.addEventListener("input", () => {
  window.clearTimeout(timer);
  timer = window.setTimeout(() => render(false), 250);
});
area.addEventListener("keydown", (e) => {
  if (e.key !== "Tab" || e.shiftKey) return; // Tab indents; Shift+Tab still leaves the field
  e.preventDefault();
  area.setRangeText("  ", area.selectionStart, area.selectionEnd, "end");
});
fmt.addEventListener("click", () => {
  try {
    area.value = `${JSON.stringify(JSON.parse(area.value), null, 2)}\n`;
    render(false);
  } catch {
    render(false);
  }
});
reset.addEventListener("click", () => load(current));

interface GenResult {
  ok: boolean;
  visual: unknown;
  form: string | null;
  reason: string | null;
  errors: string[];
  trace: { model: string | null; attempts: unknown[]; ms: number };
}

gen.addEventListener("submit", (e) => {
  e.preventDefault();
  void generate();
});

async function generate(): Promise<void> {
  let data: unknown;
  if (genData.value.trim()) {
    try {
      data = JSON.parse(genData.value);
    } catch (err) {
      genStatus.className = "pg-gen-status pg-gen-bad";
      genStatus.textContent = `Zahlen: kein gültiges JSON (${(err as Error).message})`;
      return;
    }
  }
  genGo.disabled = true;
  gen.setAttribute("aria-busy", "true");
  genStatus.className = "pg-gen-status";
  genStatus.textContent = "Apertus schreibt das JSON …";
  try {
    const res = await fetch("/api/v1/visual", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: genText.value, form: genForm.value, locale: genLocale.value, data }),
    });
    if (!res.ok) throw new Error(`${res.status} ${(await res.text()).slice(0, 200)}`);
    const r = (await res.json()) as GenResult;
    const how = `${r.trace.model ?? "?"} · ${r.trace.attempts.length} Versuch(e) · ${(r.trace.ms / 1000).toFixed(1)} s`;
    if (!r.ok) {
      genStatus.className = "pg-gen-status pg-gen-bad";
      genStatus.textContent = `Kein Bild (${r.reason ?? "?"}) · ${how}: ${r.errors.slice(0, 3).join(" · ")}`;
      return;
    }
    cards.forEach((c) => c.setAttribute("aria-selected", "false"));
    edTitle.textContent = `apertus-${r.form ?? "visual"}.json`;
    area.value = `${JSON.stringify(r.visual, null, 2)}\n`;
    slide = 0;
    render(true);
    genStatus.className = "pg-gen-status pg-gen-ok";
    genStatus.textContent = `${r.form ?? ""} · ${how}`;
  } catch (err) {
    genStatus.className = "pg-gen-status pg-gen-bad";
    genStatus.textContent = `Dienst nicht erreichbar: ${(err as Error).message}. Läuft "extra-generation serve" (:8045)?`;
  } finally {
    genGo.disabled = false;
    gen.removeAttribute("aria-busy");
  }
}
replay.addEventListener("click", () => render(true));

setWidth(sizes.some((s) => s.id === params.get("width")) ? (params.get("width") ?? "wide") : "wide");
const wanted = params.get("example");
const first = Math.max(0, examples.findIndex((ex) => ex.name === wanted));
load(first, true);
