/** Hand-written SVG charts: sparkline, mini bars, time series (lines or stacked columns) with a hover readout, and
 * horizontal bar lists. No dependency; every label is a text node. */

import { h, s, type Child } from "../lib/dom.ts";
import { time as fmtTime } from "../lib/format.ts";

export function sparkline(values: (number | null)[], opts: { width?: number; height?: number; color?: string; fill?: boolean; label?: string } = {}): SVGSVGElement {
  const w = opts.width ?? 120;
  const ht = opts.height ?? 28;
  const vals = values.map((v) => v ?? 0);
  const max = Math.max(1, ...vals);
  const step = vals.length > 1 ? w / (vals.length - 1) : w;
  const pts = vals.map((v, i) => `${(i * step).toFixed(1)},${(ht - 2 - (v / max) * (ht - 4)).toFixed(1)}`);
  const svg = s("svg", { viewBox: `0 0 ${w} ${ht}`, width: w, height: ht, role: "img", "aria-label": opts.label ?? "trend", preserveAspectRatio: "none" });
  const color = opts.color ?? "var(--c2)";
  if (opts.fill !== false && pts.length > 1) svg.appendChild(s("polygon", { points: `0,${ht} ${pts.join(" ")} ${w},${ht}`, fill: color, opacity: 0.12 }));
  svg.appendChild(s("polyline", { points: pts.join(" "), fill: "none", stroke: color, "stroke-width": 1.5, "stroke-linejoin": "round" }));
  return svg;
}

export function miniBars(values: number[], opts: { width?: number; height?: number; color?: string; label?: string } = {}): SVGSVGElement {
  const w = opts.width ?? 120;
  const ht = opts.height ?? 24;
  const max = Math.max(1, ...values);
  const bw = w / Math.max(1, values.length);
  const svg = s("svg", { viewBox: `0 0 ${w} ${ht}`, width: w, height: ht, role: "img", "aria-label": opts.label ?? "counts over time", preserveAspectRatio: "none" });
  values.forEach((v, i) => {
    const bh = v ? Math.max(2, (v / max) * (ht - 2)) : 1;
    svg.appendChild(s("rect", { x: (i * bw + 0.5).toFixed(1), y: (ht - bh).toFixed(1), width: Math.max(1, bw - 1).toFixed(1), height: bh.toFixed(1), fill: v ? (opts.color ?? "var(--err)") : "var(--line)", rx: 1 }));
  });
  return svg;
}

export interface Series { name: string; color: string; values: (number | null)[]; dashed?: boolean }

export interface TimeChartOptions {
  times: number[];
  series: Series[];
  height?: number;
  kind?: "line" | "stack";
  format?: (v: number) => string;
  label: string;
  onPick?: (index: number) => void;
  /** Lines: join points across missing values and mark each point (sparse series, such as one point per run). */
  sparse?: boolean;
}

/** A time series chart that fills its container's width (redrawn on resize). */
export function timeChart(o: TimeChartOptions): HTMLElement {
  const wrap = h("div", { class: "chart" });
  const tip = h("div", { class: "tip", role: "status" });
  const height = o.height ?? 160;
  const fmt = o.format ?? ((v: number) => String(Math.round(v)));
  const pad = { l: 44, r: 8, t: 8, b: 20 };
  let width = 600;

  const draw = () => {
    width = Math.max(240, wrap.clientWidth || 600);
    const n = o.times.length;
    const iw = width - pad.l - pad.r;
    const ih = height - pad.t - pad.b;
    let max = 0;
    if (o.kind === "stack") for (let i = 0; i < n; i++) max = Math.max(max, o.series.reduce((a, se) => a + (se.values[i] ?? 0), 0));
    else for (const se of o.series) for (const v of se.values) if (v !== null && v > max) max = v;
    max = niceMax(max);
    const x = (i: number) => pad.l + (n <= 1 ? iw / 2 : (i / (n - 1)) * iw);
    const y = (v: number) => pad.t + ih - (v / max) * ih;
    const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, height, role: "img", "aria-label": o.label });
    for (let k = 0; k <= 3; k++) {
      const v = (max / 3) * k;
      svg.appendChild(s("line", { x1: pad.l, x2: width - pad.r, y1: y(v), y2: y(v), class: k ? "grid-line" : "axis" }));
      svg.appendChild(s("text", { x: pad.l - 6, y: y(v) + 3, "text-anchor": "end" }, fmt(v)));
    }
    const ticks = Math.min(6, n);
    for (let k = 0; k < ticks; k++) {
      const i = Math.round((k / Math.max(1, ticks - 1)) * (n - 1));
      const t = o.times[i];
      if (t !== undefined) svg.appendChild(s("text", { x: x(i), y: height - 4, "text-anchor": k === 0 ? "start" : k === ticks - 1 ? "end" : "middle" }, fmtTime(t).slice(0, -3)));
    }
    if (o.kind === "stack") {
      const bw = Math.max(1, iw / Math.max(1, n) - 1);
      for (let i = 0; i < n; i++) {
        let acc = 0;
        for (const se of o.series) {
          const v = se.values[i] ?? 0;
          if (!v) continue;
          svg.appendChild(s("rect", { x: (pad.l + (i / n) * iw).toFixed(1), y: y(acc + v).toFixed(1), width: bw.toFixed(1), height: Math.max(1, y(acc) - y(acc + v)).toFixed(1), fill: se.color, rx: 1 }));
          acc += v;
        }
      }
    } else {
      for (const se of o.series) {
        let d = "";
        let pen = false;
        se.values.forEach((v, i) => {
          if (v === null) { if (!o.sparse) pen = false; return; }
          d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
          pen = true;
          if (o.sparse) svg.appendChild(s("circle", { cx: x(i).toFixed(1), cy: y(v).toFixed(1), r: 2.5, fill: se.color }));
        });
        if (d) svg.appendChild(s("path", { d, fill: "none", stroke: se.color, "stroke-width": 1.75, "stroke-dasharray": se.dashed ? "4 3" : null, "stroke-linejoin": "round" }));
      }
    }
    const cross = s("line", { y1: pad.t, y2: pad.t + ih, stroke: "var(--ink-3)", "stroke-dasharray": "2 2", opacity: 0 });
    svg.appendChild(cross);
    const hit = s("rect", { x: pad.l, y: pad.t, width: iw, height: ih, fill: "transparent" });
    svg.appendChild(hit);
    const indexAt = (ev: MouseEvent) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.clientX - r.left) / r.width) * width;
      if (o.kind === "stack") return Math.max(0, Math.min(n - 1, Math.floor(((px - pad.l) / iw) * n)));
      return Math.max(0, Math.min(n - 1, Math.round(((px - pad.l) / iw) * (n - 1))));
    };
    hit.addEventListener("mousemove", (ev) => {
      const i = indexAt(ev as MouseEvent);
      const cx = o.kind === "stack" ? pad.l + ((i + 0.5) / n) * iw : x(i);
      cross.setAttribute("x1", String(cx));
      cross.setAttribute("x2", String(cx));
      cross.setAttribute("opacity", "1");
      tip.replaceChildren(h("div", { class: "muted" }, fmtTime(o.times[i] ?? 0)),
        ...o.series.map((se) => h("div", null, h("span", { style: { color: se.color } }, "■ "), `${se.name} `, h("b", null, se.values[i] === null || se.values[i] === undefined ? "–" : fmt(se.values[i] as number)))));
      tip.style.display = "block";
      const left = (cx / width) * wrap.clientWidth;
      tip.style.left = `${Math.min(left + 12, wrap.clientWidth - 180)}px`;
      tip.style.top = "4px";
    });
    hit.addEventListener("mouseleave", () => { tip.style.display = "none"; cross.setAttribute("opacity", "0"); });
    if (o.onPick) {
      hit.style.cursor = "pointer";
      hit.addEventListener("click", (ev) => o.onPick?.(indexAt(ev as MouseEvent)));
    }
    wrap.replaceChildren(svg, tip);
  };
  const ro = new ResizeObserver(() => {
    if (Math.abs((wrap.clientWidth || 0) - width) > 4) draw();
  });
  ro.observe(wrap);
  requestAnimationFrame(draw);
  return wrap;
}

function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const m = v / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
}

export function legend(series: { name: string; color: string }[]): HTMLElement {
  return h("div", { class: "legend" }, series.map((se) => h("span", null, h("i", { style: { background: se.color } }), se.name)));
}

/** Horizontal bars: label, bar, count. */
export function barList(items: [string, number][], opts: { total?: number; tone?: (label: string) => string | null; onPick?: (label: string) => void; format?: (n: number, total: number) => Child; limit?: number } = {}): HTMLElement {
  const total = opts.total ?? items.reduce((a, [, n]) => a + n, 0);
  const max = Math.max(1, ...items.map(([, n]) => n));
  const shown = items.slice(0, opts.limit ?? 12);
  if (!shown.length) return h("div", { class: "muted" }, "No data in this range.");
  return h("div", { class: "bars" }, shown.map(([label, n]) =>
    h("div", { class: `bar${opts.onPick ? " link" : ""}`, onclick: opts.onPick ? () => opts.onPick?.(label) : null, title: label },
      h("span", { class: "ellipsis" }, label),
      h("span", { class: "track" }, h("span", { class: "fill", "data-tone": opts.tone?.(label) ?? null, style: { width: `${(n / max) * 100}%`, display: "block" } })),
      h("span", { class: "num muted" }, opts.format ? opts.format(n, total) : `${n}${total ? ` (${Math.round((n / total) * 100)}%)` : ""}`))));
}
