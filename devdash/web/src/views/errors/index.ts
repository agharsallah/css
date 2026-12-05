/** Errors, grouped like Sentry: one group per (service, error kind) from the traces, and per normalised message or
 * exception from the service logs. Count, first and last seen, a histogram over the range, and the turns it hit. */

import { miniBars } from "../../components/charts.ts";
import { icon } from "../../components/icons.ts";
import { pill } from "../../components/pill.ts";
import { get, sinceOf, type ErrorGroup } from "../../lib/api.ts";
import { debounce, h } from "../../lib/dom.ts";
import { ago, dateTime, idTail, num, time } from "../../lib/format.ts";
import { href, setQuery, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";
import { on } from "../../lib/sse.ts";

const ORIGINS: [string, string][] = [["", "All"], ["trace", "From traces"], ["log", "From logs"]];
const SOURCES: [string, string][] = [["", "All turns"], ["live", "Live"], ["mcp", "MCP"], ["eval", "Eval"], ["dialects", "Dialect suite"]];

function seg(options: [string, string][], current: string, key: string, label: string): HTMLElement {
  return h("div", { class: "seg", role: "group", "aria-label": label }, options.map(([v, l]) =>
    h("button", { type: "button", "aria-pressed": v === current ? "true" : "false", onclick: () => setQuery({ [key]: v || null }) }, l)));
}

function detail(g: ErrorGroup, bucketMs: number): HTMLElement {
  const examples = g.examples;
  return h("div", { class: "stack", style: { padding: "var(--css-space-4)" } },
    h("div", { class: "stack", style: { gap: "var(--css-space-1)" } }, h("h2", null, g.title), h("div", { class: "row" }, pill(g.origin === "log" ? "log" : "trace", "mute"), pill(g.service, "mute"), pill(g.kind, "err"))),
    h("dl", { class: "kv" },
      h("dt", null, "Events"), h("dd", { class: "strong" }, num(g.count)),
      g.turn_failed !== undefined ? [h("dt", null, "Turns it failed"), h("dd", null, `${num(g.turn_failed)} (the rest were served degraded)`)] : null,
      h("dt", null, "First seen"), h("dd", null, dateTime(g.first_ms)),
      h("dt", null, "Last seen"), h("dd", null, `${dateTime(g.last_ms)} (${ago(g.last_ms)})`),
      g.sources ? [h("dt", null, "Where"), h("dd", null, Object.entries(g.sources).map(([k, v]) => `${k} ${v}`).join(", "))] : null),
    h("div", null, h("h3", null, "Over the range"), miniBars(g.histogram, { width: 360, height: 48, label: `events per ${Math.round(bucketMs / 60000)} min` })),
    g.origin === "trace" ? [
      h("h3", null, "Latest turns"),
      h("table", { class: "t" }, h("tbody", null, examples.map((e) => h("tr", null,
        h("td", { class: "nowrap muted" }, time(e.started_ms as number)),
        h("td", null, h("a", { class: "mono", href: href(`/traces/${encodeURIComponent(String(e.trace_id))}`) }, idTail(String(e.trace_id), 16))),
        h("td", null, pill((e.label as string | null) ?? (e.template ? `template ${e.template}` : "–"))))))),
      h("a", { class: "btn", href: href("/traces", { failure: g.kind }) }, icon("traces"), "All turns with this error"),
    ] : [
      h("h3", null, "Latest lines"),
      examples.map((e) => h("div", { class: "stack", style: { gap: "var(--css-space-1)" } },
        h("div", { class: "muted" }, `${time(e.ts_ms as number)} ${String(e.service)} ${String(e.level)}`),
        h("div", { class: "text-block mono" }, String(e.message ?? ""), Array.isArray(e.traceback) && e.traceback.length ? `\n${(e.traceback as string[]).join("\n")}` : ""))),
      h("a", { class: "btn", href: href("/logs", { service: g.service, level: "ERROR" }) }, icon("logs"), "Open the log"),
    ]);
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("flush");
  setTitle("Errors");
  let query = route.query;
  let groups: ErrorGroup[] = [];
  let bucketMs = 60_000;
  const toolbar = h("div", { class: "filters" });
  const list = h("div", { style: { overflow: "auto" } });
  const side = h("div", { class: "side" });
  root.append(toolbar, h("div", { class: "split" }, list, side));

  const render = () => {
    const openId = query.get("open") ?? groups[0]?.id ?? null;
    const total = groups.reduce((a, g) => a + g.count, 0);
    toolbar.replaceChildren(seg(ORIGINS, query.get("origin") ?? "", "origin", "Origin"), seg(SOURCES, query.get("source") ?? "", "source", "Turns"),
      h("span", { class: "count" }, `${num(groups.length)} groups, ${num(total)} events`));
    if (!groups.length) {
      list.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "No error in this range"), h("p", null, "Errors from failed or degraded turns and ERROR lines of the service logs (logs/<service>.log) land here.")));
      side.replaceChildren();
      return;
    }
    list.replaceChildren(h("table", { class: "t" },
      h("thead", null, h("tr", null, h("th", null, "Error"), h("th", null, "Service"), h("th", null, "Trend"), h("th", { class: "num" }, "Events"), h("th", { class: "num" }, "Turns failed"), h("th", null, "Last seen"), h("th", null, "First seen"))),
      h("tbody", null, groups.map((g) => {
        const tr = h("tr", { class: "link", tabindex: "0", "aria-selected": g.id === openId ? "true" : "false", "data-group": g.id, style: g.id === openId ? { background: "var(--select)" } : {} },
          h("td", null, h("div", { class: "strong" }, g.kind), h("div", { class: "muted" }, g.origin === "log" ? `log: ${g.title}` : `from ${g.origin === "trace" ? "traces" : g.origin}`)),
          h("td", null, g.service),
          h("td", null, miniBars(g.histogram, { width: 120, height: 22, label: "events over the range" })),
          h("td", { class: "num strong" }, num(g.count)),
          h("td", { class: "num" }, g.turn_failed !== undefined ? num(g.turn_failed) : "–"),
          h("td", { class: "nowrap" }, ago(g.last_ms)),
          h("td", { class: "nowrap muted" }, ago(g.first_ms)));
        const open = () => setQuery({ open: g.id });
        tr.addEventListener("click", open);
        tr.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
        return tr;
      }))));
    const g = groups.find((x) => x.id === openId);
    side.replaceChildren(g ? detail(g, bucketMs) : h("div", { class: "empty-state" }, "Pick an error group."));
  };

  const load = async () => {
    const data = await get<{ groups: ErrorGroup[]; from_ms: number; to_ms: number }>("/errors", { since: sinceOf(query), origin: query.get("origin"), source: query.get("source") }).catch(() => ({ groups: [], from_ms: 0, to_ms: 0 }));
    groups = data.groups.sort((a, b) => (b.last_ms ?? 0) - (a.last_ms ?? 0));
    const n = groups[0]?.histogram.length ?? 1;
    bucketMs = Math.max(60_000, (data.to_ms - data.from_ms) / Math.max(1, n));
    render();
  };
  void load();
  const reload = debounce(() => void load(), 2000);
  const off1 = on("trace", (r) => { if (r.status !== "ok") reload(); });
  const off2 = on("log", (l) => { if (l.level === "ERROR" || l.level === "CRITICAL" || l.exception) reload(); });
  return {
    update(r: Route) {
      const onlyOpen = r.query.get("origin") === query.get("origin") && r.query.get("source") === query.get("source") && r.query.get("range") === query.get("range");
      query = r.query;
      if (onlyOpen) render();
      else void load();
    },
    destroy() { off1(); off2(); },
  };
}
