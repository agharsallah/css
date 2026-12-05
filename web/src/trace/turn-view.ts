/** One turn: what it was (verdict, label, template, checks, tokens) and its waterfall: every span on one time line,
 * children indented under their parent, with the facts of each span. Text goes in as text nodes only (ui/dom.ts):
 * the masked user text is shown, never interpreted. */

import type { TraceRecord } from "../api/types";
import { h } from "../ui/dom";
import { spanFacts, summarize, waterfall, type Fact, type Row } from "./model";
import { count, dateTime, factLabel, ms, text } from "./text";

const TICKS = [0, 0.5, 1];

/** "answer.tool.search_knowledge" may wrap after each dot, never inside a word. */
const spanName = (name: string): (Node | string)[] =>
  name.split(".").flatMap((part, i) => (i ? [".", h("wbr"), part] : [part]));

/** Primary facts are shown in the row; the rest (counts, flags) behind a disclosure. */
const PRIMARY = new Set<Fact["key"]>(["error", "model", "tokens", "tool_calls", "verdict", "checks", "template",
                                      "fail_reason", "pages", "text"]);

export function turnView(record: TraceRecord): HTMLElement {
  const title = h("h2", { class: "trace-turn__title", id: "turn-title", tabindex: "-1" }, text.title);
  return h("section", { class: "trace-turn", "aria-labelledby": "turn-title", "data-trace-id": record.trace_id },
    h("header", { class: "trace-turn__header" },
      title,
      h("span", { class: `css-badge ${record.ok ? "css-badge--success" : "css-badge--error"}`, "data-turn-ok": String(record.ok) },
        record.ok ? text.turnOk : text.turnFailed),
      h("p", { class: "trace-turn__id" }, `${text.traceId} `, h("code", {}, record.trace_id))),
    summaryList(record),
    waterfallView(record));
}

function summaryList(record: TraceRecord): HTMLElement {
  const s = summarize(record);
  const input = record.input;
  const str = (v: unknown) => (typeof v === "string" && v ? v : null);
  const item = (key: string, label: string, value: Node | string | null, tone?: string) =>
    value === null ? null : h("div", { class: "trace-summary__item", "data-fact": key, "data-tone": tone },
      h("dt", {}, label), h("dd", {}, value));
  const checks = s.failedChecks === null ? text.checksNotRun
    : s.failedChecks.length ? s.failedChecks.join(", ") : text.checksOk;
  return h("dl", { class: "trace-summary" },
    item("started", text.started, h("time", { datetime: record.started_at }, dateTime(record.started_at))),
    item("total", text.total, ms(record.total_ms)),
    item("phase", text.phase, record.phase),
    item("input_mode", text.inputMode, str(input.input_mode)),
    item("locale", text.locale, str(input.locale)),
    // voice turns: which voice spoke and why ("detected (text, 0.86): …", "picked by you: …")
    item("voice", text.voice, str((record.result.voice as { reason?: unknown } | undefined)?.reason)),
    item("verdict", text.verdict, s.verdict, s.verdict === "PASS" ? "ok" : s.verdict ? "warning" : undefined),
    item("label", text.label, s.label),
    item("behaviour", text.behaviour, s.behaviour),
    item("template", text.template, s.template ?? text.noTemplate),
    item("checks", text.checks, checks, s.failedChecks?.length ? "error" : s.failedChecks ? "ok" : undefined),
    item("tokens", text.tokens, count(s.tokens)),
    item("model_calls", text.modelCalls, count(s.modelCalls)),
    item("apertus_calls", text.apertusCalls, count(s.apertusCalls)),
    s.fallback === null ? null : item("fallback", text.fallback, s.fallback ? text.yes : text.no),
    s.failures.length ? item("failures", text.failures, s.failures.join(", "), "error") : null);
}

function waterfallView(record: TraceRecord): HTMLElement {
  const { rows, total } = waterfall(record);
  const axis = h("div", { class: "waterfall__axis", "aria-hidden": "true" },
    ...TICKS.map((f) => {
      const tick = h("span", { class: "waterfall__tick" }, ms(Math.round(total * f)));
      tick.style.setProperty("--at", `${f * 100}%`);
      return tick;
    }));
  return h("section", { class: "waterfall", "aria-label": text.waterfall },
    h("div", { class: "waterfall__head", "aria-hidden": "true" },
      h("span", {}, text.step), axis, h("span", { class: "waterfall__num" }, text.duration),
      h("span", {}, text.status)),
    h("ol", { class: "waterfall__rows" }, ...rows.map((r) => rowView(r, total))));
}

function rowView(row: Row, total: number): HTMLElement {
  const { span } = row;
  const facts = spanFacts(span);
  const primary = facts.filter((f) => PRIMARY.has(f.key));
  const rest = facts.filter((f) => !PRIMARY.has(f.key));
  const failed = !span.ok;

  const bar = h("span", { class: "waterfall__bar", "data-ok": String(span.ok) });
  bar.style.setProperty("--bar-start", `${(row.start / total) * 100}%`);
  bar.style.setProperty("--bar-width", `${(Math.max(0, span.ms) / total) * 100}%`);

  const li = h("li", { class: "waterfall__row", "data-span": span.name, "data-depth": String(row.depth),
                       "data-ok": String(span.ok), "data-ms": String(span.ms) },
    h("div", { class: "waterfall__line" },
      h("span", { class: "waterfall__name" }, h("code", {}, ...spanName(span.name))),
      h("span", { class: "waterfall__track", title: `${ms(row.start)} → ${ms(row.end)}` }, bar),
      h("span", { class: "waterfall__num" }, ms(span.ms)),
      h("span", { class: `css-badge ${failed ? "css-badge--error" : "css-badge--success"} waterfall__status` },
        failed ? `${text.failed}: ${span.error ?? "?"}` : text.ok)),
    primary.length ? factList(primary) : null);
  li.style.setProperty("--depth", String(row.depth));  // indentation of the name and the facts
  if (rest.length) {
    li.append(h("details", { class: "waterfall__more" },
      h("summary", {}, `${text.spanDetails} (${rest.length})`), factList(rest)));
  }
  return li;
}

const factList = (facts: Fact[]): HTMLElement => h("dl", { class: "span-facts" }, ...facts.map(factItem));

function factItem(f: Fact): HTMLElement {
  const label = f.key === "other" ? f.name ?? "" : factLabel[f.key];
  let value: Node | string = f.value;
  if (f.key === "text") value = h("q", { class: "span-facts__text" }, f.value);
  else if (f.key === "checks" && !f.list?.length) value = text.checksOk;
  else if (f.list?.length) {
    const ids = f.key === "pages" || f.key === "tools" || f.key === "checks";
    value = h("span", {}, f.key === "pages" || f.key === "tool_calls" ? `${f.value}: ` : "",
      ids ? h("span", { class: "span-facts__ids" }, ...f.list.map((id) => h("code", {}, id)))
          : f.list.join(", "));
  }
  return h("div", { class: "span-facts__item", "data-fact": f.key, "data-tone": f.tone }, h("dt", {}, label),
    h("dd", {}, value));
}
