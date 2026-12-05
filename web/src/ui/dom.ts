/** Tiny DOM helpers (no framework). Text always goes in as text nodes, never as HTML. */

type Child = Node | string | null | undefined | false;
type Props = Record<string, string | boolean | undefined>;

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Props = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === false) continue;
    if (k === "class") el.className = String(v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children) if (c) el.append(c);
  return el;
}

/** A word that is read out but not shown (an icon button's label below a breakpoint, "opens in a new tab"). */
export const hidden = (text: string): HTMLSpanElement => h("span", { class: "visually-hidden" }, text);

/** An inline SVG icon from the set below (decorative: the button carries the label). */
export function icon(name: keyof typeof ICONS): SVGSVGElement {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", FILLED.has(name) ? "icon icon--fill" : "icon");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

const ICONS = {
  mic: "M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 1 0-7 0v6A3.5 3.5 0 0 0 12 15Zm6-3.5a1 1 0 1 0-2 0 4 4 0 0 1-8 0 1 1 0 1 0-2 0 6 6 0 0 0 5 5.9V20H9a1 1 0 1 0 0 2h6a1 1 0 1 0 0-2h-2v-2.6a6 6 0 0 0 5-5.9Z",
  send: "M3.4 20.4 21 12 3.4 3.6a.6.6 0 0 0-.8.7L4.6 11 13 12l-8.4 1-2 6.7a.6.6 0 0 0 .8.7Z",
  sign: "M7 11V5.5a1.5 1.5 0 0 1 3 0V10m0-4.5v-1a1.5 1.5 0 0 1 3 0V10m0-4a1.5 1.5 0 0 1 3 0v5m0-3a1.5 1.5 0 0 1 3 0v5.5A7.5 7.5 0 0 1 11.5 22h-.3a7 7 0 0 1-5-2.1l-3.6-3.7a1.6 1.6 0 0 1 2.2-2.3L7 15.5V11",
  speaker: "M11 5 6 9H3v6h3l5 4V5Zm4.5 3.5a5 5 0 0 1 0 7m2.5-10a8.5 8.5 0 0 1 0 13",
  muted: "M11 5 6 9H3v6h3l5 4V5Zm5 4.5 5 5m0-5-5 5",
  phone: "M6.6 10.8a15 15 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.2 11.4 11.4 0 0 0 3.6.6 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.2.2 2.5.6 3.6a1 1 0 0 1-.3 1l-2.2 2.2Z",
  close: "M6 6l12 12M18 6 6 18",
  plus: "M12 5v14M5 12h14",
  stop: "M7 7h10v10H7z",
  play: "M8 5.5v13l10-6.5-10-6.5Z",
  external: "M14 4h6v6m0-6-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
  check: "M5 12.5 10 17.5 19 7",
  warning: "M12 3 2 21h20L12 3Zm0 7v5m0 3v.01",
  chevron: "M6 9l6 6 6-6",
  redo: "M4 12a8 8 0 1 0 2.4-5.7M4 4v5h5",
  trash: "M5 7h14M10 7V5h4v2m-7 0 1 13h8l1-13",
} as const;

export type IconName = keyof typeof ICONS;

const FILLED = new Set<IconName>(["mic", "send", "phone", "stop", "play"]);
