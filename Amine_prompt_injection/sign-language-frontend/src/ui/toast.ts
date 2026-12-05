/** Toasts: short, self-dismissing notices in a live region (errors are announced assertively). */

import "./toast.css";

import { h } from "../dom";
import { icon, type IconName } from "./icons";

export type ToastTone = "info" | "success" | "warning" | "error" | "ai";

const ICONS: Record<ToastTone, IconName> = { info: "info", success: "check", warning: "alert", error: "alert", ai: "sparkles" };
const MAX = 3;

let region: HTMLElement | null = null;

/** The live region all toasts go into (created once; errors carry role="alert" to be announced at once). */
function toastRegion(): HTMLElement {
  if (!region) {
    region = h("div", { class: "toast-region", role: "status", "aria-live": "polite" });
    document.body.append(region);
  }
  return region;
}
if (document.body) toastRegion(); // exist before the first message, so screen readers pick it up

function dismiss(el: HTMLElement) {
  if (el.classList.contains("is-leaving")) return;
  el.classList.add("is-leaving");
  setTimeout(() => el.remove(), 260); // longer than the exit animation (0 ms with reduced motion)
}

export function toast(message: string, opts: { tone?: ToastTone; title?: string; duration?: number } = {}): HTMLElement {
  const tone = opts.tone ?? "info";
  const close = h("button", { type: "button", class: "toast__close", "aria-label": "Schliessen" }, icon("x"));
  const el = h(
    "div",
    { class: `toast toast--${tone}`, role: tone === "error" ? "alert" : undefined },
    h("span", { class: "toast__icon" }, icon(ICONS[tone])),
    h("div", { class: "toast__body" }, opts.title ? h("b", { class: "toast__title" }, opts.title) : null, h("span", {}, message)),
    close,
  );
  close.addEventListener("click", () => dismiss(el));
  toastRegion().append(el);
  const all = [...document.querySelectorAll<HTMLElement>(".toast:not(.is-leaving)")];
  all.slice(0, Math.max(0, all.length - MAX)).forEach(dismiss);
  let timer = setTimeout(() => dismiss(el), opts.duration ?? (tone === "error" ? 7000 : 4000));
  // keep it while the pointer or focus is on it
  el.addEventListener("mouseenter", () => clearTimeout(timer));
  el.addEventListener("focusin", () => clearTimeout(timer));
  el.addEventListener("mouseleave", () => (timer = setTimeout(() => dismiss(el), 2500)));
  return el;
}
