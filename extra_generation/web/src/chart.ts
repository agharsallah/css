// Draws a Chart (bar, line, donut) as SVG. No chart library: the shapes are few, and the colours come from the
// brand tokens through CSS classes (.s0 ... .s4), so the SVG holds no colour of its own.
//
// Motion (CSS, only under .vg[data-animate], none under reduced motion): bars grow from the baseline, the line
// draws itself, slices settle, once. Pointing at a category lights it and shows its values in a tooltip;
// on a donut the legend and the slices light together and the hole shows the amount.
// Screen readers get a data table; the SVG itself is aria-hidden.

import { formatTick, formatValue, niceScale } from "./format.ts";
import { LABELS } from "./labels.ts";
import type { BarChart, Chart, DonutChart, LineChart, Unit } from "./types.ts";

const NS = "http://www.w3.org/2000/svg";
const W = 640;
const H = 320;
const M = { top: 30, right: 16, bottom: 56, left: 60 };

type Attrs = Record<string, string | number>;

function svg<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Attrs, parent?: Element): SVGElementTagNameMap[K] {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  parent?.append(el);
  return el;
}

function text(parent: Element, x: number, y: number, s: string, cls: string, anchor = "middle"): SVGTextElement {
  const t = svg("text", { x, y, class: cls, "text-anchor": anchor }, parent);
  t.textContent = s;
  return t;
}

function html<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, s?: string): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (s !== undefined) el.textContent = s;
  return el;
}

/** The order a mark enters in (CSS staggers on it). */
function order(el: Element, i: number): void {
  (el as SVGElement).style.setProperty("--i", String(i));
}

function legend(names: string[]): HTMLElement {
  const ul = html("ul", "vg-legend");
  names.forEach((n, i) => {
    const li = html("li");
    li.append(html("span", `vg-swatch s${i}`), document.createTextNode(n));
    ul.append(li);
  });
  return ul;
}

function dataTable(head: string[], rows: string[][]): HTMLTableElement {
  const table = html("table", "vg-sr");
  const tr = html("tr");
  head.forEach((h) => tr.append(html("th", undefined, h)));
  table.append(html("thead"), html("tbody"));
  table.tHead?.append(tr);
  for (const r of rows) {
    const row = html("tr");
    r.forEach((c, i) => row.append(html(i === 0 ? "th" : "td", undefined, c)));
    table.tBodies[0]?.append(row);
  }
  return table;
}

/** A bar with rounded corners at the end away from the baseline only. */
function barPath(x: number, w: number, yFrom: number, yTo: number, round: boolean): string {
  const top = Math.min(yFrom, yTo);
  const bottom = Math.max(yFrom, yTo);
  const r = round ? Math.min(5, w / 2, bottom - top) : 0;
  if (yTo <= yFrom) {
    return `M${x},${bottom} V${top + r} Q${x},${top} ${x + r},${top} H${x + w - r} Q${x + w},${top} ${x + w},${top + r} V${bottom} Z`;
  }
  return `M${x},${top} V${bottom - r} Q${x},${bottom} ${x + r},${bottom} H${x + w - r} Q${x + w},${bottom} ${x + w},${bottom - r} V${top} Z`;
}

interface Frame {
  root: SVGSVGElement;
  marks: SVGGElement;
  y: (v: number) => number;
  x: (i: number) => number;
  band: number;
  baseline: number;
}

/** Bar and line: shared axes, grid and category labels. */
function axes(c: BarChart | LineChart, locale: string, totals: number[]): Frame {
  const all = [...totals, ...(c.references ?? []).map((r) => r.value), 0];
  let lo = Math.min(...all);
  const hi = Math.max(...all);
  const { step } = niceScale(hi - lo);
  lo = Math.floor(lo / step) * step;
  // 8 % headroom: a value or a reference on the top line still has room for its label
  const top = Math.max(Math.ceil((hi + (hi - lo) * 0.08) / step) * step, lo + step);
  const plotW = W - M.left - M.right;
  const plotH = H - M.top - M.bottom;
  const y = (v: number) => M.top + plotH - ((v - lo) / (top - lo)) * plotH;
  const band = plotW / c.categories.length;
  const x = (i: number) => M.left + band * i + band / 2;

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "vg-svg", "aria-hidden": "true", focusable: "false" });
  const grid = svg("g", { class: "vg-grid" }, root);
  for (let v = lo; v <= top + step / 2; v += step) {
    svg("line", { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), class: v === 0 ? "vg-zero" : "" }, grid);
    text(grid, M.left - 10, y(v) + 4, formatTick(v, locale), "vg-tick", "end");
  }
  if (c.highlight !== undefined) {
    const i = c.categories.indexOf(c.highlight);
    if (i >= 0) svg("rect", { x: M.left + band * i + 2, y: M.top - 8, width: band - 4, height: plotH + 8, rx: 8, class: "vg-band" }, root);
  }
  c.categories.forEach((cat, i) => {
    const t = text(root, x(i), H - M.bottom + 22, cat, cat === c.highlight ? "vg-cat vg-strong" : "vg-cat");
    t.dataset["cat"] = String(i);
  });
  const unit = c.unit === "none" ? "" : ` (${c.unit})`;
  if (c.y_label || unit) text(root, M.left - 10, M.top - 16, `${c.y_label ?? ""}${unit}`.trim(), "vg-axis vg-ylabel", "start");
  if (c.x_label) text(root, M.left + plotW / 2, H - 10, c.x_label, "vg-axis vg-xlabel");
  const marks = svg("g", { class: "vg-marks" }, root);
  return { root, marks, y, x, band, baseline: y(Math.max(lo, 0)) };
}

function references(c: BarChart | LineChart, f: Frame, locale: string): void {
  for (const r of c.references ?? []) {
    const g = svg("g", { class: "vg-ref" }, f.root);
    svg("line", { x1: M.left, x2: W - M.right, y1: f.y(r.value), y2: f.y(r.value) }, g);
    // left end: values (and the highlighted one) are more often on the right, as the year goes on
    text(g, M.left + 8, f.y(r.value) - 8, `${r.label} · ${formatValue(r.value, c.unit, locale)}`, "vg-ref-label", "start");
  }
}

/** Invisible columns over each category: pointing at one lights its marks and shows the tooltip. */
function hover(c: BarChart | LineChart, f: Frame, plot: HTMLElement, unit: Unit, locale: string): void {
  const tip = html("div", "vg-tip");
  tip.setAttribute("aria-hidden", "true");
  plot.append(tip);
  const hits = svg("g", { class: "vg-hits" }, f.root);
  const show = (i: number) => {
    f.root.classList.add("has-active");
    f.root.querySelectorAll("[data-cat]").forEach((m) => m.classList.toggle("is-on", m.getAttribute("data-cat") === String(i)));
    tip.replaceChildren(html("strong", "vg-tip-head", c.categories[i] ?? ""));
    c.series.forEach((s, k) => {
      const row = html("span", "vg-tip-row");
      row.append(html("span", `vg-swatch s${k}`), html("span", undefined, s.name), html("b", undefined, formatValue(s.values[i] ?? 0, unit, locale)));
      tip.append(row);
    });
    if (c.type === "bar" && c.stacked && c.series.length > 1) {
      const total = c.series.reduce((sum, s) => sum + (s.values[i] ?? 0), 0);
      const row = html("span", "vg-tip-row vg-tip-total");
      row.append(html("span"), html("span", undefined, LABELS.total), html("b", undefined, formatValue(total, unit, locale)));
      tip.append(row);
    }
    const peak = c.type === "bar" && c.stacked
      ? c.series.reduce((sum, s) => sum + Math.max(0, s.values[i] ?? 0), 0)
      : Math.max(...c.series.map((s) => s.values[i] ?? 0), 0);
    tip.style.setProperty("--tx", String((f.x(i) / W) * 100));
    tip.style.setProperty("--ty", String((f.y(peak) / H) * 100));
    // above the point; near an edge it opens away from that edge
    tip.classList.toggle("is-left", f.x(i) > W * 0.72);
    tip.classList.toggle("is-right", f.x(i) < W * 0.28);
    tip.classList.add("is-on");
  };
  const hide = () => {
    f.root.classList.remove("has-active");
    f.root.querySelectorAll(".is-on").forEach((m) => m.classList.remove("is-on"));
    tip.classList.remove("is-on");
  };
  c.categories.forEach((_, i) => {
    const r = svg("rect", { x: M.left + f.band * i, y: M.top - 8, width: f.band, height: H - M.top - M.bottom + 30, class: "vg-hit" }, hits);
    r.addEventListener("pointerenter", () => show(i));
  });
  f.root.addEventListener("pointerleave", hide);
}

function bar(c: BarChart, locale: string, plot: HTMLElement): SVGSVGElement {
  const n = c.categories.length;
  const totals = c.stacked
    ? c.categories.map((_, i) => c.series.reduce((s, ser) => s + Math.max(0, ser.values[i] ?? 0), 0))
    : c.series.flatMap((s) => s.values);
  const f = axes(c, locale, totals);
  const groupW = Math.min(f.band * 0.62, 88);
  const barW = c.stacked ? groupW : groupW / c.series.length;
  const gap = c.stacked || c.series.length === 1 ? 0 : 3;
  for (let i = 0; i < n; i += 1) {
    let base = 0;
    const dim = c.highlight !== undefined && c.categories[i] !== c.highlight;
    const g = svg("g", { class: `vg-col${dim ? " vg-dim" : ""}`, "data-cat": i }, f.marks);
    order(g, i);
    g.style.setProperty("--base", String((f.baseline / H) * 100)); // the bars grow from the baseline
    const lastNonZero = c.series.map((s) => s.values[i] ?? 0).findLastIndex((v) => v !== 0);
    c.series.forEach((s, k) => {
      const v = s.values[i] ?? 0;
      if (v === 0) return;
      const from = c.stacked ? base : 0;
      const to = from + v;
      if (c.stacked) base = to;
      const left = f.x(i) - groupW / 2 + (c.stacked ? 0 : k * barW) + gap / 2;
      const round = !c.stacked || k === lastNonZero;
      svg("path", { d: barPath(left, barW - gap, f.y(from), f.y(to), round), class: `vg-bar s${k}${v < 0 ? " vg-neg" : ""}` }, g);
    });
  }
  const label = (i: number, v: number, at: number) => {
    const t = text(f.marks, f.x(i), f.y(at) - 8, formatTick(v, locale), c.categories[i] === c.highlight ? "vg-value vg-strong" : "vg-value");
    t.dataset["cat"] = String(i);
    order(t, i);
  };
  if (c.stacked) totals.forEach((t, i) => label(i, t, t));
  else if (c.series.length === 1) c.series[0]?.values.forEach((v, i) => label(i, v, Math.max(v, 0)));
  references(c, f, locale);
  hover(c, f, plot, c.unit, locale);
  return f.root;
}

let gradientId = 0;

function line(c: LineChart, locale: string, plot: HTMLElement): SVGSVGElement {
  const f = axes(c, locale, c.series.flatMap((s) => s.values));
  references(c, f, locale);
  const defs = svg("defs", {}, f.root);
  c.series.forEach((s, k) => {
    const pts = s.values.map((v, i) => [f.x(i), f.y(v)] as const);
    const first = pts[0];
    const last = pts[pts.length - 1];
    if (c.series.length === 1 && first && last) {
      // one series: a soft area under the line, fading to the baseline
      gradientId += 1;
      const id = `vg-fade-${gradientId}`;
      const grad = svg("linearGradient", { id, x1: 0, x2: 0, y1: 0, y2: 1 }, defs);
      svg("stop", { offset: "0", class: `vg-stop-top s${k}` }, grad);
      svg("stop", { offset: "1", class: `vg-stop-bottom s${k}` }, grad);
      const d = `M${first[0]},${f.baseline} ${pts.map((p) => `L${p[0]},${p[1]}`).join(" ")} L${last[0]},${f.baseline} Z`;
      svg("path", { d, class: "vg-area", fill: `url(#${id})` }, f.marks);
    }
    svg("polyline", { points: pts.map((p) => p.join(",")).join(" "), class: `vg-line s${k}`, pathLength: 1 }, f.marks);
    s.values.forEach((v, i) => {
      const strong = c.categories[i] === c.highlight;
      const dot = svg("circle", { cx: f.x(i), cy: f.y(v), r: strong ? 6.5 : 4.5, class: `vg-dot s${k}${strong ? " vg-dot-strong" : ""}`, "data-cat": i }, f.marks);
      order(dot, i);
      if (strong && c.series.length === 1) {
        const t = text(f.marks, f.x(i), f.y(v) - 16, formatValue(v, c.unit, locale), "vg-value vg-strong vg-callout");
        order(t, i);
      }
    });
  });
  hover(c, f, plot, c.unit, locale);
  return f.root;
}

function donut(c: DonutChart, locale: string, wrap: HTMLElement, list: HTMLElement): SVGSVGElement {
  const size = 240;
  const r = 108;
  const inner = 74;
  const cx = size / 2;
  const root = svg("svg", { viewBox: `0 0 ${size} ${size}`, class: "vg-svg vg-donut", "aria-hidden": "true", focusable: "false" });
  const total = c.segments.reduce((s, x) => s + x.value, 0) || 1;
  const gap = 0.014;
  let a = -Math.PI / 2;
  const at = (angle: number, rad: number) => `${cx + rad * Math.cos(angle)} ${cx + rad * Math.sin(angle)}`;
  const slices: SVGPathElement[] = [];
  c.segments.forEach((seg, k) => {
    const sweep = Math.min((seg.value / total) * Math.PI * 2, Math.PI * 2 - 1e-4);
    const s0 = a + gap;
    const s1 = Math.max(a + sweep - gap, s0 + 1e-3);
    const large = s1 - s0 > Math.PI ? 1 : 0;
    const d = `M ${at(s0, r)} A ${r} ${r} 0 ${large} 1 ${at(s1, r)} L ${at(s1, inner)} A ${inner} ${inner} 0 ${large} 0 ${at(s0, inner)} Z`;
    const p = svg("path", { d, class: `vg-slice s${k}` }, root);
    order(p, k);
    slices.push(p);
    a += sweep;
  });
  const rest = c.center_label ?? formatValue(total, c.unit, locale);
  const centerValue = text(root, cx, cx + 4, rest, "vg-center");
  const centerLabel = text(root, cx, cx + 26, LABELS.total, "vg-center-sub");

  const items = [...list.querySelectorAll("li")];
  const set = (k: number | null) => {
    wrap.classList.toggle("has-active", k !== null);
    slices.forEach((s, j) => s.classList.toggle("is-on", j === k));
    items.forEach((li, j) => li.classList.toggle("is-on", j === k));
    const seg = k === null ? undefined : c.segments[k];
    centerValue.textContent = seg ? formatValue(seg.value, c.unit, locale) : rest;
    centerLabel.textContent = seg ? `${Math.round((seg.value / total) * 100)} %` : LABELS.total;
  };
  slices.forEach((s, k) => {
    s.addEventListener("pointerenter", () => set(k));
    s.addEventListener("pointerleave", () => set(null));
  });
  items.forEach((li, k) => {
    li.addEventListener("pointerenter", () => set(k));
    li.addEventListener("pointerleave", () => set(null));
    li.addEventListener("focus", () => set(k));
    li.addEventListener("blur", () => set(null));
  });
  return root;
}

/** The chart body: SVG, legend, and a data table for screen readers. */
export function renderChart(c: Chart, locale: string): HTMLElement {
  const wrap = html("div", `vg-chart vg-${c.type}`);
  if (c.type === "donut") {
    const total = c.segments.reduce((s, x) => s + x.value, 0) || 1;
    const row = html("div", "vg-donut-row");
    const list = html("ul", "vg-legend vg-legend-values");
    c.segments.forEach((seg, k) => {
      const li = html("li");
      li.tabIndex = 0;
      const pct = Math.round((seg.value / total) * 100);
      li.append(
        html("span", `vg-swatch s${k}`),
        html("span", "vg-seg-label", seg.label),
        html("span", "vg-seg-value", formatValue(seg.value, c.unit, locale)),
        html("span", "vg-seg-pct", `${pct} %`),
      );
      list.append(li);
    });
    const ring = html("div", "vg-ring");
    ring.append(donut(c, locale, wrap, list));
    row.append(ring, list);
    wrap.append(row, dataTable(["", LABELS.value], c.segments.map((s) => [s.label, formatValue(s.value, c.unit, locale)])));
    return wrap;
  }
  const plot = html("div", "vg-plot");
  wrap.append(plot);
  plot.append(c.type === "bar" ? bar(c, locale, plot) : line(c, locale, plot));
  if (c.series.length > 1) wrap.append(legend(c.series.map((s) => s.name)));
  wrap.append(dataTable(
    [c.x_label ?? "", ...c.series.map((s) => s.name)],
    c.categories.map((cat, i) => [cat, ...c.series.map((s) => formatValue(s.values[i] ?? 0, c.unit, locale))]),
  ));
  return wrap;
}
