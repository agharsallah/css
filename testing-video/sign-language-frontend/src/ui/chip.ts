/** Chip (a recognised sign, a picked word, a status) and Badge (a small label). */

import "./chip.css";

import { h } from "../dom";
import { icon, type IconName } from "./icons";
import { meter } from "./meter";

export type Tone = "neutral" | "brand" | "info" | "success" | "warning" | "error" | "ai";

export interface ChipProps {
  label: string;
  /** secondary text after the label (e.g. the German word for a gloss) */
  meta?: string;
  tone?: Tone;
  icon?: IconName;
  /** a status dot before the label */
  dot?: boolean;
  /** 0..1: shows a small confidence meter */
  confidence?: number;
  title?: string;
  onRemove?: () => void;
  removeLabel?: string;
  class?: string;
}

export function chip(p: ChipProps): HTMLElement {
  const el = h("span", { class: `chip ${p.class ?? ""}`, title: p.title });
  setChip(el, { tone: p.tone ?? "neutral" });
  el.append(
    ...[
      p.dot ? h("span", { class: "chip__dot", "aria-hidden": "true" }) : null,
      p.icon ? icon(p.icon) : null,
      h("b", { class: "chip__label" }, p.label),
      p.meta ? h("small", { class: "chip__meta" }, p.meta) : null,
      p.confidence !== undefined ? meter({ value: p.confidence, size: "xs", label: `Sicherheit ${p.label}` }) : null,
    ].filter((x): x is HTMLElement | SVGSVGElement => Boolean(x)),
  );
  if (p.onRemove) {
    const x = h("button", { type: "button", class: "chip__remove", "aria-label": p.removeLabel ?? `${p.label} entfernen` }, icon("x"));
    x.addEventListener("click", p.onRemove);
    el.append(x);
  }
  return el;
}

/** Update tone / label of a chip in place. */
export function setChip(el: HTMLElement, p: { tone?: Tone; label?: string }) {
  if (p.tone) {
    if (el.dataset.tone) el.classList.remove(`chip--${el.dataset.tone}`);
    el.classList.add(`chip--${p.tone}`);
    el.dataset.tone = p.tone;
  }
  if (p.label !== undefined) {
    const l = el.querySelector(".chip__label");
    if (l) l.textContent = p.label;
  }
}

export function badge(text: string, tone: Tone = "brand", ico?: IconName): HTMLElement {
  return h("span", { class: `badge badge--${tone}` }, ico ? icon(ico) : null, text);
}
