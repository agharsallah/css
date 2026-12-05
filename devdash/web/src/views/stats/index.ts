/** Stats: latency percentiles per step and over time, Apertus calls and tokens, error rate by service, and how the
 * turns split by verdict, label, template, input, locale and dialect. Every bar opens the matching traces. */

import { barList, legend, timeChart } from "../../components/charts.ts";
import { get, sinceOf, TRACE_FILTERS, type Dist, type Stats } from "../../lib/api.ts";
import { h, type Child } from "../../lib/dom.ts";
import { compact, ms, num, pct } from "../../lib/format.ts";
import { navigate, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";

const DISTS: [string, string][] = [
  ["status", "Status"], ["verdict", "Guardrails verdict"], ["label", "Answer label"], ["template", "Reviewed template"],
  ["input_mode", "Input"], ["locale", "Locale"], ["dialect", "Dialect"], ["source", "Source"], ["guard_rule", "Guard rule"],
  ["failed_checks", "Output checks that failed"], ["pii_categories", "Personal data masked"],
];

function panel(title: string, hint: Child, body: Child): HTMLElement {
  return h("section", { class: "panel" }, h("header", null, h("h2", null, title), hint ? h("span", { class: "hint" }, hint) : null), h("div", { class: "body" }, body));
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("padded");
  setTitle("Stats");
  let query = route.query;
  let alive = true;

  const load = async () => {
    root.replaceChildren(h("div", { class: "skeleton", style: { height: "14rem" } }));
    const st = await get<Stats>("/traces/stats", { since: sinceOf(query), source: query.get("source") }).catch(() => null);
    if (!alive) return;
    if (!st || !st.total) {
      root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "No turn in this range"), h("p", null, "Widen the time range in the top bar.")));
      return;
    }
    const k = st.kpis;
    const times = st.series.map((b) => b.t);
    const pick = (key: string) => (value: string) => {
      if ((TRACE_FILTERS as readonly string[]).includes(key) || key === "status") navigate("/traces", { [key]: value === "none" ? null : value, range: query.get("range") });
    };
    const sourceSeg = h("div", { class: "seg", role: "group", "aria-label": "Turns" }, [["", "All turns"], ["live", "Live"], ["mcp", "MCP"], ["eval", "Eval"], ["dialects", "Dialect suite"]].map(([v, l]) =>
      h("button", { type: "button", "aria-pressed": (query.get("source") ?? "") === v ? "true" : "false", onclick: () => navigate("/stats", { source: v || null, range: query.get("range") }) }, l)));
    const stepTable = h("table", { class: "t" },
      h("thead", null, h("tr", null, h("th", null, "Step"), h("th", { class: "num" }, "Calls"), h("th", { class: "num" }, "p50"), h("th", { class: "num" }, "p95"), h("th", { class: "num" }, "p99"), h("th", { class: "num" }, "Slowest"), h("th", null, "p95 against the whole turn"))),
      h("tbody", null, Object.entries(st.steps).map(([name, p]) => h("tr", null,
        h("td", { class: name.includes(".") || name.endsWith("_llm") ? "muted" : "strong", style: { paddingLeft: name.includes(".") ? "var(--css-space-6)" : undefined } }, name),
        h("td", { class: "num" }, num(p.n)), h("td", { class: "num" }, ms(p.p50)), h("td", { class: "num strong" }, ms(p.p95)), h("td", { class: "num" }, ms(p.p99)), h("td", { class: "num muted" }, ms(p.max)),
        h("td", { style: { width: "22%" } }, h("span", { class: "track", style: { display: "block", height: "6px", background: "var(--sunken)", borderRadius: "3px" } },
          h("span", { style: { display: "block", height: "100%", borderRadius: "3px", background: name === "total" ? "var(--ink-3)" : "var(--c2)", width: `${Math.min(100, ((p.p95 ?? 0) / Math.max(1, st.steps.total?.p95 ?? 1)) * 100)}%` } })))))));
    const bySvc = st.errors.by_service ?? [];

    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "row between" }, sourceSeg, h("span", { class: "muted" }, `${num(st.total)} turns, one bucket = ${st.bucket_s && st.bucket_s >= 3600 ? `${st.bucket_s / 3600} h` : `${Math.round((st.bucket_s ?? 60) / 60)} min`}`)),
      h("div", { class: "kpis" },
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Turn p50"), h("span", { class: "v" }, ms(k.p50_ms ?? null)), h("span", { class: "d" }, `p95 ${ms(k.p95_ms ?? null)}, p99 ${ms(st.steps.total?.p99 ?? null)}`)),
        h("div", { class: "kpi", "data-tone": (k.error_rate ?? 0) > 0.02 ? "err" : null }, h("span", { class: "k" }, "Error rate"), h("span", { class: "v" }, pct(k.error_rate ?? null)), h("span", { class: "d" }, `degraded ${pct(k.degraded_rate ?? null)}`)),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Apertus calls per turn"), h("span", { class: "v" }, num(st.apertus.calls_per_turn ?? null, 2)), h("span", { class: "d" }, `p95 ${num(st.apertus.calls_p95 ?? null)}, ${num(st.apertus.calls ?? 0)} in all`)),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Tokens per turn"), h("span", { class: "v" }, compact(st.apertus.tokens_per_turn ?? null)), h("span", { class: "d" }, `p95 ${compact(st.apertus.tokens_p95 ?? null)}, ${compact(st.apertus.tokens ?? 0)} in all`)),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Estimated cost"), h("span", { class: "v" }, st.apertus.cost !== null && st.apertus.cost !== undefined ? `CHF ${num(st.apertus.cost, 2)}` : "–"), h("span", { class: "d" }, st.apertus.cost_per_1k ? `at CHF ${st.apertus.cost_per_1k} per 1k tokens` : "set DEVDASH_COST_PER_1K_TOKENS")),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Circuit opens"), h("span", { class: "v" }, num(st.errors.circuit_open ?? 0)), h("span", { class: "d" }, `TTS fallbacks ${num(st.tts.fallbacks ?? 0)}`))),
      h("div", { class: "grid g2" },
        panel("Turn latency over time", legend([{ name: "p50", color: "var(--c2)" }, { name: "p95", color: "var(--c4)" }]), timeChart({
          times, sparse: true, label: "Turn latency p50 and p95 over time", format: (v) => ms(v),
          series: [{ name: "p50", color: "var(--c2)", values: st.series.map((b) => b.latency.total?.p50 ?? null) }, { name: "p95", color: "var(--c4)", values: st.series.map((b) => b.latency.total?.p95 ?? null), dashed: true }],
        })),
        panel("Apertus tokens over time", legend([{ name: "tokens", color: "var(--c6)" }]), timeChart({
          times, kind: "stack", label: "Apertus tokens over time", format: (v) => compact(v),
          series: [{ name: "tokens", color: "var(--c6)", values: st.series.map((b) => b.tokens) }],
        }))),
      panel("Latency per step", "children of answer-engine and the guards' Apertus calls indented", stepTable),
      h("div", { class: "grid g2" },
        panel("Errors by service", "calls in range that ended in an error", bySvc.length ? h("table", { class: "t" },
          h("thead", null, h("tr", null, h("th", null, "Service"), h("th", { class: "num" }, "Calls"), h("th", { class: "num" }, "Errors"), h("th", { class: "num" }, "Rate"))),
          h("tbody", null, bySvc.map((r) => h("tr", null, h("td", null, r.service), h("td", { class: "num" }, num(r.calls)), h("td", { class: "num strong" }, num(r.errors)), h("td", { class: "num" }, pct(r.rate)))))) : h("p", { class: "muted" }, "No service error in this range.")),
        panel("Errors by kind", null, barList(st.errors.by_kind ?? [], { tone: () => "err", onPick: (v) => navigate("/traces", { failure: v, range: query.get("range") }) }))),
      h("div", { class: "grid g3" }, DISTS.filter(([key]) => (st.distributions[key] ?? []).length).map(([key, title]) =>
        panel(title, null, barList(st.distributions[key] as Dist, { total: st.total, onPick: (TRACE_FILTERS as readonly string[]).includes(key) || key === "status" ? pick(key) : undefined, limit: 8 })))),
      (st.tts.providers ?? []).length ? panel("Speech-out providers", null, barList(st.tts.providers ?? [])) : null));
  };
  void load();
  return {
    update(r: Route) { query = r.query; void load(); },
    destroy() { alive = false; },
  };
}
