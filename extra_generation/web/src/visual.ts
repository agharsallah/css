// The one entry point: untrusted JSON in, a drawn chart or deck out (or the list of what is wrong with it).
//
//   const r = renderVisual(container, json, { onSlide: (i, say) => avatar.speak(say) });
//   if (!r.ok) console.warn(r.errors);   // nothing was drawn: the answer stands on its own

import "./visual.css";

import { renderChart } from "./chart.ts";
import { LABELS } from "./labels.ts";
import { renderSlides } from "./slides.ts";
import type { Visual } from "./types.ts";
import { validateVisual } from "./validate.ts";

export type { Visual } from "./types.ts";
export { validateVisual } from "./validate.ts";

export interface RenderOptions {
  onSlide?: (index: number, say: string | undefined) => void;
  /** Slides only: open at this slide (0-based), e.g. to resume a deck. */
  startSlide?: number;
  /** The entrance (bars grow, the line draws, a slide arrives). Default true; off under reduced motion anyway. */
  animate?: boolean;
}

export type RenderResult = { ok: true; visual: Visual } | { ok: false; errors: string[] };

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, s?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (s !== undefined) e.textContent = s;
  return e;
}

export function renderVisual(container: HTMLElement, input: unknown, opts: RenderOptions = {}): RenderResult {
  const checked = validateVisual(input);
  container.replaceChildren();
  if (!checked.ok) return checked;
  const v = checked.visual;

  const fig = el("figure", `vg vg-kind-${v.kind}`);
  fig.lang = v.locale;
  if (opts.animate !== false) fig.dataset["animate"] = "";
  const head = el("header", "vg-head");
  head.append(el("h3", "vg-title", v.title));
  if (v.kind === "chart" && v.subtitle) head.append(el("p", "vg-subtitle", v.subtitle));
  // the one thing to remember is read first, above the chart: nothing explains a picture from under it
  if (v.kind === "chart" && v.takeaway) head.append(el("p", "vg-takeaway", v.takeaway));
  fig.append(head);

  if (v.kind === "chart") {
    fig.append(renderChart(v.chart, v.locale));
  } else {
    const deck = renderSlides(v, opts.onSlide);
    if (opts.startSlide) deck.go(opts.startSlide);
    fig.append(deck.element);
  }

  const cap = el("figcaption", "vg-caption");
  cap.append(el("span", "vg-sr", v.alt));
  if (v.sources?.length) {
    cap.append(el("span", "vg-sources-label", `${LABELS.sources}: `));
    v.sources.forEach((s, i) => {
      const a = el("a", "vg-source", s.title);
      a.href = s.url; // validated: https:// only
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      cap.append(...(i ? [document.createTextNode(" · "), a] : [a]));
    });
  }
  fig.append(cap);
  container.append(fig);
  return checked;
}
