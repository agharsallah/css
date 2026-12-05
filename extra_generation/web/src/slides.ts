// Draws a slide deck: one slide at a time (16:9 on wide screens), a segmented progress bar you can click,
// back / next, arrow keys and swipe. A slide enters from the side you move towards.
// onSlide(i, say) fires on every change, so a host (the avatar) can speak the slide's "say" text.

import { renderChart } from "./chart.ts";
import { LABELS } from "./labels.ts";
import type { Slide, SlidesVisual } from "./types.ts";

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, s?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (s !== undefined) e.textContent = s;
  return e;
}

/** A small chevron, drawn by CSS borders: no icon font, no colour of its own. */
function chevron(dir: "back" | "next"): HTMLSpanElement {
  const s = el("span", `vg-chev vg-chev-${dir}`);
  s.setAttribute("aria-hidden", "true");
  return s;
}

function slideBody(s: Slide, locale: string): HTMLElement {
  const sec = el("section", `vg-slide vg-layout-${s.layout}`);
  const inner = el("div", "vg-slide-inner");
  sec.append(inner);
  inner.append(el(s.layout === "title" ? "h4" : "h4", "vg-slide-heading", s.heading));
  switch (s.layout) {
    case "title":
      if (s.subheading) inner.append(el("p", "vg-slide-sub", s.subheading));
      break;
    case "bullets": {
      const ul = el("ul", "vg-bullets");
      s.bullets.forEach((b) => ul.append(el("li", undefined, b)));
      inner.append(ul);
      break;
    }
    case "steps": {
      const ol = el("ol", "vg-steps");
      s.steps.forEach((st, i) => {
        const li = el("li");
        const num = el("span", "vg-step-num", String(i + 1));
        num.setAttribute("aria-hidden", "true");
        li.append(num, el("strong", undefined, st.title), el("p", undefined, st.text));
        ol.append(li);
      });
      inner.append(ol);
      break;
    }
    case "stat":
      inner.append(el("p", "vg-stat-value", s.value), el("p", "vg-stat-caption", s.caption));
      break;
    case "compare": {
      const grid = el("div", "vg-compare");
      [s.left, s.right].forEach((col, i) => {
        const box = el("div", `vg-compare-col vg-compare-${i ? "right" : "left"}`);
        const ul = el("ul");
        col.points.forEach((p) => ul.append(el("li", undefined, p)));
        box.append(el("h5", undefined, col.title), ul);
        grid.append(box);
        if (i === 0) {
          const vs = el("span", "vg-vs", "vs");
          vs.setAttribute("aria-hidden", "true");
          grid.append(vs);
        }
      });
      inner.append(grid);
      break;
    }
    case "chart":
      inner.append(renderChart(s.chart, locale));
      if (s.caption) inner.append(el("p", "vg-slide-caption", s.caption));
      break;
  }
  return sec;
}

export interface Deck {
  element: HTMLElement;
  go(index: number): void;
}

export function renderSlides(v: SlidesVisual, onSlide?: (index: number, say: string | undefined) => void): Deck {
  const root = el("div", "vg-deck");
  root.tabIndex = 0;
  root.setAttribute("role", "region");
  root.setAttribute("aria-roledescription", LABELS.deck);
  root.setAttribute("aria-label", v.title);

  const n = v.slides.length;
  const progress = el("div", "vg-progress");
  const segs = v.slides.map((s, i) => {
    const b = el("button", "vg-seg");
    b.type = "button";
    b.setAttribute("aria-label", `${LABELS.slideOf(i + 1, n)}: ${s.heading}`);
    b.append(el("span", "vg-seg-bar"));
    b.addEventListener("click", () => go(i));
    progress.append(b);
    return b;
  });

  const stage = el("div", "vg-stage");
  const slides = v.slides.map((s) => slideBody(s, v.locale));
  slides.forEach((s, i) => {
    s.setAttribute("aria-roledescription", LABELS.slide);
    s.setAttribute("aria-label", LABELS.slideOf(i + 1, n));
    stage.append(s);
  });

  const nav = el("div", "vg-nav");
  const back = el("button", "vg-round");
  const next = el("button", "vg-round vg-round-primary");
  back.type = next.type = "button";
  back.setAttribute("aria-label", LABELS.back);
  next.setAttribute("aria-label", LABELS.next);
  back.append(chevron("back"));
  next.append(chevron("next"));
  const counter = el("p", "vg-counter");
  counter.setAttribute("aria-live", "polite");
  const count = el("span", "vg-count-now");
  counter.append(count, el("span", "vg-count-of", ` / ${n}`));
  nav.append(counter, el("span", "vg-nav-space"), back, next);
  root.append(progress, stage, nav);

  let current = -1;
  function go(i: number): void {
    const k = Math.max(0, Math.min(n - 1, i));
    if (k === current) return;
    stage.dataset["dir"] = k < current ? "back" : "next";
    current = k;
    slides.forEach((s, j) => { s.hidden = j !== k; });
    segs.forEach((d, j) => {
      d.setAttribute("aria-current", j === k ? "step" : "false");
      d.classList.toggle("is-done", j < k);
    });
    back.disabled = k === 0;
    next.disabled = k === n - 1;
    count.textContent = String(k + 1);
    counter.setAttribute("aria-label", LABELS.slideOf(k + 1, n));
    onSlide?.(k, v.slides[k]?.say);
  }
  back.addEventListener("click", () => go(current - 1));
  next.addEventListener("click", () => go(current + 1));
  root.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") go(current + 1);
    else if (e.key === "ArrowLeft") go(current - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(n - 1);
    else return;
    e.preventDefault();
  });
  // swipe on touch: a clear horizontal move of 40px or more turns the slide
  let startX: number | null = null;
  let startY = 0;
  stage.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse") return;
    startX = e.clientX;
    startY = e.clientY;
  });
  stage.addEventListener("pointerup", (e) => {
    if (startX === null) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    startX = null;
    if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5) go(current + (dx < 0 ? 1 : -1));
  });
  go(0);
  delete stage.dataset["dir"]; // the first slide arrives with the figure, not from a side
  return { element: root, go };
}
