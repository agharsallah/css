/** Meter: a confidence or progress bar. tone "auto" colours by confidence (green ≥ 60 %, amber ≥ 30 %, red below),
 * matching the "unsure" threshold the views use. The fill animates in from zero. */

import "./meter.css";

import { h } from "../dom";

export type MeterTone = "auto" | "brand" | "ai" | "success" | "warning" | "error";

export interface MeterProps {
  value: number; // 0..1
  label: string; // accessible name
  size?: "xs" | "sm" | "md" | "lg";
  tone?: MeterTone;
  /** show the percentage next to the bar (default: true) */
  showValue?: boolean;
  /** visible caption above the bar */
  caption?: string;
}

export function confidenceTone(v: number): "success" | "warning" | "error" {
  return v >= 0.6 ? "success" : v >= 0.3 ? "warning" : "error";
}

export function meter(p: MeterProps): HTMLElement {
  const fill = h("span", { class: "meter__fill" });
  const value = h("span", { class: "meter__value" });
  const el = h(
    "span",
    { class: `meter meter--${p.size ?? "sm"}`, role: "meter", "aria-valuemin": "0", "aria-valuemax": "100", "aria-label": p.label, "data-tone-mode": p.tone ?? "auto" },
    p.caption ? h("span", { class: "meter__caption" }, p.caption) : null,
    h("span", { class: "meter__track" }, fill),
    p.showValue === false ? null : value,
  );
  el.style.setProperty("--value", "0");
  setMeter(el, p.value);
  return el;
}

export function setMeter(el: HTMLElement, v: number) {
  const clamped = Math.max(0, Math.min(1, v || 0));
  const pct = Math.round(clamped * 100);
  const mode = el.dataset.toneMode as MeterTone;
  el.dataset.tone = mode === "auto" ? confidenceTone(clamped) : mode;
  el.setAttribute("aria-valuenow", String(pct));
  el.setAttribute("aria-valuetext", `${pct} %`);
  const value = el.querySelector(".meter__value");
  if (value) value.textContent = `${pct} %`;
  // next frame, so a freshly inserted meter grows from 0 (the transition is 0 ms with reduced motion)
  requestAnimationFrame(() => requestAnimationFrame(() => el.style.setProperty("--value", String(clamped))));
}
