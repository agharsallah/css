/** Traces: the runs table. Every turn (its phases merged), filtered and sorted on the server, virtual scrolling,
 * new traces arrive live at the top. */

import { filterBar, type FacetDef } from "../../components/filterbar.ts";
import { icon } from "../../components/icons.ts";
import { dot, pill } from "../../components/pill.ts";
import { VirtualTable, type Column } from "../../components/table.ts";
import { get, traceParams, type Dist, type TraceRow } from "../../lib/api.ts";
import { debounce, h } from "../../lib/dom.ts";
import { compact, idTail, ms, num, time } from "../../lib/format.ts";
import { navigate, setQuery, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";
import { on } from "../../lib/sse.ts";

export const FACETS: FacetDef[] = [
  { key: "status", label: "Status", options: [["ok", "ok"], ["degraded", "degraded"], ["error", "error"], ["failed", "degraded or error"]] },
  { key: "source", label: "Source", options: [["live", "live turns"], ["mcp", "MCP clients"], ["eval", "eval runs"], ["dialects", "dialect suite"]] },
  { key: "verdict", label: "Verdict" },
  { key: "label", label: "Label" },
  { key: "template", label: "Template" },
  { key: "input_mode", label: "Input" },
  { key: "locale", label: "Locale" },
  { key: "dialect", label: "Dialect" },
  { key: "failure", label: "Failure" },
];

export function stepBar(r: TraceRow): HTMLElement {
  const parts: [string, string][] = [["speech_in", "var(--c4)"], ["privacy", "var(--c6)"], ["guardrails", "var(--c6)"], ["answer", "var(--c2)"], ["tts", "var(--c4)"]];
  const total = Math.max(1, parts.reduce((a, [k]) => a + (r.steps[k] ?? 0), 0));
  return h("span", { class: "stepbar", title: parts.filter(([k]) => k in r.steps).map(([k]) => `${k} ${ms(r.steps[k])}`).join(", ") },
    parts.filter(([k]) => k in r.steps).map(([k, c]) => h("i", { style: { width: `${((r.steps[k] ?? 0) / total) * 100}%`, background: k === "guardrails" ? "var(--c1)" : c } })));
}

export function traceColumns(): Column<TraceRow>[] {
  return [
    { key: "status", label: "", width: "1rem", render: (r) => dot(r.status === "ok" ? "ok" : r.status === "degraded" ? "warn" : "err", r.status) },
    { key: "time", label: "Started", width: "5.5rem", render: (r) => time(r.started_ms), sort: "started", title: (r) => r.started_at },
    { key: "trace", label: "Trace", width: "minmax(6rem, 0.8fr)", render: (r) => h("span", { class: "mono" }, idTail(r.trace_id, 18)), title: (r) => r.trace_id },
    { key: "input", label: "Input", width: "6.5rem", render: (r) => [r.input_mode ?? "–", " ", h("span", { class: "muted" }, r.dialect ?? r.locale ?? "")] },
    { key: "verdict", label: "Verdict", width: "8rem", render: (r) => pill(r.verdict ?? "–") },
    { key: "label", label: "Label", width: "6.5rem", render: (r) => pill(r.label ?? "–") },
    { key: "text", label: "Masked text", width: "minmax(10rem, 2fr)", render: (r) => r.holdout ? h("span", { class: "muted" }, "holdout case: text hidden") : r.text ?? h("span", { class: "muted" }, r.template ? `template ${r.template}` : "no text logged"), title: (r) => r.text ?? "" },
    { key: "steps", label: "Steps", width: "6rem", render: stepBar },
    { key: "total", label: "Duration", width: "5rem", align: "right", render: (r) => ms(r.total_ms), sort: "total_ms" },
    { key: "tokens", label: "Tokens", width: "4rem", align: "right", render: (r) => (r.tokens ? compact(r.tokens) : "–"), sort: "tokens" },
  ];
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("flush");
  setTitle("Traces");
  let query = route.query;
  let facets: Record<string, Dist> = {};
  let paused = false;
  const fresh: string[] = [];
  const minSel = h("select", { class: "input", "aria-label": "Minimum duration" },
    [["", "any duration"], ["2000", "over 2 s"], ["10000", "over 10 s"], ["20000", "over 20 s"], ["30000", "over 30 s"]].map(([v, l]) => h("option", { value: v, selected: (query.get("min_ms") ?? "") === v }, l)));
  minSel.addEventListener("change", () => setQuery({ min_ms: minSel.value || null }));
  const pauseBtn = h("button", { class: "btn ghost", type: "button", "aria-pressed": "false", title: "Pause live updates" }, icon("pause"), "Pause");
  pauseBtn.addEventListener("click", () => {
    paused = !paused;
    pauseBtn.replaceChildren(icon(paused ? "play" : "pause"), paused ? "Resume" : "Pause");
    pauseBtn.setAttribute("aria-pressed", String(paused));
    if (!paused) void table.reload({ keepScroll: true, highlight: fresh.splice(0) });
  });
  const bar = filterBar({ facets: FACETS, query, data: facets, extra: [minSel, pauseBtn] });

  const sortOf = (q: URLSearchParams) => ({ key: q.get("sort") || "started", order: (q.get("order") as "asc" | "desc") || "desc" });
  const makeTable = () => new VirtualTable<TraceRow>({
    label: "Traces",
    columns: traceColumns(),
    rowKey: (r) => r.trace_id,
    sort: sortOf(query),
    onSort: (key) => {
      const cur = sortOf(query);
      setQuery({ sort: key === "started" ? null : key, order: cur.key === key && cur.order === "desc" ? "asc" : null });
    },
    load: (offset, limit) => get<{ total: number; rows: TraceRow[] }>("/traces", traceParams(query, { offset, limit, sort: sortOf(query).key, order: sortOf(query).order })),
    onOpen: (r) => navigate(`/traces/${encodeURIComponent(r.trace_id)}`),
    onTotal: (n) => bar.setCount(`${num(n)} traces`),
    empty: "No trace matches these filters in this time range. Widen the range or clear a filter.",
  });
  let table = makeTable();
  root.append(bar.el, table.el);

  const loadFacets = async () => {
    facets = (await get<{ facets: Record<string, Dist> }>("/traces/facets", { since: traceParams(query).since }).catch(() => ({ facets: {} }))).facets;
    bar.update(query, facets);
  };
  void loadFacets();

  const liveReload = debounce(() => {
    if (paused) return;
    void table.reload({ keepScroll: true, highlight: fresh.splice(0) });
    void loadFacets();
  }, 400);
  const off = on("trace", (row) => {
    fresh.push(row.trace_id);
    if (sortOf(query).key === "started") liveReload();
  });

  return {
    update(r: Route) {
      const sortChanged = JSON.stringify(sortOf(r.query)) !== JSON.stringify(sortOf(query));
      query = r.query;
      minSel.value = query.get("min_ms") ?? "";
      if (sortChanged) {
        table.destroy();
        const next = makeTable();
        table.el.replaceWith(next.el);
        table = next;
      } else void table.reload();
      void loadFacets();
    },
    destroy() {
      off();
      table.destroy();
    },
  };
}
