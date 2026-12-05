/** What views may ask of the shell: the page title in the topbar, and the content area's layout. */

import { h, type Child } from "./dom.ts";

let titleEl: HTMLElement | null = null;
let contentEl: HTMLElement | null = null;

export function bindShell(title: HTMLElement, content: HTMLElement): void {
  titleEl = title;
  contentEl = content;
}

export function setTitle(title: string, ...crumbs: Child[]): void {
  document.title = `${title}: devdash`;
  titleEl?.replaceChildren(...crumbs.flatMap((c) => [h("span", { class: "crumb" }, c), h("span", { class: "crumb", "aria-hidden": "true" }, "/")]), h("span", { class: "ellipsis" }, title));
}

/** Full-bleed views (tables with their own scroll) use `flush`. */
export function setLayout(kind: "padded" | "flush"): void {
  contentEl?.classList.toggle("flush", kind === "flush");
}
