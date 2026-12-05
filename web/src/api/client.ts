/** Typed client for the orchestrator (the only service the browser talks to). Every call takes an AbortSignal:
 * barge-in aborts what is in flight, and the orchestrator then cancels its own downstream calls. Failures are
 * ApiFailure with a code from config/responses.yaml (errors.ts). */

import { ApiFailure, fromErrorBody, fromResponse, toFailure, type FailureCode } from "./errors";
import { readSse } from "./sse";
import type {
  ConfigInfo,
  RespeakRequest,
  RespeakResult,
  SessionTraces,
  SpeechRequest,
  Stage,
  TimedSpeech,
  TraceRecord,
  TranscribeHints,
  TranscribeResult,
  TurnRequest,
  TurnResult,
  VisualReply,
} from "./types";

export interface TurnHandlers {
  signal?: AbortSignal;
  /** each step as it starts: privacy, guard, answer */
  onStage?: (stage: Stage) => void;
}

export class OrchestratorClient {
  constructor(private readonly base = "/api") {}

  private async call(path: string, init: RequestInit, fallback: FailureCode): Promise<Response> {
    let res: Response;
    try {
      res = await fetch(this.base + path, init);
    } catch (e) {
      throw toFailure(e, fallback);
    }
    if (!res.ok) throw await fromResponse(res, fallback);
    return res;
  }

  async config(signal?: AbortSignal): Promise<ConfigInfo> {
    const res = await this.call("/v1/config", { signal }, "service_unavailable");
    return (await res.json()) as ConfigInfo;
  }

  /** One turn, streamed: stage events while it runs, then the result. A step that failed inside the chain still
   * gives a result (a reviewed message with `failures`); only a turn that did not finish throws. */
  async turn(request: TurnRequest, { signal, onStage }: TurnHandlers = {}): Promise<TurnResult> {
    const res = await this.call("/v1/turn", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(request),
      signal,
    }, "service_unavailable");
    if (!res.body) throw new ApiFailure("service_unavailable", { kind: "bad_response" });
    let result: TurnResult | null = null;
    try {
      // read to the end of the stream (the result is its last event): leaving early would look like a client
      // that went away, which the orchestrator answers by cancelling the turn
      for await (const ev of readSse(res.body)) {
        const data: unknown = JSON.parse(ev.data);
        if (ev.event === "stage") onStage?.((data as { stage: Stage }).stage);
        else if (ev.event === "result") result = data as TurnResult;
        else if (ev.event === "error") throw fromErrorBody({ error: data }, "service_unavailable");
      }
    } catch (e) {
      throw toFailure(e, "service_unavailable");
    }
    if (!result) throw new ApiFailure("service_unavailable", { kind: "bad_response" });  // ended without a result
    return result;
  }

  /** The browser's recording -> transcript, language and dialect (Speech-in). Its trace_id starts the turn. */
  async transcribe(audio: Blob, hints: TranscribeHints, signal?: AbortSignal): Promise<TranscribeResult> {
    const form = new FormData();
    form.append("audio", audio, `recording.${extension(audio.type)}`);
    for (const [k, v] of Object.entries(hints)) if (v) form.append(k, v);
    const res = await this.call("/v1/transcribe", { method: "POST", body: form, signal }, "speech_in_unavailable");
    return (await res.json()) as TranscribeResult;
  }

  /** The caller corrected the dialect after the answer: the same answer's speech rendered in that dialect, in its own
   * trace (give that trace_id to /v1/speech, so the dialect voice may speak it). */
  async respeak(request: RespeakRequest, signal?: AbortSignal): Promise<RespeakResult> {
    const res = await this.call("/v1/respeak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal,
    }, "service_unavailable");
    return (await res.json()) as RespeakResult;
  }

  /** The answer as an audio stream (mp3), relayed chunk by chunk: playback can start before it is complete. */
  async speechStream(request: SpeechRequest, signal?: AbortSignal): Promise<Response> {
    return this.call("/v1/speech", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...request, format: "mp3" }),
      signal,
    }, "tts_unavailable");
  }

  /** The answer as 16-bit PCM with word timings (the 3D avatar's lip sync). */
  async speechTimed(request: SpeechRequest, signal?: AbortSignal): Promise<TimedSpeech> {
    const res = await this.call("/v1/speech", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...request, timed: true }),
      signal,
    }, "tts_unavailable");
    try {
      return (await res.json()) as TimedSpeech;
    } catch (e) {
      throw toFailure(e, "tts_unavailable");
    }
  }

  /** The chart or slides offered with a turn (`TurnResult.visual`), drawn by extra_generation from the answer the
   * orchestrator kept. Never a failure to show: `ok: false` (or a thrown failure) means the answer stands alone. */
  async visual(traceId: string, sessionId: string, signal?: AbortSignal): Promise<VisualReply> {
    const res = await this.call("/v1/visual", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ trace_id: traceId, session_id: sessionId }),
      signal,
    }, "service_unavailable");
    return (await res.json()) as VisualReply;
  }

  /** The audit page of one turn (trace.html: its waterfall, and the other turns of its conversation). */
  traceUrl(traceId: string, sessionId?: string | null): string {
    return traceViewUrl(traceId, sessionId);
  }

  /** One turn's trace, its phases merged. Unknown id: ApiFailure with `status: 404`. */
  async trace(traceId: string, signal?: AbortSignal): Promise<TraceRecord> {
    const res = await this.call(`/v1/traces/${encodeURIComponent(traceId)}`, { signal }, "service_unavailable");
    return (await res.json()) as TraceRecord;
  }

  /** The turns of one conversation, newest first (an unknown session: an empty list). */
  async traces(sessionId: string, limit = 50, signal?: AbortSignal): Promise<SessionTraces> {
    const query = new URLSearchParams({ session_id: sessionId, limit: String(limit) });
    const res = await this.call(`/v1/traces?${query}`, { signal }, "service_unavailable");
    return (await res.json()) as SessionTraces;
  }

  /** Forget a conversation (here and in answer-engine). Best effort: a new session id is used anyway. */
  async forget(sessionId: string): Promise<void> {
    await fetch(`${this.base}/v1/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" }).catch(() => {});
  }
}

function extension(type: string): string {
  if (type.includes("webm")) return "webm";
  if (type.includes("mp4") || type.includes("aac")) return "m4a";
  if (type.includes("ogg")) return "ogg";
  if (type.includes("wav")) return "wav";
  return "bin";
}

/** The audit page's address (a second page of this app, next to index.html): `?trace_id=` opens one turn,
 * `?session_id=` lists the conversation's turns. Relative, so it works under any base path. */
export function traceViewUrl(traceId?: string | null, sessionId?: string | null): string {
  const query = new URLSearchParams();
  if (traceId) query.set("trace_id", traceId);
  if (sessionId) query.set("session_id", sessionId);
  return `trace.html?${query}`;
}

/** Ids: one session per conversation (the UI keeps it), one trace per turn. Same alphabet as the orchestrator's. */
export const newId = (): string => crypto.randomUUID().replace(/-/g, "");
