/** Sessions: one row per conversation (session_id), newest activity first. */

import { filterBar } from "../../components/filterbar.ts";
import { pill } from "../../components/pill.ts";
import { VirtualTable } from "../../components/table.ts";
import { get, sinceOf, type SessionRow } from "../../lib/api.ts";
import { h } from "../../lib/dom.ts";
import { compact, ms, num, shortId, time } from "../../lib/format.ts";
import { navigate, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";

export function mount(root: HTMLElement, route: Route) {
  setLayout("flush");
  setTitle("Sessions");
  let query = route.query;
  const bar = filterBar({
    query, data: {}, placeholder: "Search session id or masked text",
    facets: [
      { key: "source", label: "Source", options: [["live", "live turns"], ["mcp", "MCP clients"], ["eval", "eval runs"], ["dialects", "dialect suite"]] },
      { key: "status", label: "Status", options: [["failed", "with a failed or degraded turn"]] },
    ],
  });
  const table = new VirtualTable<SessionRow>({
    label: "Sessions",
    rowKey: (r) => r.session_id,
    columns: [
      { key: "last", label: "Last turn", width: "5.5rem", render: (r) => time(r.last_ms) },
      { key: "id", label: "Session", width: "minmax(8rem, 1fr)", render: (r) => h("span", { class: "mono" }, shortId(r.session_id, 28)), title: (r) => r.session_id },
      { key: "turns", label: "Turns", width: "3.5rem", align: "right", render: (r) => r.turns },
      { key: "errors", label: "Failed", width: "3.5rem", align: "right", render: (r) => (r.errors ? h("span", { style: { color: "var(--err)" } }, String(r.errors)) : "0") },
      { key: "labels", label: "Labels in order", width: "minmax(10rem, 1.6fr)", render: (r) => h("span", { class: "row", style: { flexWrap: "nowrap", gap: "2px" } }, r.labels.slice(0, 6).map((l) => pill(l ?? "–")), r.labels.length > 6 ? h("span", { class: "muted" }, `+${r.labels.length - 6}`) : null) },
      { key: "loc", label: "Locale", width: "5.5rem", render: (r) => r.dialect ?? r.locale ?? "–" },
      { key: "src", label: "Source", width: "5rem", render: (r) => [r.source, r.holdout ? h("span", { class: "muted" }, " holdout") : null] },
      { key: "text", label: "First question (masked)", width: "minmax(10rem, 2fr)", render: (r) => r.holdout ? h("span", { class: "muted" }, "hidden") : r.first_text ?? h("span", { class: "muted" }, "–"), title: (r) => r.first_text ?? "" },
      { key: "time", label: "Time", width: "4.5rem", align: "right", render: (r) => ms(r.total_ms) },
      { key: "tok", label: "Tokens", width: "4rem", align: "right", render: (r) => compact(r.tokens) },
    ],
    load: (offset, limit) => get<{ total: number; rows: SessionRow[] }>("/traces/sessions", { since: sinceOf(query), source: query.get("source"), status: query.get("status"), q: query.get("q"), offset, limit }),
    onOpen: (r) => navigate(`/sessions/${encodeURIComponent(r.session_id)}`),
    onTotal: (n) => bar.setCount(`${num(n)} sessions`),
    empty: "No conversation in this time range.",
  });
  root.append(bar.el, table.el);
  return {
    update(r: Route) { query = r.query; bar.update(query, {}); void table.reload(); },
    destroy() { table.destroy(); },
  };
}
