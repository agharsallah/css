/** A virtual-scrolling data table over a paged loader: only the visible rows exist in the DOM, pages of rows are
 * fetched as they scroll into view. Keyboard: j/k or arrows move, Enter opens, Home/End jump. */

import { h, type Child } from "../lib/dom.ts";
import { icon } from "./icons.ts";

export interface Column<T> {
  key: string;
  label: string;
  width: string;
  render: (row: T) => Child;
  align?: "right";
  sort?: string;
  title?: (row: T) => string;
}

export interface Page<T> { total: number; rows: T[] }

export interface TableOptions<T> {
  columns: Column<T>[];
  load: (offset: number, limit: number) => Promise<Page<T>>;
  rowKey: (row: T) => string;
  onOpen?: (row: T) => void;
  onSelect?: (row: T) => void;
  sort?: { key: string; order: "asc" | "desc" };
  onSort?: (key: string) => void;
  empty?: string;
  rowHeight?: number;
  pageSize?: number;
  className?: string;
  label: string;
  onTotal?: (total: number) => void;
}

let activeTable: VirtualTable<never> | null = null;

export class VirtualTable<T> {
  el: HTMLElement;
  private viewport: HTMLElement;
  private spacer: HTMLElement;
  private rows: (T | undefined)[] = [];
  private total = 0;
  private loading = new Set<number>();
  private generation = 0;
  private selected = -1;
  private rh: number;
  private pageSize: number;
  private fresh = new Set<string>();
  private ro: ResizeObserver;
  private frame = 0;
  private loaded = false;

  constructor(private o: TableOptions<T>) {
    this.rh = o.rowHeight ?? 32;
    this.pageSize = o.pageSize ?? 200;
    const cols = o.columns.map((c) => c.width).join(" ");
    const head = h("div", { class: "thead", role: "row", style: { gridTemplateColumns: cols } },
      o.columns.map((c) => h("div", { role: "columnheader", class: c.align === "right" ? "num" : "", "aria-sort": o.sort?.key === c.sort ? (o.sort?.order === "asc" ? "ascending" : "descending") : null },
        c.sort && o.onSort
          ? h("button", { type: "button", onclick: () => o.onSort?.(c.sort as string) }, c.label, o.sort?.key === c.sort ? icon(o.sort?.order === "asc" ? "arrowUp" : "arrowDown", 12) : null)
          : c.label)));
    this.spacer = h("div", { style: { position: "relative" } });
    this.viewport = h("div", { class: "viewport", role: "rowgroup" }, this.spacer);
    this.el = h("div", { class: `table ${o.className ?? ""}`, role: "grid", "aria-label": o.label, tabindex: "0" }, head, this.viewport);
    this.viewport.addEventListener("scroll", () => this.schedule(), { passive: true });
    this.ro = new ResizeObserver(() => this.schedule());
    this.ro.observe(this.viewport);
    this.el.addEventListener("keydown", (e) => this.key(e));
    this.el.addEventListener("focus", () => (activeTable = this as unknown as VirtualTable<never>));
    activeTable = this as unknown as VirtualTable<never>;
    void this.reload();
  }

  get count(): number { return this.total; }

  /** Fetch again from the top. `highlight`: keys to flash (live arrivals). */
  async reload(opts: { keepScroll?: boolean; highlight?: string[] } = {}): Promise<void> {
    const gen = ++this.generation;
    this.loading.clear();
    const page = await this.o.load(0, this.pageSize).catch(() => ({ total: 0, rows: [] as T[] }));
    if (gen !== this.generation) return;
    this.total = page.total;
    this.rows = new Array<T | undefined>(page.total);
    page.rows.forEach((r, i) => (this.rows[i] = r));
    this.fresh = new Set(opts.highlight ?? []);
    if (!opts.keepScroll) {
      this.viewport.scrollTop = 0;
      this.selected = -1;
    }
    this.loaded = true;
    this.o.onTotal?.(this.total);
    this.render();
  }

  private schedule(): void {
    cancelAnimationFrame(this.frame);
    this.frame = requestAnimationFrame(() => this.render());
  }

  private async ensure(index: number): Promise<void> {
    const pageStart = Math.floor(index / this.pageSize) * this.pageSize;
    if (this.loading.has(pageStart)) return;
    this.loading.add(pageStart);
    const gen = this.generation;
    const page = await this.o.load(pageStart, this.pageSize).catch(() => null);
    if (!page || gen !== this.generation) return;
    page.rows.forEach((r, i) => (this.rows[pageStart + i] = r));
    this.render();
  }

  private render(): void {
    const height = this.total * this.rh;
    this.spacer.style.height = `${height}px`;
    this.spacer.replaceChildren();
    if (!this.total) {
      if (this.loaded) this.spacer.appendChild(h("div", { class: "empty" }, this.o.empty ?? "Nothing matches these filters."));
      return;
    }
    const top = this.viewport.scrollTop;
    const vh = this.viewport.clientHeight || 600;
    const start = Math.max(0, Math.floor(top / this.rh) - 8);
    const end = Math.min(this.total, Math.ceil((top + vh) / this.rh) + 8);
    const cols = this.o.columns.map((c) => c.width).join(" ");
    for (let i = start; i < end; i++) {
      const row = this.rows[i];
      if (row === undefined) {
        void this.ensure(i);
        this.spacer.appendChild(h("div", { class: "tr loading", style: { top: `${i * this.rh}px`, gridTemplateColumns: cols, height: `${this.rh}px` } }, h("div", { class: "td" }, "…")));
        continue;
      }
      const key = this.o.rowKey(row);
      const tr = h("div", {
        class: `tr${this.fresh.has(key) ? " new" : ""}`, role: "row", "aria-selected": i === this.selected ? "true" : "false",
        "data-key": key, style: { top: `${i * this.rh}px`, gridTemplateColumns: cols, height: `${this.rh}px` },
        onclick: () => { this.select(i); this.o.onOpen?.(row); },
      }, this.o.columns.map((c) => h("div", { class: `td${c.align === "right" ? " num" : ""}`, role: "gridcell", title: c.title?.(row) ?? null }, c.render(row))));
      this.spacer.appendChild(tr);
    }
  }

  select(i: number): void {
    if (!this.total) return;
    this.selected = Math.max(0, Math.min(this.total - 1, i));
    const top = this.selected * this.rh;
    if (top < this.viewport.scrollTop) this.viewport.scrollTop = top;
    else if (top + this.rh > this.viewport.scrollTop + this.viewport.clientHeight) this.viewport.scrollTop = top + this.rh - this.viewport.clientHeight;
    this.render();
    const row = this.rows[this.selected];
    if (row !== undefined) this.o.onSelect?.(row);
  }

  key(e: KeyboardEvent): boolean {
    const row = this.rows[this.selected];
    switch (e.key) {
      case "j": case "ArrowDown": this.select(this.selected + 1); break;
      case "k": case "ArrowUp": this.select(this.selected - 1); break;
      case "Home": this.select(0); break;
      case "End": this.select(this.total - 1); break;
      case "Enter": if (row !== undefined) this.o.onOpen?.(row); break;
      default: return false;
    }
    e.preventDefault();
    return true;
  }

  destroy(): void {
    this.ro.disconnect();
    cancelAnimationFrame(this.frame);
    this.generation++;
    if (activeTable === (this as unknown as VirtualTable<never>)) activeTable = null;
  }
}

/** j/k anywhere on the page drive the view's table (unless typing in a field). */
export function tableKey(e: KeyboardEvent): boolean {
  if (!activeTable || !activeTable.el.isConnected) return false;
  if (!["j", "k", "Enter"].includes(e.key)) return false;
  return activeTable.key(e);
}
