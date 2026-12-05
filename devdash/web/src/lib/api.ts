/** Typed client of the devdash backend (/api, proxied by Vite). Shapes mirror devdash/server/src/devdash/sources. */

export type Status = "ok" | "degraded" | "error";

export interface TraceRow {
  trace_id: string;
  session_id: string | null;
  started_at: string;
  started_ms: number;
  total_ms: number;
  ok: boolean;
  status: Status;
  phase: string;
  input_mode: string | null;
  client: string | null; // input.client: who sent the turn (mcp-server: "mcp:<client>/<version>")
  locale: string | null;
  dialect: string | null;
  verdict: string | null;
  label: string | null;
  behaviour: string | null;
  template: string | null;
  fallback: boolean;
  pii_found: boolean;
  pii_categories: string[];
  guard_rule: string | null;
  citations: number | null;
  apertus_calls: number;
  tokens: number;
  failures: string[];
  errors: string[];
  failed_checks: string[];
  steps: Record<string, number>;
  tts_provider: string | null;
  tts_fallbacks: number;
  speech_locale: string | null;
  source: string;
  case_id: string | null;
  holdout: boolean;
  text: string | null;
}

export interface Span {
  name: string;
  parent?: string | null;
  start_ms?: number;
  ms?: number;
  ok?: boolean;
  error?: string | null;
  model?: string | null;
  detail?: Record<string, unknown>;
}

export interface TraceRecord {
  trace_id: string;
  session_id: string | null;
  started_at: string;
  total_ms: number;
  ok: boolean;
  input: Record<string, unknown>;
  spans: Span[];
  result: Record<string, unknown>;
  apertus_calls: number;
  phase: string;
}

export interface TraceDetail {
  summary: TraceRow;
  record: TraceRecord;
  prev: string | null;
  next: string | null;
  position: { turn: number; of: number } | null;
}

export interface Pcts { p50: number | null; p95: number | null; p99: number | null; n: number; max: number | null }

export interface StatsBucket {
  t: number;
  turns: number;
  errors: number;
  degraded: number;
  tokens: number;
  apertus: number;
  latency: Record<string, Pcts>;
}

export type Dist = [string, number][];

export interface Stats {
  total: number;
  bucket_s: number | null;
  from_ms?: number;
  to_ms?: number;
  series: StatsBucket[];
  steps: Record<string, Pcts>;
  distributions: Record<string, Dist>;
  errors: { by_service?: { service: string; calls: number; errors: number; rate: number | null }[]; by_kind?: Dist; circuit_open?: number };
  apertus: { calls?: number; calls_per_turn?: number; calls_p95?: number; tokens?: number; tokens_per_turn?: number; tokens_p95?: number; cost?: number | null; cost_per_1k?: number | null };
  tts: { providers?: Dist; fallbacks?: number };
  kpis: { turns: number; turns_per_min?: number; errors?: number; degraded?: number; error_rate?: number | null; degraded_rate?: number | null; p50_ms?: number | null; p95_ms?: number | null; sessions?: number; live?: number };
}

export interface Edge { from: string; to: string; calls: number; p50: number | null; p95: number | null; errors: number }
export interface ServiceMap { turns: number; edges: Edge[]; apertus_calls: number; tokens: number }

export interface Breaker { state: "closed" | "open" | "half_open"; failures: number; retry_in_s: number | null }
export interface ServiceHealth {
  status: "ok" | "degraded" | "down" | "unknown";
  ms?: number | null;
  http?: number;
  error?: string;
  detail: Record<string, unknown>;
  label: string;
  url: string;
  port: number | null;
  role: string;
  health_path: string;
  up_since: number | null;
  breaker: Breaker | null;
  breaker_opens: number;
  history: { t: number; status: string; ms: number | null }[];
}
export interface Health { status: string; checked_at: number | null; services: Record<string, ServiceHealth> }

export interface ErrorGroup {
  id: string;
  origin: "trace" | "log";
  service: string;
  kind: string;
  title: string;
  count: number;
  first_ms: number | null;
  last_ms: number | null;
  histogram: number[];
  bucket_start: number;
  turn_failed?: number;
  sources?: Record<string, number>;
  examples: Record<string, unknown>[];
}

export interface LogLine {
  seq: number;
  service: string;
  ts_ms: number | null;
  level: string;
  message: string;
  exception: string | null;
  traceback: string[];
  signature: string | null;
}

export interface SessionRow {
  session_id: string;
  first_ms: number;
  last_ms: number;
  turns: number;
  errors: number;
  labels: (string | null)[];
  locale: string | null;
  dialect: string | null;
  input_mode: string | null;
  source: string;
  holdout: boolean;
  total_ms: number;
  tokens: number;
  first_text: string | null;
}

export interface Metric { passed?: number; total?: number; rate?: number | null; cases?: number; mean?: number | null; low?: unknown; reference?: number }
export interface Headline { value: number | null; n: number | null; split?: string }
export interface RunSummary {
  id: string;
  kind: "eval" | "dialects" | "calibration" | "guard" | "knowledge" | "unknown";
  provider: string;
  name: string;
  started_ms: number | null;
  headline: Record<string, Headline>;
  gates: Record<string, { pass: number; fail: number; no_data: number }>;
  cases: Record<string, number | null>;
  commit?: string;
  split?: string;
  duration_s?: number;
  apertus_calls?: number;
  strict_failures?: number;
  misses?: number;
  passed?: boolean;
  prompt_version?: string;
  target?: string;
  variant?: string;
}

export interface Gate { layer: string; metric: string; rule: string; status: string; absolute?: boolean }
export interface LayerMetric { metric: string; dev: Metric | null; holdout: Metric | null; direction: number }
export interface Layer { layer: string; label: string; metrics: LayerMetric[]; counts: Record<string, { dev: unknown; holdout: unknown }> }
export interface FailureGroup { cause: string; layer: string; count: number; rows: Record<string, unknown>[] }

export interface RunDetail extends RunSummary {
  run?: Record<string, unknown>;
  layers?: Layer[];
  gate_rows?: Record<string, Gate[]>;
  gap?: { layer: string; metric: string; dev: number | null; holdout: number | null; gap: number | null; status: string }[];
  gap_detail?: Record<string, unknown>[];
  strict_failures_list?: Record<string, unknown>[];
  breakdown?: { dev: Record<string, Record<string, Record<string, Metric>>>; holdout: Record<string, Record<string, Record<string, Metric>>> };
  by_type?: Record<string, { dev: Record<string, Metric>; holdout: Record<string, Metric> }>;
  latency?: { dev: Record<string, Pcts>; holdout: Record<string, Pcts> };
  failures?: {
    dev_groups: FailureGroup[]; dev_total: number; holdout: Record<string, unknown>[]; holdout_total: number;
    robustness_dev: Record<string, unknown>[]; robustness_holdout: Record<string, unknown>[];
    speech_in_dev: Record<string, unknown>[]; speech_in_holdout: Record<string, unknown>[];
    speech_out_dev: Record<string, unknown>[]; speech_out_holdout: Record<string, unknown>[];
  };
  compare?: Record<string, unknown> | null;
  // dialects
  meta?: Record<string, unknown>;
  by_variety?: Record<string, Record<string, Metric | number>>;
  questions?: Record<string, { labels: Record<string, string> }>;
  evals50_dev?: Record<string, Record<string, Metric | number>>;
  consistency?: Record<string, Metric>;
  judge?: { mean: number | null; n: number | null; gate?: string; passed?: boolean; low: Record<string, unknown>[] };
  audio?: Record<string, unknown>;
  speech_out?: Record<string, unknown>;
  miss_rows?: Record<string, unknown>[];
  // guard / knowledge / calibration
  entry?: Record<string, unknown>;
  metrics?: { key: string; label: string; value: number | null; unit: string; direction: number }[];
  summary?: Record<string, Record<string, Record<string, number>>>;
  calibration?: Record<string, unknown>;
  scores?: Record<string, unknown>[];
}

export interface CompareRow { key: string; group: string; label: string; a: number | null; b: number | null; n_a: number | null; n_b: number | null; delta: number | null; worse: boolean; better: boolean; lower_better: boolean; unit: string }
export interface Compare {
  a: RunSummary; b: RunSummary; metrics: CompareRow[]; source: string; worse: number; better: number;
  cases?: { worse_turns: Record<string, unknown>[]; splits: Record<string, Record<string, number>> };
}
export interface TrendPoint { run: string; name: string; t: number; value: number; n: number }
export interface TrendSeries { key: string; label: string; lower_better: boolean; provider: string; unit?: string; points: Record<string, TrendPoint[]> }

export interface PlanData {
  title: string | null;
  status: { step: number; title: string; state: string }[];
  limits: Record<string, unknown>;
  run_log: Record<string, string>[];
  decisions: Record<string, string>[];
  steps: { step: number; title: string; goal: string | null; notes: string[]; state: string | null }[];
  missing?: string;
}

export interface ConfigData {
  services: { name: string; url: string; health_path: string; label: string; port: number | null; role: string }[];
  prompts: {
    answer_engine: { version: string | null; live_version: string | null; steps: Record<string, { file: string; hash: string | null; templated: boolean }[]>; file: string };
    guardrails: { file: string; hash: string | null };
    judge: { file: string; version: string | null; calibration: { id: string; prompt_version: string; passed: boolean; mean: number; matches_current: boolean } | null };
  };
  locales: { code: string; id: string; label: string; name: string; language: string; kind: string; safe_fallback: string | null }[];
  responses: { version: string; languages: string[]; default_language: string; fallback: string; placeholders: string[]; entries: { key: string; behaviour: string | null }[] };
  features: Record<string, unknown>;
  orchestrator: Record<string, unknown> | null;
  devdash: Record<string, unknown>;
  sources: Record<string, unknown>[];
}

export interface GitData { branch?: string | null; commit?: string | null; dirty?: number | null; commits?: { hash: string; author: string; date: string; subject: string }[]; available?: boolean }

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function get<T>(path: string, params?: Record<string, string | number | null | undefined> | URLSearchParams, signal?: AbortSignal): Promise<T> {
  const qs = new URLSearchParams();
  if (params instanceof URLSearchParams) params.forEach((v, k) => v && qs.set(k, v));
  else if (params) for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") qs.set(k, String(v));
  const url = `/api${path}${qs.toString() ? `?${qs}` : ""}`;
  const resp = await fetch(url, { signal, headers: { accept: "application/json" } });
  if (!resp.ok) throw new ApiError(resp.status, `${resp.status} ${path}`);
  return (await resp.json()) as T;
}

/** The trace filters kept in the URL, as sent to the backend. */
export const TRACE_FILTERS = ["since", "until", "session", "verdict", "label", "template", "input_mode", "locale", "dialect", "source", "behaviour", "status", "failure", "min_ms", "q"] as const;

export function traceParams(query: URLSearchParams, extra?: Record<string, string | number>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const k of TRACE_FILTERS) {
    const v = k === "since" ? sinceOf(query) : query.get(k);
    if (v) out[k] = v;
  }
  for (const [k, v] of Object.entries(extra ?? {})) out[k] = String(v);
  return out;
}

/** The global time range (topbar): `range` in the URL, else the saved one, else 24h. */
export function sinceOf(query: URLSearchParams): string | null {
  const r = query.get("range") || localStorage.getItem("devdash.range") || "24h";
  return r === "all" ? null : r;
}
