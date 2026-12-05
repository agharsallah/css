/** One place for failures. Every failed call becomes an ApiFailure with a stable code from config/responses.yaml;
 * the UI shows that code's localized text (messages.ts). No English message or stack trace reaches the screen. */

export type FailureCode = "service_unavailable" | "speech_in_unavailable" | "not_understood" | "tts_unavailable";

const CODES = new Set<string>(["service_unavailable", "speech_in_unavailable", "not_understood", "tts_unavailable"]);

export class ApiFailure extends Error {
  constructor(
    readonly code: FailureCode,
    readonly detail: { step?: string | null; kind?: string; status?: number; traceId?: string | null } = {},
  ) {
    super(`${code}${detail.step ? ` (${detail.step}: ${detail.kind ?? "?"})` : ""}`);
    this.name = "ApiFailure";
  }
}

/** A request the user replaced (barge-in) or left: not a failure, nothing is shown. */
export const isAbort = (e: unknown): boolean =>
  e instanceof DOMException ? e.name === "AbortError" : e instanceof Error && e.name === "AbortError";

interface ErrorBody {
  error?: { code?: string; step?: string | null; kind?: string; trace_id?: string | null };
}

/** The orchestrator's error body (`{"error": {code?, step, kind, trace_id}}`) as an ApiFailure. A known `code` wins;
 * otherwise `fallback` (the code that fits the endpoint: a turn that did not finish = service_unavailable). */
export function fromErrorBody(body: unknown, fallback: FailureCode, status?: number): ApiFailure {
  const e = (body as ErrorBody | null)?.error;
  const code = e?.code && CODES.has(e.code) ? (e.code as FailureCode) : fallback;
  return new ApiFailure(code, { step: e?.step ?? null, kind: e?.kind ?? "http", status, traceId: e?.trace_id ?? null });
}

export async function fromResponse(res: Response, fallback: FailureCode): Promise<ApiFailure> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* not JSON (a proxy error page) */
  }
  return fromErrorBody(body, fallback, res.status);
}

/** Anything thrown while calling: an abort stays an abort, a failure stays itself, the rest (network) = fallback. */
export function toFailure(e: unknown, fallback: FailureCode): unknown {
  if (isAbort(e) || e instanceof ApiFailure) return e;
  return new ApiFailure(fallback, { kind: "unreachable" });
}
