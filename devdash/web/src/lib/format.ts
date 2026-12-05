/** Number, time and duration formatting (de-CH conventions, tabular in the UI). */

export function ms(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  if (v < 1000) return `${Math.round(v)} ms`;
  if (v < 60_000) return `${(v / 1000).toFixed(v < 10_000 ? 2 : 1)} s`;
  const m = Math.floor(v / 60_000);
  return `${m} min ${Math.round((v % 60_000) / 1000)} s`;
}

export function pct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  return `${(v * 100).toFixed(digits).replace(/\.0+$/, "")} %`;
}

export function num(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  return v.toLocaleString("de-CH", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export function compact(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  if (Math.abs(v) >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (Math.abs(v) >= 1e4) return `${Math.round(v / 1e3)}k`;
  if (Math.abs(v) >= 1e3) return `${(v / 1e3).toFixed(1)}k`;
  return String(Math.round(v * 100) / 100);
}

export function signed(v: number | null | undefined, unit: string): string {
  if (v === null || v === undefined) return "–";
  const sign = v > 0 ? "+" : v < 0 ? "−" : "±";
  const a = Math.abs(v);
  if (unit === "rate") return `${sign}${(a * 100).toFixed(1)} pt`;
  if (unit === "ms") return `${sign}${ms(a)}`;
  return `${sign}${a.toFixed(2)}`;
}

export function metric(v: number | null | undefined, unit: string | undefined): string {
  if (unit === "ms") return ms(v);
  if (unit === "mean" || unit === "score") return v === null || v === undefined ? "–" : v.toFixed(2);
  return pct(v);
}

const DTF = new Intl.DateTimeFormat("de-CH", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
const TF = new Intl.DateTimeFormat("de-CH", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const DF = new Intl.DateTimeFormat("de-CH", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

export function time(t: number | null | undefined): string {
  if (!t) return "–";
  const d = new Date(t);
  return Date.now() - t < 20 * 3600_000 ? TF.format(d) : DTF.format(d);
}

export function dateTime(t: number | null | undefined): string {
  return t ? DF.format(new Date(t)) : "–";
}

export function ago(t: number | null | undefined): string {
  if (!t) return "–";
  const s = Math.round((Date.now() - t) / 1000);
  if (s < 5) return "just now";
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

/** A headline value of an eval run by its key: a mean score, a latency or a rate. */
export function headline(key: string, v: number | null | undefined): string {
  if (/ms\b|p95|p50/.test(key)) return ms(v);
  if (/mean|score|^min$/.test(key)) return v === null || v === undefined ? "–" : v > 10 ? num(v, 1) : v.toFixed(2);
  return pct(v);
}

/** The distinguishing end of a long id (eval trace ids share their timestamp prefix). */
export function idTail(id: string, n = 18): string {
  if (!/^\d{8}-/.test(id)) return shortId(id, n);
  return id.length > n + 1 ? `…${id.slice(-n)}` : id;
}

export function shortId(id: string, n = 8): string {
  return id.length > n + 2 ? id.slice(0, n) : id;
}
