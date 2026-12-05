/** Segmented control: a radio group drawn as one pill with a sliding thumb behind the chosen option. */

import "./segmented.css";

import { h } from "../dom";
import { icon, type IconName } from "./icons";

export interface SegmentOption<T extends string> {
  value: T;
  label: string;
  icon?: IconName;
  title?: string;
}

export interface SegmentedProps<T extends string> {
  label: string;
  options: SegmentOption<T>[];
  value: T;
  size?: "sm" | "md";
  onChange?: (value: T) => void;
  class?: string;
}

export interface Segmented<T extends string> {
  root: HTMLElement;
  readonly value: T;
  setValue(value: T): void;
}

/** Keeps a thumb element under the selected item of a group (also when the group is resized or shown). */
export function slidingThumb(root: HTMLElement, selector: string): () => void {
  const thumb = h("span", { class: "thumb", "aria-hidden": "true" });
  root.prepend(thumb);
  const place = () => {
    const sel = root.querySelector<HTMLElement>(selector);
    if (!sel || !sel.offsetWidth) {
      root.classList.remove("has-thumb");
      return;
    }
    root.style.setProperty("--thumb-x", `${sel.offsetLeft}px`);
    root.style.setProperty("--thumb-y", `${sel.offsetTop}px`);
    root.style.setProperty("--thumb-w", `${sel.offsetWidth}px`);
    root.style.setProperty("--thumb-h", `${sel.offsetHeight}px`);
    // the first placement must not animate in from the left edge
    if (!root.classList.contains("has-thumb")) requestAnimationFrame(() => root.classList.add("has-thumb"));
  };
  new ResizeObserver(place).observe(root);
  return place;
}

export function segmented<T extends string>(p: SegmentedProps<T>): Segmented<T> {
  let value = p.value;
  const root = h("div", { class: `segmented segmented--${p.size ?? "md"} ${p.class ?? ""}`, role: "radiogroup", "aria-label": p.label });
  const buttons = p.options.map((o) => {
    const b = h("button", { type: "button", role: "radio", "data-value": o.value, title: o.title }, o.icon ? icon(o.icon) : null, h("span", {}, o.label));
    b.addEventListener("click", () => {
      api.setValue(o.value);
      p.onChange?.(o.value);
    });
    return b;
  });
  root.append(...buttons);
  const place = slidingThumb(root, '[aria-checked="true"]');
  const api: Segmented<T> = {
    root,
    get value() {
      return value;
    },
    setValue(v: T) {
      value = v;
      for (const b of buttons) b.setAttribute("aria-checked", String(b.dataset.value === v));
      place();
    },
  };
  api.setValue(value);
  return api;
}
