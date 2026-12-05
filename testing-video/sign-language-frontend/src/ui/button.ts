/** Button: pill-shaped like css.ch CTAs. Variants: primary (brand blue), secondary (outline), ghost, ai (SIA
 * gradient: actions that ask Apertus / answer-engine), danger, link. */

import "./button.css";

import { icon, type IconName } from "./icons";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "ai" | "danger" | "link";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps {
  label?: string;
  icon?: IconName;
  variant?: ButtonVariant;
  size?: ButtonSize;
  /** keyboard shortcut shown inside the button, e.g. "⏎" or "R" */
  kbd?: string;
  title?: string;
  ariaLabel?: string;
  class?: string;
  block?: boolean;
  disabled?: boolean;
  onClick?: (e: MouseEvent) => void;
}

export function button(p: ButtonProps): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = ["btn", `btn--${p.size ?? "md"}`, p.block ? "btn--block" : "", p.class ?? ""].filter(Boolean).join(" ");
  if (p.title) b.title = p.title;
  if (p.ariaLabel) b.setAttribute("aria-label", p.ariaLabel);
  if (p.disabled) b.disabled = true;
  if (p.onClick) b.addEventListener("click", p.onClick);
  setButton(b, { variant: p.variant ?? "secondary", icon: p.icon, label: p.label ?? "", kbd: p.kbd });
  return b;
}

/** A square icon-only button; the label is announced and shown as tooltip. */
export function iconButton(name: IconName, label: string, p: Omit<ButtonProps, "icon" | "label" | "ariaLabel"> = {}): HTMLButtonElement {
  return button({ variant: "ghost", ...p, icon: name, ariaLabel: label, title: p.title ?? label, class: `btn--icon ${p.class ?? ""}` });
}

/** Change label, icon, variant or shortcut of an existing button (keeps listeners and focus). */
export function setButton(b: HTMLButtonElement, p: { label?: string; icon?: IconName | null; variant?: ButtonVariant; kbd?: string | null }) {
  if (p.variant) {
    if (b.dataset.variant) b.classList.remove(`btn--${b.dataset.variant}`);
    b.classList.add(`btn--${p.variant}`);
    b.dataset.variant = p.variant;
  }
  if (p.icon !== undefined) {
    b.querySelector(":scope > .icon")?.remove();
    if (p.icon) b.prepend(icon(p.icon));
  }
  if (p.label !== undefined) {
    let span = b.querySelector<HTMLElement>(":scope > .btn__label");
    if (!span) {
      span = document.createElement("span");
      span.className = "btn__label";
      b.querySelector(":scope > .icon") ? b.querySelector(":scope > .icon")!.after(span) : b.prepend(span);
    }
    span.textContent = p.label;
    span.hidden = !p.label;
  }
  if (p.kbd !== undefined) {
    b.querySelector(":scope > kbd")?.remove();
    if (p.kbd) {
      const k = document.createElement("kbd");
      k.textContent = p.kbd;
      k.setAttribute("aria-hidden", "true");
      b.append(k);
    }
  }
}
