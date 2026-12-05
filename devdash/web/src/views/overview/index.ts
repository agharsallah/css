/** Overview: the system at a glance. Service map (health + traffic), the range's KPIs, traffic over time, where the
 * time goes per step, the newest error groups, the latest eval gate, and the turns arriving live. */

import { barList, legend, sparkline, timeChart } from "../../components/charts.ts";
import { drawer, json } from "../../components/drawer.ts";
import { icon } from "../../components/icons.ts";
import { dot, pill } from "../../components/pill.ts";
import { serviceMap } from "../../components/servicemap.ts";
import { get, sinceOf, type ErrorGroup, type Health, type RunSummary, type ServiceHealth, type ServiceMap, type Stats, type TraceRow } from "../../lib/api.ts";
import { debounce, h, type Child } from "../../lib/dom.ts";
import { ago, compact, headline, ms, num, pct, shortId, time } from "../../lib/format.ts";
import { href, navigate, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";
import { on } from "../../lib/sse.ts";
import { stepBar } from "../traces/index.ts";

const STEP_LABEL: Record<string, string> = {
  speech_in: "Speech-in", privacy: "privacy-filter", guardrails: "guardrails", answer: "answer-engine", tts: "tts-api",
  "answer.retrieve": "retrieval", "answer.compose": "compose (Apertus)", "answer.repair": "repair", "answer.dialect": "dialect check",
  guard_llm: "guard (Apertus)", privacy_llm: "privacy (Apertus)", total: "whole turn",
};

function kpi(label: string, value: string, detail?: Child, tone?: "err" | "warn" | null, chart?: Child): HTMLElement {
  return h("div", { class: "kpi", "data-tone": tone ?? null }, h("span", { class: "k" }, label), h("span", { class: "v" }, value), detail ? h("span", { class: "d" }, detail) : null, chart ?? null);
}

function serviceDrawer(name: string, svc: ServiceHealth): void {
  const hist = svc.history.slice(-60);
  drawer(svc.label, h("div", { class: "stack" },
    h("dl", { class: "kv" },
      h("dt", null, "Status"), h("dd", null, pill(svc.status), svc.error ? h("span", { class: "muted" }, ` ${svc.error}`) : null),
      h("dt", null, "Health check"), h("dd", { class: "mono" }, `${svc.url}${svc.health_path}`),
      h("dt", null, "Answered in"), h("dd", null, ms(svc.ms ?? null)),
      h("dt", null, "Up since"), h("dd", null, svc.up_since ? `${ago(svc.up_since)} (seen by devdash)` : "–"),
      h("dt", null, "Breaker"), h("dd", null, svc.breaker ? [pill(svc.breaker.state), ` ${svc.breaker.failures} failures${svc.breaker.retry_in_s ? `, retry in ${svc.breaker.retry_in_s} s` : ""}`] : "not behind a breaker"),
      h("dt", null, "Breaker opened"), h("dd", null, `${svc.breaker_opens} times since devdash started`)),
    hist.length > 1 ? [h("h3", null, "Health check time, last checks"), sparkline(hist.map((p) => p.ms), { width: 360, height: 40, label: "health check time" })] : null,
    h("h3", null, "What /health returned"), json(svc.detail, { open: 2 }),
    h("div", { class: "row" }, h("a", { class: "btn", href: href("/logs", { service: name }) }, icon("logs"), "Logs of this service"), h("a", { class: "btn", href: href("/errors") }, icon("errors"), "Errors"))));
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("padded");
  setTitle("Overview");
  let query = route.query;
  let health: Health | null = null;
  let map: ServiceMap | null = null;
  let alive = true;

  const sm = serviceMap((id, name) => {
    const svc = name ? health?.services[name] : undefined;
    if (svc && name) serviceDrawer(name, svc);
    else if (id === "apertus") navigate("/stats");
  });
  const healthLine = h("span", { class: "hint" });
  const kpis = h("div", { class: "kpis" }, h("div", { class: "skeleton", style: { height: "3.5rem", width: "100%" } }));
  const traffic = h("div", { class: "body" });
  const steps = h("div", { class: "body" });
  const errors = h("div", { class: "body flush" });
  const gate = h("div", { class: "body" });
  const feed = h("div", { class: "body flush" });
  const feedRows: TraceRow[] = [];

  root.append(h("div", { class: "stack" },
    kpis,
    h("div", { class: "grid g-main" },
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Service map"), healthLine),
        h("div", { class: "mapwrap map" }, sm.el),
        h("footer", { class: "muted", style: { padding: "0 var(--css-space-4) var(--css-space-3)" } }, "Lamps: /health, polled every few seconds. Edges: calls, p95 and errors of the turns in range. A turn arriving live runs along its path.")),
      h("div", { class: "stack" },
        h("section", { class: "panel" }, h("header", null, h("h2", null, "Latest eval gate"), h("a", { href: href("/evals"), class: "hint" }, "all runs")), gate),
        h("section", { class: "panel" }, h("header", null, h("h2", null, "Newest errors"), h("a", { href: href("/errors"), class: "hint" }, "all error groups")), errors))),
    h("div", { class: "grid g-main" },
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Turns over time"), legend([{ name: "ok", color: "var(--c2)" }, { name: "degraded", color: "var(--warn)" }, { name: "error", color: "var(--err)" }])), traffic),
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Where the time goes"), h("span", { class: "hint" }, "p95 per step")), steps)),
    h("section", { class: "panel" }, h("header", null, h("h2", null, "Arriving now"), h("a", { href: href("/traces"), class: "hint" }, "all traces")), feed)));

  const renderFeed = () => {
    feed.replaceChildren(feedRows.length ? h("table", { class: "t" }, h("tbody", null, feedRows.slice(0, 8).map((r) => {
      const tr = h("tr", { class: "link", tabindex: "0" },
        h("td", { style: { width: "1rem" } }, dot(r.status === "ok" ? "ok" : r.status === "degraded" ? "warn" : "err", r.status)),
        h("td", { class: "nowrap muted" }, time(r.started_ms)),
        h("td", { class: "mono" }, shortId(r.trace_id, 14)),
        h("td", null, pill(r.label ?? r.verdict ?? "–")),
        h("td", { class: "ellipsis", style: { maxWidth: "28rem" } }, r.holdout ? h("span", { class: "muted" }, "holdout case: text hidden") : r.text ?? h("span", { class: "muted" }, "no text logged")),
        h("td", { style: { width: "6rem" } }, stepBar(r)),
        h("td", { class: "num" }, ms(r.total_ms)));
      const open = () => navigate(`/traces/${encodeURIComponent(r.trace_id)}`);
      tr.addEventListener("click", open);
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
      return tr;
    }))) : h("p", { class: "muted", style: { padding: "var(--css-space-3) var(--css-space-4)" } }, "No turn in this range yet. New turns appear here as the orchestrator writes them."));
  };

  const renderHealth = () => {
    sm.update(health, map);
    if (!health) return;
    const svcs = Object.values(health.services);
    const down = svcs.filter((s) => s.status === "down").length;
    const open = svcs.filter((s) => s.breaker && s.breaker.state !== "closed").length;
    healthLine.replaceChildren(dot(down ? "err" : open ? "warn" : "ok"), ` ${svcs.length - down} of ${svcs.length} up${open ? `, ${open} breaker open` : ""}, checked ${ago(health.checked_at)}`);
  };

  const load = async () => {
    const since = sinceOf(query);
    const [stats, m, h0, errs, runs, recent] = await Promise.all([
      get<Stats>("/traces/stats", { since }).catch(() => null),
      get<ServiceMap>("/traces/servicemap", { since }).catch(() => null),
      get<Health>("/health").catch(() => null),
      get<{ groups: ErrorGroup[] }>("/errors", { since }).catch(() => ({ groups: [] })),
      get<{ runs: RunSummary[] }>("/evals/runs", { kind: "eval" }).catch(() => ({ runs: [] })),
      get<{ rows: TraceRow[] }>("/traces", { since, limit: 8 }).catch(() => ({ rows: [] })),
    ]);
    if (!alive) return;
    map = m;
    health = h0;
    renderHealth();
    feedRows.splice(0, feedRows.length, ...recent.rows);
    renderFeed();

    const k = stats?.kpis;
    const series = stats?.series ?? [];
    kpis.replaceChildren(
      kpi("Turns", num(k?.turns ?? 0), k?.turns_per_min !== undefined ? `${num(k.turns_per_min, 2)} per minute, ${num(k.live ?? 0)} live` : null, null, sparkline(series.map((b) => b.turns), { width: 110, height: 22, label: "turns over time" })),
      kpi("Error rate", pct(k?.error_rate ?? null), `${num(k?.errors ?? 0)} turns failed`, (k?.error_rate ?? 0) > 0.02 ? "err" : null, sparkline(series.map((b) => b.errors), { width: 110, height: 22, color: "var(--err)", label: "errors over time" })),
      kpi("Degraded", pct(k?.degraded_rate ?? null), `${num(k?.degraded ?? 0)} turns served by a fallback`, (k?.degraded_rate ?? 0) > 0.05 ? "warn" : null),
      kpi("Turn p50", ms(k?.p50_ms ?? null), `p95 ${ms(k?.p95_ms ?? null)}`, null, sparkline(series.map((b) => b.latency.total?.p95 ?? null), { width: 110, height: 22, color: "var(--c4)", label: "p95 over time" })),
      kpi("Apertus", `${compact(stats?.apertus.tokens ?? 0)} tokens`, `${num(stats?.apertus.calls ?? 0)} calls, ${num(stats?.apertus.calls_per_turn ?? null, 1)} per turn`),
      kpi("Sessions", num(k?.sessions ?? 0), "conversations in range"));

    traffic.replaceChildren(series.length ? timeChart({
      times: series.map((b) => b.t), kind: "stack", label: "Turns over time by status", height: 170,
      series: [
        { name: "ok", color: "var(--c2)", values: series.map((b) => Math.max(0, b.turns - b.errors - b.degraded)) },
        { name: "degraded", color: "var(--warn)", values: series.map((b) => b.degraded) },
        { name: "error", color: "var(--err)", values: series.map((b) => b.errors) },
      ],
      onPick: (i) => {
        const b = series[i];
        if (b && stats?.bucket_s) navigate("/traces", { since: new Date(b.t).toISOString(), until: new Date(b.t + stats.bucket_s * 1000).toISOString(), range: query.get("range") });
      },
    }) : h("p", { class: "muted" }, "No turn in this range."));

    const stepRows = Object.entries(stats?.steps ?? {}).filter(([k2]) => k2 !== "total" && !k2.includes("."));
    const subRows = Object.entries(stats?.steps ?? {}).filter(([k2]) => k2.includes(".") || k2.endsWith("_llm"));
    steps.replaceChildren(stepRows.length ? h("div", { class: "stack" },
      barList(stepRows.map(([k2, p]) => [STEP_LABEL[k2] ?? k2, p.p95 ?? 0]), { format: (v) => ms(v) }),
      subRows.length ? [h("h3", null, "Inside answer-engine and the guards"), barList(subRows.filter(([k2]) => !stepRows.some(([s]) => s === k2)).map(([k2, p]) => [STEP_LABEL[k2] ?? k2, p.p95 ?? 0]), { format: (v) => ms(v) })] : null)
      : h("p", { class: "muted" }, "No step timings in this range."));

    const groups = errs.groups.slice().sort((a, b) => (b.last_ms ?? 0) - (a.last_ms ?? 0)).slice(0, 6);
    errors.replaceChildren(groups.length ? h("table", { class: "t" }, h("tbody", null, groups.map((g) => {
      const tr = h("tr", { class: "link" },
        h("td", null, h("div", { class: "strong ellipsis", style: { maxWidth: "16rem" } }, g.title), h("div", { class: "muted" }, `${g.origin === "log" ? "log" : "trace"}, last ${ago(g.last_ms)}`)),
        h("td", { class: "num strong" }, num(g.count)));
      tr.addEventListener("click", () => navigate("/errors", { open: g.id }));
      return tr;
    }))) : h("p", { class: "muted", style: { padding: "var(--css-space-3) var(--css-space-4)" } }, "No error in this range."));

    const latest = runs.runs[0];
    if (!latest) gate.replaceChildren(h("p", { class: "muted" }, "No eval run yet. Run make eval-smoke to score the chain."));
    else {
      const split = latest.cases.holdout ? "holdout" : "dev";
      const g = latest.gates[split] ?? { pass: 0, fail: 0, no_data: 0 };
      gate.replaceChildren(h("div", { class: "stack" },
        h("div", { class: "row between" }, h("a", { href: href(`/evals/run/${encodeURIComponent(latest.id)}`), class: "strong" }, latest.name), h("span", { class: "muted" }, ago(latest.started_ms))),
        h("div", { class: "row" }, pill(`${g.pass} gates pass`, "ok"), g.fail ? pill(`${g.fail} fail`, "err") : null, g.no_data ? pill(`${g.no_data} no data`, "warn") : null, h("span", { class: "muted" }, `scored on ${split}`)),
        h("table", { class: "t" }, h("tbody", null, Object.entries(latest.headline).slice(0, 5).map(([key, v]) =>
          h("tr", null, h("td", { class: "muted" }, key.replace("/", ": ")), h("td", { class: "num strong nowrap" }, headline(key, v.value)), h("td", { class: "num muted nowrap" }, v.n ? `n ${v.n}` : "")))))));
    }
  };
  void load();

  const reload = debounce(() => void load(), 1500);
  const offTrace = on("trace", (row) => {
    sm.pulse(row);
    feedRows.unshift(row);
    feedRows.splice(20);
    renderFeed();
    reload();
  });
  const offHealth = on("health", (hh) => { health = hh; renderHealth(); });
  const timer = setInterval(() => renderHealth(), 15_000);

  return {
    update(r: Route) { query = r.query; void load(); },
    destroy() { alive = false; offTrace(); offHealth(); clearInterval(timer); },
  };
}
