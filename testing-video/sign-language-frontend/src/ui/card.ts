/** Card: the white myCSS surface with the css.ch layered shadow. Tones: subtle (warm stone, flat), ai (SIA purple
 * accent: answers from Apertus / answer-engine), dark (the camera stage). */

import "./card.css";

import { h } from "../dom";
import { icon, type IconName } from "./icons";

type Child = Node | string | null | undefined | false;

export interface CardHeaderProps {
  title: string | Node;
  subtitle?: string | Node;
  icon?: IconName;
  /** right-aligned extras (badges, buttons) */
  actions?: Child[];
  level?: "h2" | "h3";
}

export interface CardProps extends Partial<CardHeaderProps> {
  tone?: "default" | "subtle" | "ai" | "dark";
  tag?: "section" | "div" | "article" | "aside";
  class?: string;
  /** less padding (for media like the camera) */
  flush?: boolean;
  attrs?: Record<string, string>;
}

export function cardHeader(p: CardHeaderProps): HTMLElement {
  return h(
    "header",
    { class: "card__header" },
    p.icon ? h("span", { class: "card__icon" }, icon(p.icon)) : null,
    h("div", { class: "card__heading" }, h(p.level ?? "h2", { class: "card__title" }, p.title), p.subtitle ? h("p", { class: "card__subtitle" }, p.subtitle) : null),
    p.actions?.length ? h("div", { class: "card__actions" }, ...p.actions) : null,
  );
}

export function card(p: CardProps, ...children: Child[]): HTMLElement {
  const cls = ["card", p.tone && p.tone !== "default" ? `card--${p.tone}` : "", p.flush ? "card--flush" : "", p.class ?? ""].filter(Boolean).join(" ");
  return h(
    p.tag ?? "section",
    { class: cls, ...(p.attrs ?? {}) },
    p.title ? cardHeader({ title: p.title, subtitle: p.subtitle, icon: p.icon, actions: p.actions, level: p.level }) : null,
    ...children,
  );
}

/** A titled group inside a card. */
export function section(title: string | Node, ...children: Child[]): HTMLElement {
  return h("div", { class: "card__section" }, h("h3", { class: "card__section-title" }, title), ...children);
}
