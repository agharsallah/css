/** Form fields: labelled control, switch (a styled checkbox), select with a chevron. */

import "./field.css";

import { h } from "../dom";
import { icon } from "./icons";

type Child = Node | string | null | undefined | false;

/** A label above its control, with an optional hint below. */
export function field(label: Child, control: HTMLElement, hint?: Child, opts: { inline?: boolean; class?: string } = {}): HTMLLabelElement {
  return h(
    "label",
    { class: `field ${opts.inline ? "field--inline" : ""} ${opts.class ?? ""}` },
    h("span", { class: "field__label" }, label),
    control,
    hint ? h("span", { class: "field__hint" }, hint) : null,
  );
}

/** Turn a checkbox into a switch with its label. Pass an existing input to keep its id and listeners. */
export function switchField(p: { label: Child; input?: HTMLInputElement; checked?: boolean; title?: string; hint?: Child; class?: string }): HTMLLabelElement {
  const input = p.input ?? (h("input", { type: "checkbox" }) as HTMLInputElement);
  input.type = "checkbox";
  input.setAttribute("role", "switch");
  if (p.checked !== undefined) input.checked = p.checked;
  return h(
    "label",
    { class: `switch ${p.class ?? ""}`, title: p.title, for: input.id || undefined },
    input,
    h("span", { class: "switch__text" }, h("span", {}, p.label), p.hint ? h("small", { class: "switch__hint" }, p.hint) : null),
  );
}

/** Wrap a <select> so it gets the token styling and a chevron. Returns the wrapper. */
export function selectField(select: HTMLSelectElement): HTMLElement {
  return h("span", { class: "select" }, select, icon("chevron-down"));
}
