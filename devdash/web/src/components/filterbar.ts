/** The filter bar: a search field (/ focuses it) and one chip per facet, each a multi-select menu with counts.
 * State lives in the URL (setQuery), so every filtered view is a link. */

import type { Dist } from "../lib/api.ts";
import { debounce, h, type Child } from "../lib/dom.ts";
import { setQuery } from "../lib/router.ts";
import { icon } from "./icons.ts";

export interface FacetDef { key: string; label: string; options?: [string, string][] }

let openMenu: HTMLElement | null = null;

function closeMenu(): void {
  openMenu?.remove();
  openMenu = null;
}

document.addEventListener("click", (e) => {
  if (openMenu && !openMenu.contains(e.target as Node) && !(e.target as HTMLElement).closest?.(".chip")) closeMenu();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });

export function filterBar(o: { facets: FacetDef[]; query: URLSearchParams; data: Record<string, Dist>; placeholder?: string; extra?: Child; searchKey?: string }) {
  const searchKey = o.searchKey ?? "q";
  const search = h("input", { class: "input", type: "search", placeholder: o.placeholder ?? "Search masked text, trace or session id", "aria-label": "Search", value: o.query.get(searchKey) ?? "", "data-search": "true" });
  search.addEventListener("input", debounce(() => setQuery({ [searchKey]: search.value.trim() || null }), 250));
  const count = h("span", { class: "count" });
  const chips = h("div", { class: "row" });
  const el = h("div", { class: "filters", role: "search" }, h("span", { class: "search" }, icon("search"), search), chips, o.extra ?? null, count);

  const renderChips = (query: URLSearchParams, data: Record<string, Dist>) => {
    chips.replaceChildren(...o.facets.map((f) => {
      const selected = (query.get(f.key) ?? "").split(",").filter(Boolean);
      const active = selected.length > 0;
      const labelOf = (v: string) => f.options?.find(([k]) => k === v)?.[1] ?? v;
      const chip = h("button", { class: "chip", type: "button", "data-active": active ? "true" : "false", "aria-haspopup": "true", "data-facet": f.key },
        active ? icon("filter") : icon("plus"), f.label, active ? [": ", h("b", null, selected.length > 2 ? `${selected.length} selected` : selected.map(labelOf).join(", "))] : null, icon("chevronDown"));
      chip.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (openMenu?.dataset.facet === f.key) { closeMenu(); return; }
        closeMenu();
        const values: [string, number | null][] = f.options ? f.options.map(([k]) => [k, (data[f.key] ?? []).find(([v]) => v === k)?.[1] ?? null]) : (data[f.key] ?? []);
        const set = new Set(selected);
        const apply = () => setQuery({ [f.key]: [...set].join(",") || null });
        const menu = h("div", { class: "menu", role: "menu", "data-facet": f.key },
          values.length ? values.map(([v, n]) => {
            const cb = h("input", { type: "checkbox", checked: set.has(v) });
            cb.addEventListener("change", () => { if (cb.checked) set.add(v); else set.delete(v); apply(); });
            return h("label", { role: "menuitemcheckbox" }, cb, h("span", { class: "ellipsis" }, labelOf(v)), n !== null ? h("span", { class: "n" }, String(n)) : null);
          }) : h("div", { class: "muted", style: { padding: "var(--css-space-2)" } }, "No values in this range."),
          h("div", { class: "foot" }, h("button", { class: "btn ghost", type: "button", onclick: () => { set.clear(); apply(); closeMenu(); } }, "Clear"), h("button", { class: "btn", type: "button", onclick: closeMenu }, "Done")));
        const r = chip.getBoundingClientRect();
        menu.style.left = `${Math.min(r.left, window.innerWidth - 240)}px`;
        menu.style.top = `${r.bottom + 4}px`;
        document.body.appendChild(menu);
        openMenu = menu;
        (menu.querySelector("input") as HTMLInputElement | null)?.focus();
      });
      return chip;
    }));
  };
  renderChips(o.query, o.data);
  return {
    el,
    search,
    setCount(text: string) { count.textContent = text; },
    update(query: URLSearchParams, data: Record<string, Dist>) {
      if (document.activeElement !== search) search.value = query.get(searchKey) ?? "";
      renderChips(query, data);
    },
  };
}
