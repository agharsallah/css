/** A side drawer (Escape or the scrim closes it) and a collapsible JSON viewer that renders values as text. */

import { h, type Child } from "../lib/dom.ts";
import { icon } from "./icons.ts";

let openDrawer: { close: () => void } | null = null;

export function isDrawerOpen(): boolean {
  return openDrawer !== null;
}

export function drawer(title: Child, body: Child, opts: { actions?: Child; onClose?: () => void } = {}): { close: () => void; body: HTMLElement } {
  openDrawer?.close();
  const prev = document.activeElement as HTMLElement | null;
  const scrim = h("div", { class: "drawer-scrim" });
  const bodyEl = h("div", { class: "body" }, body);
  const closeBtn = h("button", { class: "btn ghost", type: "button", "aria-label": "Close" }, icon("close"));
  const panel = h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": typeof title === "string" ? title : "Details" },
    h("header", null, h("h2", { class: "ellipsis" }, title), opts.actions ?? null, closeBtn), bodyEl);
  const close = () => {
    scrim.remove();
    panel.remove();
    document.removeEventListener("keydown", onKey, true);
    openDrawer = null;
    opts.onClose?.();
    prev?.focus?.();
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.stopPropagation(); close(); }
  };
  scrim.addEventListener("click", close);
  closeBtn.addEventListener("click", close);
  document.addEventListener("keydown", onKey, true);
  document.body.append(scrim, panel);
  closeBtn.focus();
  openDrawer = { close };
  return { close, body: bodyEl };
}

export function json(value: unknown, opts: { open?: number } = {}): HTMLElement {
  return h("div", { class: "json" }, node(value, null, 0, opts.open ?? 2));
}

function node(value: unknown, key: string | null, depth: number, open: number): HTMLElement {
  const k = key !== null ? [h("span", { class: "k" }, JSON.stringify(key)), ": "] : [];
  if (value !== null && typeof value === "object") {
    const entries = Array.isArray(value) ? value.map((v, i) => [String(i), v] as const) : Object.entries(value as Record<string, unknown>);
    const brackets = Array.isArray(value) ? ["[", "]"] : ["{", "}"];
    if (!entries.length) return h("div", { class: "line" }, ...k, h("span", { class: "z" }, brackets.join("")));
    const d = h("details", depth < open ? { open: true } : null,
      h("summary", null, ...k, brackets[0], h("span", { class: "z" }, ` ${entries.length} ${Array.isArray(value) ? "items" : "keys"} `), depth < open ? "" : brackets[1]),
      ...entries.map(([ek, ev]) => node(ev, Array.isArray(value) ? null : ek, depth + 1, open)),
      h("div", null, brackets[1]));
    return d;
  }
  let cls = "z";
  let text = String(value);
  if (typeof value === "string") { cls = "s"; text = JSON.stringify(value); }
  else if (typeof value === "number") cls = "n";
  else if (typeof value === "boolean") cls = "b";
  else if (value === null) text = "null";
  return h("div", { class: "line" }, ...k, h("span", { class: cls }, text));
}
