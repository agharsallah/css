/** Span tree + waterfall of one trace. Children sit under their parent (answer-engine steps under `answer`, tool
 * calls under `answer.compose`); child offsets are relative to the parent's start, as the orchestrator writes them. */

import type { Span } from "../lib/api.ts";
import { h } from "../lib/dom.ts";
import { compact, ms } from "../lib/format.ts";

export interface PlacedSpan { span: Span; abs: number; depth: number; children: PlacedSpan[]; id: number }

export function place(spans: Span[]): { roots: PlacedSpan[]; total: number; flat: PlacedSpan[] } {
  const byName = new Map<string, PlacedSpan>();
  const placed = spans.map((span, id) => ({ span, abs: 0, depth: 0, children: [] as PlacedSpan[], id }));
  for (const p of placed) if (!byName.has(p.span.name)) byName.set(p.span.name, p);
  const resolve = (p: PlacedSpan, seen = new Set<number>()): number => {
    if (seen.has(p.id)) return p.span.start_ms ?? 0;
    seen.add(p.id);
    const parent = p.span.parent ? byName.get(p.span.parent) : undefined;
    return (parent && parent !== p ? resolve(parent, seen) : 0) + (p.span.start_ms ?? 0);
  };
  const roots: PlacedSpan[] = [];
  for (const p of placed) {
    p.abs = resolve(p);
    const parent = p.span.parent ? byName.get(p.span.parent) : undefined;
    if (parent && parent !== p) parent.children.push(p);
    else roots.push(p);
  }
  const flat: PlacedSpan[] = [];
  const walk = (list: PlacedSpan[], depth: number) => {
    list.sort((a, b) => a.abs - b.abs);
    for (const p of list) {
      p.depth = depth;
      flat.push(p);
      walk(p.children, depth + 1);
    }
  };
  walk(roots, 0);
  const total = Math.max(1, ...placed.map((p) => p.abs + (p.span.ms ?? 0)));
  return { roots, total, flat };
}

export function kindOf(span: Span): string {
  if (span.name.includes(".tool.")) return "tool";
  if (span.model) return "model";
  if (span.name === "speech_in" || span.name === "tts") return "voice";
  if (span.name === "privacy" || span.name === "guardrails") return "safety";
  return "step";
}

function tokens(span: Span): number | null {
  const u = (span.detail?.usage ?? null) as { total_tokens?: number } | null;
  return u && typeof u.total_tokens === "number" ? u.total_tokens : null;
}

export function waterfall(spans: Span[], totalMs: number, onSelect: (span: Span) => void): { el: HTMLElement; select: (name: string) => void } {
  const { flat, total: spanTotal } = place(spans);
  const total = Math.max(totalMs, spanTotal);
  const collapsed = new Set<number>();
  const el = h("div", { class: "wf", role: "tree", "aria-label": "Span waterfall" });
  let selected: number | null = flat[0]?.id ?? null;

  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const render = () => {
    const head = [h("div", null, "Span"), h("div", null, ticks.map((t) => h("span", { class: "wf-tick", style: { left: `calc(${t * 100}% * 0.86 + var(--css-space-3))` } }, h("span", null, ms(total * t)))))];
    const hiddenUnder = (p: PlacedSpan): boolean => {
      let parentName = p.span.parent;
      while (parentName) {
        const par = flat.find((f) => f.span.name === parentName);
        if (!par) return false;
        if (collapsed.has(par.id)) return true;
        parentName = par.span.parent;
      }
      return false;
    };
    const rows = flat.filter((p) => !hiddenUnder(p)).map((p) => {
      const sp = p.span;
      const left = (p.abs / total) * 86;
      const width = Math.max(0.15, ((sp.ms ?? 0) / total) * 86);
      const tok = tokens(sp);
      const err = sp.ok === false || Boolean(sp.error);
      const hasKids = p.children.length > 0;
      const twisty = h("span", { class: "tw", "aria-hidden": "true" }, hasKids ? (collapsed.has(p.id) ? "▸" : "▾") : "");
      const row = h("div", { class: "wf-row", role: "treeitem", "aria-selected": selected === p.id ? "true" : "false", "aria-expanded": hasKids ? String(!collapsed.has(p.id)) : null, tabindex: "-1", "data-span": sp.name },
        h("div", { class: "wf-name", style: { paddingLeft: `calc(var(--css-space-3) + ${p.depth * 14}px)` } },
          twisty, h("span", { class: "nm" }, sp.name.replace(/^answer\./, p.depth ? "" : "answer.")),
          h("span", { class: "meta" }, [sp.model ? sp.model.replace("apertus-v1-5-", "") : null, tok !== null ? `${compact(tok)} tok` : null, err ? sp.error ?? "error" : null].filter(Boolean).join("  "))),
        h("div", { class: "wf-track" },
          h("div", { class: "wf-bar", "data-kind": kindOf(sp), "data-err": err ? "true" : "false", style: { left: `calc(${left}% + var(--css-space-3))`, width: `${width}%` } }, h("span", null, ms(sp.ms ?? 0)))));
      twisty.addEventListener("click", (e) => {
        e.stopPropagation();
        if (collapsed.has(p.id)) collapsed.delete(p.id); else collapsed.add(p.id);
        render();
      });
      row.addEventListener("click", () => { selected = p.id; onSelect(sp); render(); });
      return row;
    });
    el.replaceChildren(h("div", { class: "wf-head" }, ...head), ...rows);
  };
  render();
  if (flat[0]) onSelect(flat[0].span);
  return {
    el,
    select(name: string) {
      const p = flat.find((f) => f.span.name === name);
      if (p) { selected = p.id; onSelect(p.span); render(); }
    },
  };
}
