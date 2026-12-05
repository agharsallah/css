/** Compare two runs: every metric of either run side by side with the change, worse ones first, and (for the quality
 * gate) the turns that passed before and fail now. Holdout turns are ids only. */

import { icon } from "../../components/icons.ts";
import { pill } from "../../components/pill.ts";
import { get, type Compare, type CompareRow, type RunSummary } from "../../lib/api.ts";
import { h, type Child } from "../../lib/dom.ts";
import { dateTime, metric, num, shortId, signed } from "../../lib/format.ts";
import { href, setQuery, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";

type Row = Record<string, unknown>;

function value(v: number | null, unit: string): string {
  if (unit === "count") return num(v);
  return metric(v, unit);
}

function traceLink(id: unknown): Child {
  return typeof id === "string" && id ? h("a", { class: "mono", href: href(`/traces/${encodeURIComponent(id)}`) }, shortId(id, 12)) : h("span", { class: "muted" }, "–");
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("padded");
  setTitle("Compare runs", h("a", { href: href("/evals") }, "Evals"));
  let query = route.query;
  let runs: RunSummary[] = [];
  let alive = true;

  const render = async () => {
    if (!runs.length) runs = (await get<{ runs: RunSummary[] }>("/evals/runs").catch(() => ({ runs: [] }))).runs;
    let a = query.get("a");
    let b = query.get("b");
    if (!a || !b) {
      const evals = runs.filter((r) => r.kind === "eval");
      if (evals.length < 2) {
        root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "Two runs are needed"), h("p", null, "Pick two runs in the Evals list, or score the chain twice.")));
        return;
      }
      b = evals[0]?.id ?? null;
      a = evals[1]?.id ?? null;
      setQuery({ a, b });
      return;
    }
    root.replaceChildren(h("div", { class: "skeleton", style: { height: "12rem" } }));
    const c = await get<Compare>("/evals/compare", { a, b }).catch(() => null);
    if (!alive) return;
    if (!c) {
      root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "Could not compare these runs"), h("a", { class: "btn", href: href("/evals") }, "Back to evals")));
      return;
    }
    const provider = (c.a.provider ?? a.split(":")[0]) as string;
    const options = runs.filter((r) => r.provider === provider);
    const picker = (cur: string, key: "a" | "b", label: string) => {
      const sel = h("select", { class: "input", "aria-label": label, "data-side": key }, options.map((r) => h("option", { value: r.id, selected: r.id === cur }, `${r.name}  (${dateTime(r.started_ms)})`)));
      sel.addEventListener("change", () => setQuery({ [key]: sel.value }));
      return sel;
    };
    const swap = h("button", { class: "btn ghost", type: "button", title: "Swap the two runs" }, icon("compare"), "Swap");
    swap.addEventListener("click", () => setQuery({ a: b, b: a }));
    const show = query.get("show") ?? "changed";
    const filtered = c.metrics.filter((m) => show === "all" || (show === "worse" && m.worse) || (show === "better" && m.better) || (show === "changed" && m.delta !== null && m.delta !== 0));
    const sorted = filtered.slice().sort((x, y) => Number(y.worse) - Number(x.worse) || x.group.localeCompare(y.group));
    const groups = new Map<string, CompareRow[]>();
    for (const m of sorted) groups.set(m.group, [...(groups.get(m.group) ?? []), m]);
    const worseTurns = (c.cases?.worse_turns ?? []) as Row[];
    const devTurns = worseTurns.filter((r) => r.split === "dev");
    const holdTurns = worseTurns.filter((r) => r.split !== "dev");

    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "row between" },
        h("div", { class: "row" }, h("span", { class: "muted" }, "Before"), picker(a, "a", "Earlier run"), swap, h("span", { class: "muted" }, "After"), picker(b, "b", "Later run")),
        h("span", { class: "muted" }, c.source === "compare.json" ? "case diff from the run's compare.json" : "computed by devdash")),
      h("div", { class: "kpis" },
        h("div", { class: "kpi", "data-tone": c.worse ? "err" : null }, h("span", { class: "k" }, "Worse"), h("span", { class: "v", "data-worse": String(c.worse) }, String(c.worse)), h("span", { class: "d" }, "metrics that moved the wrong way")),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Better"), h("span", { class: "v" }, String(c.better))),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Unchanged"), h("span", { class: "v" }, String(c.metrics.length - c.worse - c.better))),
        c.cases ? Object.entries(c.cases.splits).map(([split, s]) => h("div", { class: "kpi", "data-tone": s.worse_cases ? "warn" : null }, h("span", { class: "k" }, `Cases worse on ${split}`), h("span", { class: "v" }, String(s.worse_cases ?? 0)), h("span", { class: "d" }, `of ${s.common ?? 0} in both runs`))) : null),
      h("section", { class: "panel" },
        h("header", null, h("h2", null, "Metrics"), h("div", { class: "seg", role: "group", "aria-label": "Show" }, [["changed", "Changed"], ["worse", "Worse"], ["better", "Better"], ["all", "All"]].map(([v, l]) =>
          h("button", { type: "button", "aria-pressed": v === show ? "true" : "false", onclick: () => setQuery({ show: v === "changed" ? null : v }) }, l)))),
        h("div", { class: "body flush" }, sorted.length ? h("table", { class: "t", "data-compare-table": "true" },
          h("thead", null, h("tr", null, h("th", null, "Metric"), h("th", { class: "num" }, c.a.name ?? "before"), h("th", { class: "num" }, c.b.name ?? "after"), h("th", { class: "num" }, "Change"), h("th", { class: "num" }, "n"))),
          h("tbody", null, [...groups].flatMap(([group, rows]) => [
            h("tr", { class: "group" }, h("td", { colspan: 5 }, group)),
            ...rows.map((m) => h("tr", { "data-worse": m.worse ? "true" : null },
              h("td", null, m.label, m.lower_better ? h("span", { class: "muted" }, " (lower is better)") : null),
              h("td", { class: "num" }, value(m.a, m.unit)), h("td", { class: "num strong" }, value(m.b, m.unit)),
              h("td", { class: `num ${m.worse ? "delta-down" : m.better ? "delta-up" : "muted"}` }, m.worse ? pill(signed(m.delta, m.unit), "err") : m.better ? pill(signed(m.delta, m.unit), "ok") : signed(m.delta, m.unit)),
              h("td", { class: "num muted" }, m.n_a === m.n_b ? num(m.n_b) : `${num(m.n_a)} to ${num(m.n_b)}`))),
          ]))) : h("p", { class: "muted", style: { padding: "var(--css-space-3) var(--css-space-4)" } }, "No metric in this selection."))),
      c.cases ? h("section", { class: "panel" }, h("header", null, h("h2", null, "Dev turns that passed before and fail now"), h("span", { class: "hint" }, `${devTurns.length} checks`)),
        h("div", { class: "body flush" }, devTurns.length ? h("div", { class: "t-scroll" }, h("table", { class: "t" },
          h("thead", null, h("tr", null, ["Case", "Turn", "Check", "Before", "Now", "Trace before", "Trace now"].map((x) => h("th", null, x)))),
          h("tbody", null, devTurns.slice(0, 300).map((r) => h("tr", null, h("td", { class: "mono" }, String(r.id)), h("td", null, String(r.turn ?? "")), h("td", null, String(r.check ?? "")),
            h("td", null, pill(String(r.before ?? "–"))), h("td", null, pill(String(r.now ?? "–"))), h("td", null, traceLink(r.trace_id_before)), h("td", null, traceLink(r.trace_id)))))))
          : h("p", { class: "muted", style: { padding: "var(--css-space-3) var(--css-space-4)" } }, "No dev turn got worse."))) : null,
      c.cases ? h("section", { class: "panel" }, h("header", null, h("h2", null, "Holdout turns that got worse"), h("span", { class: "hint" }, "ids only")),
        h("div", { class: "body" }, holdTurns.length ? h("div", { class: "row", style: { gap: "4px" } }, holdTurns.map((r) => h("code", null, `${String(r.id)}#${String(r.turn ?? "")}`))) : h("p", { class: "muted" }, "None."))) : null,
      h("div", { class: "row" }, h("a", { class: "btn", href: href(`/evals/run/${encodeURIComponent(a)}`) }, "Open the earlier run"), h("a", { class: "btn", href: href(`/evals/run/${encodeURIComponent(b)}`) }, "Open the later run"))));
  };
  void render();
  return {
    update(r: Route) { query = r.query; void render(); },
    destroy() { alive = false; },
  };
}

