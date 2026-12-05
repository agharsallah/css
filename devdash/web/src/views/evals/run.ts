/** One eval run. The quality gate: gates per split, every layer's metrics dev against holdout with the gap, results
 * by case type, latency per step, and the failures grouped by cause (dev in full with links to their traces, holdout
 * as ids only). Also the dialect suite, a judge calibration, a guardrails-eval run and a retrieval run. */

import { json } from "../../components/drawer.ts";
import { icon } from "../../components/icons.ts";
import { pill } from "../../components/pill.ts";
import { ApiError, get, type Metric, type RunDetail } from "../../lib/api.ts";
import { h, type Child } from "../../lib/dom.ts";
import { dateTime, metric, ms, num, pct, shortId } from "../../lib/format.ts";
import { href, navigate, type Route } from "../../lib/router.ts";
import { setTitle } from "../../lib/shell.ts";
import { gateSummary } from "./index.ts";

type Row = Record<string, unknown>;

function panel(title: string, hint: Child, body: Child, opts: { flush?: boolean; id?: string } = {}): HTMLElement {
  return h("section", { class: "panel", id: opts.id }, h("header", null, h("h2", null, title), hint ? h("span", { class: "hint" }, hint) : null), h("div", { class: `body${opts.flush ? " flush" : ""}` }, body));
}

/** A metric cell: the rate or mean, and passed/total underneath. */
export function metricCell(m: Metric | null | undefined, unit?: string): Child {
  if (!m) return h("span", { class: "muted" }, "–");
  const value = m.mean !== undefined && m.mean !== null ? m.mean : m.rate;
  const main = unit === "ms" ? ms(value) : m.mean !== undefined && m.mean !== null ? m.mean.toFixed(2) : pct(m.rate ?? null);
  const sub = m.total !== undefined ? `${num(m.passed ?? 0)} of ${num(m.total)}` : m.cases !== undefined ? `n ${num(m.cases)}` : "";
  return [h("span", { class: "strong" }, main), sub ? h("span", { class: "muted" }, ` ${sub}`) : null];
}

function traceLink(id: unknown): Child {
  return typeof id === "string" && id ? h("a", { class: "mono", href: href(`/traces/${encodeURIComponent(id)}`) }, shortId(id, 12)) : h("span", { class: "muted" }, "–");
}

function cell(v: unknown): Child {
  if (v === null || v === undefined || v === "") return h("span", { class: "muted" }, "–");
  if (Array.isArray(v)) return v.map(String).join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  if (typeof v === "number") return Number.isInteger(v) ? num(v) : v.toFixed(3);
  return String(v);
}

/** A table of plain rows; trace ids become links. */
function rowsTable(rows: Row[], cols?: string[], limit = 200): HTMLElement {
  if (!rows.length) return h("p", { class: "muted", style: { padding: "var(--css-space-3)" } }, "None.");
  const keys = cols ?? [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return h("div", { class: "t-scroll" }, h("table", { class: "t" },
    h("thead", null, h("tr", null, keys.map((k) => h("th", null, k.replace(/_/g, " "))))),
    h("tbody", null, rows.slice(0, limit).map((r) => h("tr", null, keys.map((k) => h("td", null, k.includes("trace_id") ? traceLink(r[k]) : cell(r[k])))))),
    rows.length > limit ? h("tfoot", null, h("tr", null, h("td", { colspan: keys.length, class: "muted" }, `${rows.length - limit} more not shown`))) : null));
}

function holdoutIds(rows: Row[], label: string): HTMLElement {
  return h("div", { class: "stack" },
    h("p", { class: "muted" }, `${rows.length} ${label}. Holdout: case ids only, never their content (no-overfitting rule).`),
    rows.length ? h("div", { class: "row", style: { gap: "4px" } }, rows.slice(0, 300).map((r) => h("code", { title: r.turn !== undefined ? `turn ${r.turn}` : undefined }, `${String(r.id ?? "?")}${r.turn !== undefined && r.turn !== null ? `#${r.turn}` : ""}`))) : null);
}

function evalRun(d: RunDetail): HTMLElement {
  const run = d.run ?? {};
  const splits = (["dev", "holdout"] as const).filter((s) => d.cases[s]);
  const gateRows = d.gate_rows ?? {};
  const failing = Object.entries(gateRows).flatMap(([split, rows]) => rows.filter((g) => String(g.status).toLowerCase().startsWith("fail")).map((g) => ({ split, ...g })));
  const f = d.failures;
  const notRun = (run.not_run ?? (d as unknown as { not_run?: Row }).not_run ?? {}) as Row;
  const compare = d.compare as (Row & { before?: string }) | null | undefined;

  const layerTable = h("table", { class: "t" },
    h("thead", null, h("tr", null, h("th", null, "Metric"), h("th", null, "Dev"), h("th", null, "Holdout"), h("th", { class: "num" }, "Gap"))),
    h("tbody", null, (d.layers ?? []).flatMap((layer) => [
      h("tr", { class: "group" }, h("td", { colspan: 4 }, layer.label)),
      ...layer.metrics.map((m) => {
        const dv = m.dev?.mean ?? m.dev?.rate ?? null;
        const hv = m.holdout?.mean ?? m.holdout?.rate ?? null;
        const gap = dv !== null && hv !== null && dv !== undefined && hv !== undefined ? dv - hv : null;
        return h("tr", null, h("td", null, m.metric, m.direction < 0 ? h("span", { class: "muted" }, " (lower is better)") : null),
          h("td", null, metricCell(m.dev)), h("td", null, metricCell(m.holdout)),
          h("td", { class: "num", style: { color: gap !== null && Math.abs(gap) > 0.1 ? "var(--warn)" : undefined } }, gap === null ? "–" : `${gap > 0 ? "+" : ""}${(gap * (m.dev?.mean !== undefined && m.dev?.mean !== null ? 1 : 100)).toFixed(1)}${m.dev?.mean !== undefined && m.dev?.mean !== null ? "" : " pt"}`));
      }),
    ])));

  const byType = Object.entries(d.by_type ?? {}).filter(([, v]) => Object.keys(v.dev).length || Object.keys(v.holdout).length);
  const latency = d.latency ?? { dev: {}, holdout: {} };
  const latKeys = [...new Set([...Object.keys(latency.dev), ...Object.keys(latency.holdout)])];

  return h("div", { class: "stack" },
    h("dl", { class: "facts" },
      ...[["Started", dateTime(d.started_ms)], ["Commit", d.commit ?? "–"], ["Split", String(run.split ?? d.split ?? "–")], ["Cases", splits.map((s) => `${d.cases[s]} ${s}`).join(", ")],
        ["Duration", d.duration_s ? ms(d.duration_s * 1000) : "–"], ["Apertus calls", num(d.apertus_calls ?? null)], ["Sample per type", String(run.sample_per_type ?? (run.full ? "full" : "–"))],
        ["Concurrency", String(run.concurrency ?? "–")], ["Stopped early", run.stopped ? String(run.stopped) : "no"], ["Chain failures", String(run.chain_failures ?? 0)]]
        .map(([k, v]) => h("div", null, h("dt", null, k), h("dd", null, v)))),
    failing.length || d.strict_failures ? h("div", { class: "callout", "data-tone": "err" }, h("strong", null, `${failing.length} gates fail`), (d.strict_failures_list ?? []).length ? `, ${(d.strict_failures_list ?? []).length} strict failures (make the run exit non-zero)` : "", ": ",
      failing.slice(0, 8).map((g, i) => [i ? ", " : "", h("code", null, `${g.layer} ${g.metric}`), h("span", { class: "muted" }, ` ${g.split}`)])) : h("div", { class: "callout" }, "Every gate with data passes."),
    compare && compare.before ? h("div", { class: "callout" }, "This run saved a comparison with ", h("code", null, compare.before), ". ", h("a", { href: href("/evals/compare", { a: `${d.provider}:${compare.before}`, b: d.id }) }, "Open the comparison")) : null,
    h("div", { class: "grid g2" },
      ...Object.entries(gateRows).map(([split, rows]) => panel(`Gates on ${split}`, `${rows.filter((g) => g.status === "pass").length} of ${rows.length} pass`, h("table", { class: "t" },
        h("tbody", null, rows.map((g) => h("tr", null, h("td", null, h("span", { class: "muted" }, `${g.layer} `), g.metric), h("td", { class: "muted" }, g.rule), h("td", null, pill(g.status)))))), { flush: true }))),
    panel("Every layer, dev against holdout", "the gap shows overfitting to dev", layerTable, { flush: true }),
    (d.gap ?? []).length ? panel("Gap gates", null, rowsTable(d.gap as unknown as Row[], ["layer", "metric", "dev", "holdout", "gap", "status"]), { flush: true }) : null,
    byType.length ? h("div", { class: "grid g2" }, byType.map(([name, v]) => {
      const types = [...new Set([...Object.keys(v.dev), ...Object.keys(v.holdout)])].sort();
      return panel(name === "label" ? "Answer label by case type" : "guardrails route by case type", null, h("table", { class: "t" },
        h("thead", null, h("tr", null, h("th", null, "Type"), h("th", null, "Dev"), h("th", null, "Holdout"))),
        h("tbody", null, types.map((t) => h("tr", null, h("td", null, t), h("td", null, metricCell(v.dev[t])), h("td", null, metricCell(v.holdout[t])))))), { flush: true });
    })) : null,
    latKeys.length ? panel("Latency per step", "p50 and p95 during the run", h("table", { class: "t" },
      h("thead", null, h("tr", null, h("th", null, "Step"), h("th", { class: "num" }, "Dev p50"), h("th", { class: "num" }, "Dev p95"), h("th", { class: "num" }, "Holdout p50"), h("th", { class: "num" }, "Holdout p95"))),
      h("tbody", null, latKeys.map((k) => h("tr", null, h("td", null, k), h("td", { class: "num" }, ms(latency.dev[k]?.p50 ?? null)), h("td", { class: "num strong" }, ms(latency.dev[k]?.p95 ?? null)), h("td", { class: "num" }, ms(latency.holdout[k]?.p50 ?? null)), h("td", { class: "num strong" }, ms(latency.holdout[k]?.p95 ?? null)))))), { flush: true }) : null,
    f ? panel("Dev failures by cause", `${f.dev_total} failing turns`, f.dev_groups.length ? h("div", { class: "stack", style: { padding: "var(--css-space-3)" } }, f.dev_groups.map((g, i) =>
      h("details", { open: i === 0 ? true : null, "data-cause": g.cause }, h("summary", { class: "row" }, h("span", { class: "strong" }, g.cause), pill(String(g.count), "err")),
        rowsTable(g.rows, ["id", "turn", "type", "lang", "expected", "got", "verdict", "failed", "trace_id"])))) : h("p", { class: "muted", style: { padding: "var(--css-space-3)" } }, "No dev failure."), { flush: true }) : null,
    f ? panel("Holdout failures", "ids only", holdoutIds(f.holdout, "failing holdout turns")) : null,
    f && (f.robustness_dev.length || f.robustness_holdout.length) ? panel("Robustness flips", "the same question reworded or with noise", h("div", { class: "stack" }, rowsTable(f.robustness_dev, ["id", "variant", "noise", "expected", "main_label", "label", "flip", "trace_id", "main_trace_id"]), holdoutIds(f.robustness_holdout, "holdout flips")), { flush: true }) : null,
    f && (f.speech_in_dev.length || f.speech_in_holdout.length || f.speech_out_dev.length || f.speech_out_holdout.length) ? panel("Voice failures", "Speech-in clips and Speech-out round trips", h("div", { class: "stack" },
      rowsTable(f.speech_in_dev), holdoutIds(f.speech_in_holdout, "holdout Speech-in failures"), rowsTable(f.speech_out_dev), holdoutIds(f.speech_out_holdout, "holdout Speech-out failures")), { flush: true }) : null,
    Object.keys(notRun).length ? panel("Not run", "layers skipped and why", json(notRun, { open: 2 })) : null,
    panel("Run settings", "run.json (safe fields)", json(run, { open: 1 })));
}

function dialectsRun(d: RunDetail): HTMLElement {
  const varieties = Object.entries(d.by_variety ?? {});
  const cols = [...new Set(varieties.flatMap(([, v]) => Object.keys(v)))];
  const judge = d.judge;
  return h("div", { class: "stack" },
    h("div", { class: "kpis" },
      Object.entries(d.consistency ?? {}).map(([k, m]) => h("div", { class: "kpi" }, h("span", { class: "k" }, k), h("span", { class: "v" }, pct(m?.rate ?? null)), h("span", { class: "d" }, m?.total !== undefined ? `${m.passed} of ${m.total}` : ""))),
      judge ? h("div", { class: "kpi", "data-tone": judge.passed === false ? "err" : null }, h("span", { class: "k" }, "Judge mean"), h("span", { class: "v" }, judge.mean?.toFixed(2) ?? "–"), h("span", { class: "d" }, `n ${judge.n ?? "–"}${judge.gate ? `, gate ${judge.gate}` : ""}`)) : null,
      h("div", { class: "kpi" }, h("span", { class: "k" }, "Misses"), h("span", { class: "v" }, String((d.miss_rows ?? []).length)))),
    panel("By variety", "one row per dialect or language", varieties.length ? h("div", { class: "t-scroll" }, h("table", { class: "t" },
      h("thead", null, h("tr", null, h("th", null, "Variety"), cols.map((c) => h("th", null, c)))),
      h("tbody", null, varieties.map(([name, v]) => h("tr", null, h("td", { class: "strong" }, name), cols.map((c) => {
        const m = v[c];
        return h("td", null, typeof m === "object" && m ? metricCell(m) : cell(m));
      })))))) : h("p", { class: "muted" }, "No variety scored."), { flush: true }),
    panel("Misses", "what the suite caught, by question key", rowsTable(d.miss_rows ?? [], ["level", "key", "failed", "stage", "label", "expected_label", "verdict", "amounts", "expected_amounts", "trace_id"]), { flush: true }),
    judge && judge.low.length ? panel("Lowest judge scores", null, rowsTable(judge.low, ["key", "score", "reason", "trace_id"]), { flush: true }) : null,
    h("div", { class: "grid g2" },
      panel("Audio", "Speech-in clips", Object.keys(d.audio ?? {}).length ? json(d.audio, { open: 2 }) : h("p", { class: "muted" }, "Not run.")),
      panel("Speech-out", "round trips", Object.keys(d.speech_out ?? {}).length ? json(d.speech_out, { open: 2 }) : h("p", { class: "muted" }, "Not run."))),
    panel("Run", "report.json meta", json(d.meta ?? {}, { open: 1 })));
}

function calibrationRun(d: RunDetail): HTMLElement {
  const c = d.calibration ?? {};
  return h("div", { class: "stack" },
    h("div", { class: "callout", "data-tone": c.passed ? null : "err" }, c.passed ? "The judge agrees with the reference scores: its verdicts can gate a run." : "The judge did not match the reference scores: do not trust its gate until it does."),
    h("dl", { class: "facts" }, Object.entries(c).filter(([k]) => k !== "distribution").map(([k, v]) => h("div", null, h("dt", null, k.replace(/_/g, " ")), h("dd", null, cell(v))))),
    c.distribution ? panel("Score distribution", null, json(c.distribution, { open: 1 })) : null,
    panel("Scores", "per reference answer", rowsTable(d.scores ?? [], ["id", "turn", "score", "reason"]), { flush: true }));
}

function guardRun(d: RunDetail): HTMLElement {
  return h("div", { class: "stack" },
    panel("Metrics", "guardrails-eval runs/index.json", h("table", { class: "t" }, h("tbody", null, (d.metrics ?? []).map((m) => h("tr", null,
      h("td", null, m.label, m.direction < 0 ? h("span", { class: "muted" }, " (lower is better)") : null), h("td", { class: "num strong" }, m.value === null ? "–" : m.unit === "ms" ? ms(m.value) : m.unit === "count" ? num(m.value) : metric(m.value, "rate")))))), { flush: true }),
    panel("Entry", null, json(d.entry ?? {}, { open: 1 })));
}

function knowledgeRun(d: RunDetail & { coverage?: Row; case_rows?: Row[] }): HTMLElement {
  const rows: HTMLElement[] = [];
  for (const [split, variants] of Object.entries(d.summary ?? {})) {
    for (const [variant, m] of Object.entries(variants)) {
      rows.push(h("tr", null, h("td", null, split), h("td", { class: "strong" }, variant), ...["n", "hit@1", "hit@5", "mrr@5", "domain_precision", "p50_ms", "p95_ms"].map((k) => h("td", { class: "num" }, k.endsWith("_ms") ? ms(m[k] ?? null) : k === "n" ? num(m[k] ?? null) : m[k] !== undefined ? (m[k] as number).toFixed(3) : "–"))));
    }
  }
  return h("div", { class: "stack" },
    panel("Retrieval summary", "knowledge-api eval/results", h("div", { class: "t-scroll" }, h("table", { class: "t" },
      h("thead", null, h("tr", null, ["Split", "Variant", "n", "hit@1", "hit@5", "MRR@5", "domain precision", "p50", "p95"].map((c, i) => h("th", { class: i > 1 ? "num" : "" }, c)))), h("tbody", null, rows))), { flush: true }),
    d.coverage ? panel("Corpus coverage", null, json(d.coverage, { open: 1 })) : null,
    panel("Cases", "first hit rank per case (ids only)", rowsTable(d.case_rows ?? [], ["variant", "id", "type", "split", "lang", "covered", "first_hit", "took_ms"]), { flush: true }));
}

export function mount(root: HTMLElement, route: Route) {
  const id = route.params.id ?? "";
  setTitle(id.split(":").slice(1).join(":") || id, h("a", { href: href("/evals") }, "Evals"));
  root.append(h("div", { class: "skeleton", style: { height: "12rem" } }));
  let alive = true;
  get<RunDetail>(`/evals/runs/${encodeURIComponent(id)}`).then((d) => {
    if (!alive) return;
    const cmp = h("button", { class: "btn", type: "button" }, icon("compare"), "Compare with the previous run");
    cmp.addEventListener("click", async () => {
      const { runs } = await get<{ runs: RunDetail[] }>("/evals/runs", { kind: d.kind });
      const older = runs.filter((r) => r.provider === d.provider && (r.started_ms ?? 0) < (d.started_ms ?? 0))[0];
      if (older) navigate("/evals/compare", { a: older.id, b: d.id });
      else cmp.replaceChildren("No earlier run of this kind");
    });
    const body = d.kind === "eval" ? evalRun(d) : d.kind === "dialects" ? dialectsRun(d) : d.kind === "calibration" ? calibrationRun(d) : d.kind === "guard" ? guardRun(d) : d.kind === "knowledge" ? knowledgeRun(d) : json(d, { open: 2 });
    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "row between" }, h("div", { class: "row" }, h("h2", null, d.name), pill(d.kind, "mute"), gateSummary(d)), h("div", { class: "head-actions" }, cmp)),
      body));
  }).catch((e: unknown) => {
    root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, e instanceof ApiError && e.status === 404 ? "Unknown run" : "Could not load the run"), h("a", { class: "btn", href: href("/evals") }, "Back to evals")));
  });
  return { destroy() { alive = false; } };
}
