/** The audit view's model: a trace record -> the rows of its waterfall and the facts worth reading. Pure: no DOM.
 *
 * Time line. Top-level spans (privacy, guardrails, answer, speech_in, tts) start `start_ms` after the start of the
 * trace. answer-engine's steps start `start_ms` after the start of their top-level ancestor: `answer.understand`
 * and `answer.compose` after `answer`, and so does a tool call (`answer.tool.*`), although its parent is
 * `answer.compose` (answer-engine measures every step on one clock: orchestrator/src/orchestrator/trace.py).
 *
 * Order. Top-level spans by start; each span's children right under it, by start, indented one level deeper.
 */

import type { TokenUsage, TraceRecord, TraceSpan } from "../api/types";

export interface Row {
  span: TraceSpan;
  depth: number;
  /** ms from the start of the trace */
  start: number;
  end: number;
}

export interface Waterfall {
  rows: Row[];
  /** the length of the time line: the trace's total, or the end of its last span if that is later */
  total: number;
}

interface Node {
  span: TraceSpan;
  index: number;
  children: Node[];
  root: Node | null;
  start: number;
}

/** The rows of the waterfall, in reading order, with absolute times and depths. */
export function waterfall(record: TraceRecord): Waterfall {
  const nodes: Node[] = record.spans.map((span, index) => ({ span, index, children: [], root: null, start: 0 }));
  const byStart = (a: Node, b: Node) => a.start - b.start || a.index - b.index;

  const tops = nodes.filter((n) => !n.span.parent);
  for (const n of tops) n.start = n.span.start_ms;

  // attach every child to its parent, deepest parents last (a tool call's parent answer.compose is a child itself)
  const children = nodes.filter((n) => n.span.parent);
  const parentOf = new Map<Node, Node | null>();
  for (const child of children) {
    const candidates = nodes.filter((n) => n !== child && n.span.name === child.span.parent);
    parentOf.set(child, pickParent(candidates, child));
  }
  const rootOf = (n: Node, seen = new Set<Node>()): Node => {
    const p = parentOf.get(n);
    if (!p || seen.has(p)) return n;  // a top-level span, an orphan, or a cycle in a damaged record
    seen.add(n);
    return rootOf(p, seen);
  };
  const orphans: Node[] = [];
  for (const child of children) {
    const root = rootOf(child);
    const parent = parentOf.get(child);
    if (!parent || root === child) {  // parent missing: shown at the top level, on the trace's clock
      child.start = child.span.start_ms;
      orphans.push(child);
      continue;
    }
    child.root = root;
    child.start = root.span.start_ms + child.span.start_ms;
    parent.children.push(child);
  }

  const rows: Row[] = [];
  const seen = new Set<Node>();
  const visit = (n: Node, depth: number) => {
    if (seen.has(n)) return;
    seen.add(n);
    rows.push({ span: n.span, depth, start: n.start, end: n.start + Math.max(0, n.span.ms) });
    for (const c of [...n.children].sort(byStart)) visit(c, depth + 1);
  };
  for (const n of [...tops, ...orphans].sort(byStart)) visit(n, 0);
  for (const n of nodes) visit(n, 0);  // spans whose parents point at each other (a damaged record): still shown

  const total = Math.max(record.total_ms, ...rows.map((r) => r.end), 1);
  return { rows, total };
}

/** Of several spans with the parent's name (a repeated step), the last one that started before the child. Before
 * the absolute times are known, the parent's own `start_ms` on the same clock is what can be compared: siblings. */
function pickParent(candidates: Node[], child: Node): Node | null {
  if (candidates.length <= 1) return candidates[0] ?? null;
  const before = candidates.filter((c) => c.span.start_ms <= child.span.start_ms);
  return (before.length ? before : candidates).reduce((a, b) => (b.span.start_ms >= a.span.start_ms ? b : a));
}

// --- facts ------------------------------------------------------------------------------------------------

export type FactKey =
  | "error" | "model" | "tokens" | "tool_calls" | "tools" | "verdict" | "rule" | "checks" | "template" | "fail_reason"
  | "pages" | "text" | "other";

/** One thing to show about a span or a turn. `list`: ids (pages, tool names), shown one by one. */
export interface Fact {
  key: FactKey;
  /** for "other": the detail field's own name */
  name?: string;
  value: string;
  list?: string[];
  tone?: "ok" | "error" | "warning";
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const strings = (v: unknown): string[] | null =>
  Array.isArray(v) ? v.map((x) => (typeof x === "string" ? x : JSON.stringify(x))) : null;

export function usageOf(v: unknown): TokenUsage | null {
  if (!isRecord(v)) return null;
  const pick = (k: keyof TokenUsage) => (typeof v[k] === "number" ? (v[k] as number) : undefined);
  const u: TokenUsage = { prompt_tokens: pick("prompt_tokens"), completion_tokens: pick("completion_tokens"),
                          total_tokens: pick("total_tokens") };
  return Object.values(u).some((n) => n !== undefined) ? u : null;
}

export const totalTokens = (u: TokenUsage): number =>
  u.total_tokens ?? (u.prompt_tokens ?? 0) + (u.completion_tokens ?? 0);

/** "search_knowledge ×2, calculate_cost_share" */
export function countNames(names: string[]): string {
  const counts = new Map<string, number>();
  for (const n of names) counts.set(n, (counts.get(n) ?? 0) + 1);
  return [...counts].map(([n, c]) => (c > 1 ? `${n} ×${c}` : n)).join(", ");
}

/** Detail fields shown by their own fact (or not at all: usage is shown as tokens). */
const OWN = new Set(["usage", "tool_calls", "tools", "verdict", "rule", "failed_checks", "key", "fail_reason", "pages",
                     "text", "error"]);

/** What a span says, most useful first. Masked text only (privacy's `text`, logged only after full masking). */
export function spanFacts(span: TraceSpan): Fact[] {
  const d = span.detail ?? {};
  const facts: Fact[] = [];
  if (!span.ok || span.error) {
    const kind = span.error ?? (typeof d.error === "string" ? d.error : "error");
    facts.push({ key: "error", value: kind, tone: "error" });
  } else if (typeof d.error === "string") {
    facts.push({ key: "error", value: d.error, tone: "warning" });  // e.g. a tool error the model recovered from
  }
  if (span.model) facts.push({ key: "model", value: span.model });
  const usage = usageOf(d.usage);
  if (usage) facts.push({ key: "tokens", value: formatUsage(usage) });
  const calls = strings(d.tool_calls);
  if (calls) facts.push({ key: "tool_calls", value: String(calls.length), list: calls.length ? [countNames(calls)] : [] });
  const tools = strings(d.tools);
  if (tools) facts.push({ key: "tools", value: String(tools.length), list: tools });
  if (typeof d.verdict === "string") {
    facts.push({ key: "verdict", value: d.verdict, tone: d.verdict === "PASS" ? "ok" : "warning" });
  }
  if (typeof d.rule === "string") facts.push({ key: "rule", value: d.rule });
  const failed = strings(d.failed_checks);
  if (failed) facts.push(checksFact(failed));
  if (span.name.endsWith(".template") && typeof d.key === "string") facts.push({ key: "template", value: d.key });
  if (typeof d.fail_reason === "string" && d.fail_reason) {
    facts.push({ key: "fail_reason", value: d.fail_reason, tone: "error" });
  }
  const pages = strings(d.pages);
  if (pages) facts.push({ key: "pages", value: String(pages.length), list: pages });
  if (typeof d.text === "string") facts.push({ key: "text", value: d.text });
  for (const [name, v] of Object.entries(d)) {
    if (OWN.has(name) || v === null || v === undefined || v === "") continue;
    facts.push({ key: "other", name, value: formatValue(v) });
  }
  return facts;
}

export function checksFact(failed: string[]): Fact {
  return failed.length
    ? { key: "checks", value: String(failed.length), list: failed, tone: "error" }
    : { key: "checks", value: "0", tone: "ok" };
}

export function formatUsage(u: TokenUsage): string {
  const parts = [`${totalTokens(u)}`];
  if (u.prompt_tokens !== undefined || u.completion_tokens !== undefined) {
    parts.push(`(${u.prompt_tokens ?? 0} → ${u.completion_tokens ?? 0})`);
  }
  return parts.join(" ");
}

function formatValue(v: unknown): string {
  if (Array.isArray(v)) return v.map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join(", ");
  if (isRecord(v)) return JSON.stringify(v);
  return String(v);
}

// --- the turn as a whole ------------------------------------------------------------------------------------

export interface TurnSummary {
  verdict: string | null;
  label: string | null;
  behaviour: string | null;
  /** answer-engine's template key (a blocked or failed-closed turn), else null */
  template: string | null;
  /** the checks that failed (answer span); null when the answer step did not run */
  failedChecks: string[] | null;
  /** tokens of every model call (spans with a model) */
  tokens: number;
  modelCalls: number;
  apertusCalls: number;
  failures: string[];
  fallback: boolean | null;
}

const str = (v: unknown): string | null => (typeof v === "string" && v ? v : null);

export function summarize(record: TraceRecord): TurnSummary {
  const spans = record.spans;
  const find = (name: string) => spans.find((s) => s.name === name);
  const answer = find("answer");
  const template = spans.find((s) => s.name.endsWith(".template"));
  const modelSpans = spans.filter((s) => s.model);
  const failures = Array.isArray(record.result.failures)
    ? record.result.failures.map((f) => (isRecord(f) ? `${String(f.step)}: ${String(f.kind)}` : String(f)))
    : [];
  return {
    verdict: str(record.result.verdict) ?? str(find("guardrails")?.detail.verdict),
    label: str(record.result.label) ?? str(answer?.detail.label),
    behaviour: str(record.result.behaviour) ?? str(answer?.detail.behaviour),
    template: str(template?.detail.key),
    failedChecks: answer ? strings(answer.detail.failed_checks) : null,
    tokens: modelSpans.reduce((sum, s) => {
      const u = usageOf(s.detail.usage);
      return sum + (u ? totalTokens(u) : 0);
    }, 0),
    modelCalls: modelSpans.length,
    apertusCalls: record.apertus_calls,
    failures,
    fallback: typeof record.result.fallback === "boolean" ? record.result.fallback : null,
  };
}
