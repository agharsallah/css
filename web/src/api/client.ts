/** Typed client for the orchestrator (the only service the browser talks to). Every call takes an AbortSignal:
 * barge-in aborts what is in flight, and the orchestrator then cancels its own downstream calls. Failures are
 * ApiFailure with a code from config/responses.yaml (errors.ts). */

import { ApiFailure, fromErrorBody, fromResponse, toFailure, type FailureCode } from "./errors";
import { readSse } from "./sse";
import type {
  ConfigInfo,
  SpeechRequest,
  Stage,
  TimedSpeech,
  TranscribeHints,
  TranscribeResult,
  TurnRequest,
  TurnResult,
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

  /** The audit view of one turn (Step 6 adds a page for it; until then the JSON trace). */
  traceUrl(traceId: string): string {
    return `${this.base}/v1/traces/${encodeURIComponent(traceId)}`;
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

/** Ids: one session per conversation (the UI keeps it), one trace per turn. Same alphabet as the orchestrator's. */
export const newId = (): string => crypto.randomUUID().replace(/-/g, "");
