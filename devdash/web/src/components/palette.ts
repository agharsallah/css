/** Command palette (⌘K / Ctrl+K): jump to any view, run an action, open a trace or session by id, search traces,
 * open a recent eval run. */

import { get, type RunSummary } from "../lib/api.ts";
import { h } from "../lib/dom.ts";
import { navigate } from "../lib/router.ts";
import { icon } from "./icons.ts";

export interface Command { id: string; label: string; hint?: string; icon?: string; run: () => void; keywords?: string }

let el: HTMLElement | null = null;

export function openPalette(base: Command[]): void {
  if (el) return;
  const prev = document.activeElement as HTMLElement | null;
  const input = h("input", { type: "text", placeholder: "Jump to a view, a trace id, a session, or search traces", "aria-label": "Command", role: "combobox", "aria-expanded": "true", "aria-controls": "palette-list", autocomplete: "off" });
  const list = h("ul", { id: "palette-list", role: "listbox" });
  const scrim = h("div", { class: "drawer-scrim" });
  el = h("div", { class: "palette", role: "dialog", "aria-modal": "true", "aria-label": "Command palette" }, input, list,
    h("div", { class: "foot" }, h("span", null, h("kbd", null, "↑"), " ", h("kbd", null, "↓"), " move"), h("span", null, h("kbd", null, "Enter"), " open"), h("span", null, h("kbd", null, "Esc"), " close")));
  let runs: Command[] = [];
  let items: Command[] = [];
  let sel = 0;
  const close = () => {
    el?.remove();
    scrim.remove();
    el = null;
    prev?.focus?.();
  };
  const render = () => {
    const q = input.value.trim();
    const lq = q.toLowerCase();
    const dynamic: Command[] = [];
    if (q) {
      dynamic.push({ id: "search", label: `Search traces for "${q}"`, icon: "search", run: () => navigate("/traces", { q }) });
      if (/^[\w.:-]{6,}$/.test(q)) {
        dynamic.push({ id: "trace", label: `Open trace ${q}`, icon: "traces", run: () => navigate(`/traces/${encodeURIComponent(q)}`) });
        dynamic.push({ id: "session", label: `Open session ${q}`, icon: "sessions", run: () => navigate(`/sessions/${encodeURIComponent(q)}`) });
      }
    }
    const pool = [...base, ...runs];
    const matched = !lq ? pool : pool.filter((c) => fuzzy(lq, `${c.label} ${c.keywords ?? ""} ${c.hint ?? ""}`.toLowerCase()));
    items = [...matched.slice(0, 12), ...dynamic];
    sel = Math.min(sel, Math.max(0, items.length - 1));
    list.replaceChildren(...items.map((c, i) => {
      const li = h("li", { role: "option", "aria-selected": i === sel ? "true" : "false", id: `pal-${i}` }, icon(c.icon ?? "chevronRight"), h("span", null, c.label), c.hint ? h("span", { class: "hint" }, c.hint) : null);
      li.addEventListener("click", () => { close(); c.run(); });
      li.addEventListener("mousemove", () => { if (sel !== i) { sel = i; render(); } });
      return li;
    }));
    input.setAttribute("aria-activedescendant", `pal-${sel}`);
  };
  input.addEventListener("input", () => { sel = 0; render(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { sel = Math.min(items.length - 1, sel + 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); render(); e.preventDefault(); }
    else if (e.key === "Enter") { const c = items[sel]; if (c) { close(); c.run(); } e.preventDefault(); }
    else if (e.key === "Escape") { close(); e.preventDefault(); e.stopPropagation(); }
  });
  scrim.addEventListener("click", close);
  document.body.append(scrim, el);
  input.focus();
  render();
  void get<{ runs: RunSummary[] }>("/evals/runs").then((r) => {
    runs = r.runs.slice(0, 30).map((run) => ({ id: run.id, label: `Eval run ${run.name}`, hint: run.kind, icon: "evals", keywords: run.id, run: () => navigate(`/evals/run/${encodeURIComponent(run.id)}`) }));
    if (el) render();
  }).catch(() => undefined);
}

export function isPaletteOpen(): boolean {
  return el !== null;
}

function fuzzy(q: string, text: string): boolean {
  let i = 0;
  for (const ch of text) if (ch === q[i]) i++;
  return i === q.length || text.includes(q);
}
