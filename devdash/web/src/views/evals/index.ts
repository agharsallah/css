/** Evals: every scored run in one list (the orchestrator quality gate, the dialect suite, judge calibrations,
 * guardrails-eval and knowledge-api retrieval), the trend of each headline metric across runs, and a picker to
 * compare two runs. Holdout numbers are aggregates only. */

import { legend, timeChart } from "../../components/charts.ts";
import { icon } from "../../components/icons.ts";
import { pill } from "../../components/pill.ts";
import { get, type RunSummary, type TrendSeries } from "../../lib/api.ts";
import { h } from "../../lib/dom.ts";
import { headline, metric, ms, num, time } from "../../lib/format.ts";
import { navigate, setQuery, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";
import { on } from "../../lib/sse.ts";

export const KINDS: [string, string][] = [["", "All runs"], ["eval", "Quality gate"], ["dialects", "Dialect suite"], ["calibration", "Judge calibration"], ["guard", "guardrails-eval"], ["knowledge", "Retrieval"]];
const KIND_LABEL: Record<string, string> = Object.fromEntries(KINDS.filter(([k]) => k));
const COLORS = ["var(--c2)", "var(--c4)", "var(--c1)", "var(--c6)", "var(--c3)", "var(--c5)"];

export function gateSummary(r: RunSummary): HTMLElement | null {
  const split = r.cases.holdout ? "holdout" : "dev";
  const g = r.gates[split];
  if (!g) return r.passed !== undefined ? pill(r.passed ? "passed" : "failed", r.passed ? "ok" : "err") : null;
  return h("span", { class: "row", style: { gap: "4px", flexWrap: "nowrap" } }, pill(`${g.pass} pass`, "ok"), g.fail ? pill(`${g.fail} fail`, "err") : null, g.no_data ? pill(`${g.no_data} no data`, "warn") : null);
}

function headlineCells(r: RunSummary): HTMLElement {
  return h("span", { class: "row", style: { gap: "var(--css-space-3)", flexWrap: "nowrap" } }, Object.entries(r.headline).slice(0, 3).map(([k, v]) =>
    h("span", { class: "stack", style: { gap: "0", minWidth: "0" }, title: `${k}${v.n ? `, n ${v.n}` : ""}${v.split ? `, ${v.split}` : ""}` },
      h("b", { class: "nowrap" }, headline(k, v.value)), h("span", { class: "muted ellipsis", style: { maxWidth: "9rem", fontSize: "0.75rem" } }, (k.split("/").pop() ?? k).replace(/ \(lower is better\)$/, "")))));
}

function trendPanel(se: TrendSeries): HTMLElement {
  const keys = Object.keys(se.points).filter((k) => (se.points[k] ?? []).length);
  const times = [...new Set(keys.flatMap((k) => (se.points[k] ?? []).map((p) => p.t)))].sort((a, b) => a - b);
  const series = keys.map((k, i) => {
    const by = new Map((se.points[k] ?? []).map((p) => [p.t, p.value]));
    return { name: k, color: COLORS[i % COLORS.length] ?? "var(--c2)", values: times.map((t) => by.get(t) ?? null), dashed: k === "holdout" };
  });
  const last = series[0]?.values.filter((v) => v !== null).pop() ?? null;
  return h("section", { class: "panel" },
    h("header", null, h("h3", { class: "ellipsis", title: se.label }, se.label), h("span", { class: "hint" }, last !== null ? (se.unit === "ms" ? ms(last) : se.label.includes("mean") ? last.toFixed(2) : metric(last, "rate")) : "")),
    h("div", { class: "body" }, times.length ? [
      timeChart({ times, series, height: 110, sparse: true, label: se.label, format: (v) => (se.unit === "ms" ? ms(v) : se.label.includes("mean") ? v.toFixed(1) : `${Math.round(v * 100)}%`) }),
      h("div", { class: "row between" }, legend(series), h("span", { class: "muted" }, se.lower_better ? "lower is better" : "higher is better")),
    ] : h("p", { class: "muted" }, "Not measured yet.")));
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("padded");
  setTitle("Evals");
  let query = route.query;
  let runs: RunSummary[] = [];
  let trends: TrendSeries[] = [];
  const picked: string[] = (query.get("pick") ?? "").split(",").filter(Boolean);
  const head = h("div", { class: "row between" });
  const list = h("section", { class: "panel" });
  const trendGrid = h("div", { class: "grid g3" });
  root.append(h("div", { class: "stack" }, head, list, h("div", { class: "row between" }, h("h2", null, "Trends across runs"), h("span", { class: "muted" }, "one point per run; dev solid, holdout dashed")), trendGrid));

  const compareBtn = h("button", { class: "btn primary", type: "button", "data-compare": "true" }, icon("compare"), "Compare");
  compareBtn.addEventListener("click", () => {
    const [x, y] = picked.map((id) => runs.find((r) => r.id === id)).filter((r): r is RunSummary => !!r).sort((a, b) => (a.started_ms ?? 0) - (b.started_ms ?? 0));
    if (x && y) navigate("/evals/compare", { a: x.id, b: y.id });
  });

  const render = () => {
    const kind = query.get("kind") ?? "";
    const shown = runs.filter((r) => !kind || r.kind === kind || r.provider === kind);
    compareBtn.disabled = picked.length !== 2;
    head.replaceChildren(
      h("div", { class: "seg", role: "group", "aria-label": "Kind of run" }, KINDS.map(([k, l]) => h("button", { type: "button", "aria-pressed": k === kind ? "true" : "false", onclick: () => setQuery({ kind: k || null }) }, l, h("span", { class: "muted" }, ` ${runs.filter((r) => !k || r.kind === k || r.provider === k).length}`)))),
      h("div", { class: "row" }, h("span", { class: "muted" }, picked.length === 2 ? "two runs picked" : `pick two runs to compare (${picked.length} of 2)`), compareBtn));
    list.replaceChildren(shown.length ? h("div", { class: "t-scroll" }, h("table", { class: "t" },
      h("thead", null, h("tr", null, h("th", null, h("span", { class: "sr-only" }, "Compare")), h("th", null, "Started"), h("th", null, "Run"), h("th", null, "Kind"), h("th", null, "Headline"), h("th", null, "Gates"), h("th", { class: "num" }, "Cases"), h("th", null, "Commit"), h("th", { class: "num" }, "Duration"))),
      h("tbody", null, shown.map((r) => {
        const cb = h("input", { type: "checkbox", checked: picked.includes(r.id), "aria-label": `Pick ${r.name} to compare`, "data-pick": r.id });
        cb.addEventListener("click", (e) => e.stopPropagation());
        cb.addEventListener("change", () => {
          const i = picked.indexOf(r.id);
          if (i >= 0) picked.splice(i, 1);
          else { picked.push(r.id); if (picked.length > 2) picked.shift(); }
          render();
        });
        const cases = Object.entries(r.cases).filter(([, v]) => v !== null && v !== undefined && v !== 0);
        const tr = h("tr", { class: "link", tabindex: "0", "data-run": r.id, "data-kind": r.kind },
          h("td", null, cb),
          h("td", { class: "nowrap muted" }, time(r.started_ms)),
          h("td", null, h("div", { class: "strong nowrap" }, r.name), r.strict_failures ? h("div", { class: "muted nowrap", style: { fontSize: "0.75rem" } }, `${r.strict_failures} strict failures`) : null),
          h("td", null, pill(KIND_LABEL[r.kind] ?? r.kind, "mute")),
          h("td", null, headlineCells(r)),
          h("td", null, gateSummary(r)),
          h("td", { class: "num nowrap", title: cases.map(([k, v]) => `${k} ${v}`).join(", ") }, cases.map(([k, v]) => `${num(v)} ${k}`).join(", ") || "–"),
          h("td", { class: "mono muted" }, r.commit?.slice(0, 7) ?? "–"),
          h("td", { class: "num muted nowrap" }, r.duration_s ? ms(r.duration_s * 1000) : "–"));
        const open = () => navigate(`/evals/run/${encodeURIComponent(r.id)}`);
        tr.addEventListener("click", open);
        tr.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
        return tr;
      })))) : h("div", { class: "empty-state" }, h("h3", null, "No run of this kind"), h("p", null, "make eval-smoke writes one to orchestrator/eval_runs/.")));
    const wanted = kind === "guard" ? ["guard"] : kind === "knowledge" ? ["knowledge"] : kind === "" || kind === "eval" ? ["eval", ...(kind ? [] : ["guard", "knowledge"])] : [];
    const shownTrends = trends.filter((t) => wanted.includes(t.provider));
    trendGrid.replaceChildren(...(shownTrends.length ? shownTrends.map(trendPanel) : [h("p", { class: "muted" }, "No trend for this kind of run.")]));
  };

  const load = async () => {
    const [r, t] = await Promise.all([
      get<{ runs: RunSummary[] }>("/evals/runs").catch(() => ({ runs: [] })),
      get<{ series: TrendSeries[] }>("/evals/trends").catch(() => ({ series: [] })),
    ]);
    runs = r.runs;
    trends = t.series;
    render();
  };
  void load();
  const off = on("eval", () => void load());
  return {
    update(r: Route) { query = r.query; render(); },
    destroy() { off(); },
  };
}

