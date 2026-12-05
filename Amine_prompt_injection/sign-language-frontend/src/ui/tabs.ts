/** App navigation tabs: a pill group in the header on desktop, a bottom navigation bar on phones. */

import "./tabs.css";

import { h } from "../dom";
import { slidingThumb } from "./segmented";
import { icon, type IconName } from "./icons";

export interface TabItem<T extends string> {
  value: T;
  label: string;
  icon: IconName;
}

export interface Tabs<T extends string> {
  root: HTMLElement;
  select(value: T): void;
}

export function tabs<T extends string>(p: { label: string; items: TabItem<T>[]; onSelect: (value: T) => void }): Tabs<T> {
  const root = h("nav", { class: "tabs", role: "tablist", "aria-label": p.label });
  const buttons = p.items.map((it) => {
    const b = h("button", { type: "button", role: "tab", "data-view": it.value, "aria-selected": "false" }, icon(it.icon), h("span", {}, it.label));
    b.addEventListener("click", () => p.onSelect(it.value));
    return b;
  });
  root.append(...buttons);
  const place = slidingThumb(root, '[aria-selected="true"]');
  return {
    root,
    select(value: T) {
      for (const b of buttons) b.setAttribute("aria-selected", String(b.dataset.view === value));
      place();
    },
  };
}
