/** Feedback states: spinner, skeleton (loading), empty state, inline alert, and a live status line. */

import "./feedback.css";

import { h } from "../dom";
import { icon, type IconName } from "./icons";

type Child = Node | string | null | undefined | false;

export function spinner(label?: string): HTMLElement {
  const s = h("span", { class: "spinner" });
  if (label) {
    s.setAttribute("role", "img");
    s.setAttribute("aria-label", label);
  } else s.setAttribute("aria-hidden", "true");
  return s;
}

/** Grey placeholder lines that shimmer while content loads. */
export function skeleton(lines = 3, opts: { class?: string; label?: string } = {}): HTMLElement {
  const widths = ["92%", "78%", "64%", "85%", "55%"];
  return h(
    "div",
    { class: `skeleton-group ${opts.class ?? ""}`, role: "status", "aria-label": opts.label ?? "Lädt …" },
    ...Array.from({ length: lines }, (_, i) => h("span", { class: "skeleton", style: `width:${widths[i % widths.length]}` })),
  );
}

export interface EmptyStateProps {
  icon: IconName;
  title: string;
  text?: Child;
  action?: Child;
  compact?: boolean;
  class?: string;
}

export function emptyState(p: EmptyStateProps): HTMLElement {
  return h(
    "div",
    { class: `empty ${p.compact ? "empty--compact" : ""} ${p.class ?? ""}` },
    h("span", { class: "empty__icon" }, icon(p.icon)),
    h("div", { class: "empty__body" }, h("p", { class: "empty__title" }, p.title), p.text ? h("p", { class: "empty__text" }, p.text) : null),
    p.action ? h("div", { class: "empty__action" }, p.action) : null,
  );
}

export type AlertTone = "info" | "success" | "warning" | "error" | "ai";
const ALERT_ICONS: Record<AlertTone, IconName> = { info: "info", success: "check", warning: "alert", error: "alert", ai: "sparkles" };

export function alert(content: Child, tone: AlertTone = "info", opts: { title?: string; class?: string } = {}): HTMLElement {
  return h(
    "div",
    { class: `alert alert--${tone} ${opts.class ?? ""}` },
    icon(ALERT_ICONS[tone]),
    h("div", { class: "alert__body" }, opts.title ? h("b", { class: "alert__title" }, opts.title) : null, content),
  );
}

/** Set a status line's text; busy adds a spinner. (Plain `textContent = …` still works on the same element.) */
export function setStatus(el: HTMLElement, text: string, opts: { busy?: boolean } = {}) {
  el.replaceChildren(...(opts.busy && text ? [spinner(), text] : [text]));
}
