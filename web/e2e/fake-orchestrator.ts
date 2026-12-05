/** A fake of the orchestrator's HTTP contract, served by intercepting the page's /api/* requests (no server, no real
 * service). It answers only what a test scripted; anything else is a 404 and is recorded in `unexpected`, so a test
 * can assert that the page made no call it did not plan for.
 *
 *   GET    /api/v1/config                      configInfo(), with the scripted `features`
 *   POST   /api/v1/turn  (Accept: SSE)         `event: stage` privacy, guard, answer, then `event: result` (the next
 *                                              scripted TurnResult) or `event: error` (a turn that did not finish);
 *                                              `hang()`: no answer at all (the request stays open)
 *   POST   /api/v1/transcribe                  the next scripted TranscribeResult (its form fields are recorded)
 *   POST   /api/v1/respeak                     the answer's speech "rendered" in the asked locale, in a new trace
 *   POST   /api/v1/speech                      the next scripted speech reply: held open, a 503, or timed JSON
 *   POST   /api/v1/visual                      the next scripted VisualReply (optionally held until `release`)
 *   GET    /api/v1/sign/(v1/)vocabulary        the scripted vocabulary
 *   POST   /api/v1/sign/(v1/)compose           the scripted composed sentence
 *   DELETE /api/v1/sessions/{id}               204
 *   GET    /api/v1/traces/{id}                 a scripted TraceRecord, else 404 {"detail": "unknown trace"}
 *   GET    /api/v1/traces?session_id=&limit=   the scripted list, else {"session_id", "traces": []}
 */

import type { Page, Request, Route } from "@playwright/test";

import type {
  ConfigInfo, RespeakRequest, SessionTraces, SpeechRequest, TimedSpeech, TraceRecord, TranscribeResult, TurnRequest,
} from "../src/api/types";
import { configInfo, type WireTurnResult } from "./fixtures";

type TurnReply =
  | { result: (req: TurnRequest) => WireTurnResult }
  | { error: { step: string | null; kind: string } }
  | { hang: true };

type SpeechReply = { hold: true } | { fail: true } | { timed: Omit<TimedSpeech, "locale"> & { locale?: string } };

/** A /v1/visual reply: the visual (or ok false and a reason); `until` holds it back until that promise settles. */
export interface VisualScript {
  ok: boolean;
  visual?: unknown;
  form?: string | null;
  reason?: string | null;
  until?: Promise<void>;
}

const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

export interface ComposeReply {
  locale: string;
  glosses: string[];
  text_de: string;
  composer: string;
  warnings: string[];
}

export class FakeOrchestrator {
  readonly turns: TurnRequest[] = [];
  readonly speeches: SpeechRequest[] = [];
  readonly composes: { glosses: string[] }[] = [];
  /** the form fields of each /v1/transcribe call (hints: lang, dialect, trace_id, session_id; not the audio) */
  readonly transcribes: Record<string, string>[] = [];
  readonly respeaks: RespeakRequest[] = [];
  readonly visuals: { trace_id: string; session_id: string }[] = [];
  private readonly visualReplies: VisualScript[] = [];
  readonly unexpected: string[] = [];
  private readonly replies: TurnReply[] = [];
  private readonly speechReplies: SpeechReply[] = [];
  private readonly transcripts: TranscribeResult[] = [];
  private readonly traces = new Map<string, TraceRecord>();
  private readonly sessions = new Map<string, SessionTraces>();
  private features: Partial<ConfigInfo["features"]> = {};
  private vocabularyReply: unknown = null;
  private composeReply: ComposeReply | null = null;

  /** The next turn ends with this result (built from the request: same trace_id and session_id). */
  answer(result: (req: TurnRequest) => WireTurnResult): this {
    this.replies.push({ result });
    return this;
  }

  /** The next turn does not finish: the stream ends with `event: error` (codes only, as the orchestrator sends). */
  fail(step: string | null, kind: string): this {
    this.replies.push({ error: { step, kind } });
    return this;
  }

  /** The next turn never answers (to cancel it). */
  hang(): this {
    this.replies.push({ hang: true });
    return this;
  }

  /** `features` of /v1/config (the rest: every service up). */
  config(features: Partial<ConfigInfo["features"]>): this {
    this.features = features;
    return this;
  }

  transcript(result: TranscribeResult): this {
    this.transcripts.push(result);
    return this;
  }

  /** The next /v1/speech call: held open (playing never starts), a 503 tts_unavailable, or timed JSON. */
  speech(reply: SpeechReply): this {
    this.speechReplies.push(reply);
    return this;
  }

  /** The next /v1/visual call's reply. */
  visual(reply: VisualScript): this {
    this.visualReplies.push(reply);
    return this;
  }

  vocabulary(reply: unknown): this {
    this.vocabularyReply = reply;
    return this;
  }

  compose(reply: ComposeReply): this {
    this.composeReply = reply;
    return this;
  }

  trace(record: TraceRecord): this {
    this.traces.set(record.trace_id, record);
    return this;
  }

  session(list: SessionTraces): this {
    this.sessions.set(list.session_id, list);
    return this;
  }

  async install(page: Page): Promise<void> {
    // only the orchestrator's prefix (a glob like **/api/** would also catch the app's own /src/api/*.ts modules)
    await page.route((url) => url.pathname.startsWith("/api/"), (route) => this.handle(route, route.request()));
  }

  private async handle(route: Route, req: Request): Promise<void> {
    const url = new URL(req.url());
    // the sign panel's SignApi calls `<base>/v1/vocabulary` with base /api/v1/sign; the orchestrator takes both forms
    const path = url.pathname.replace(/^\/api/, "").replace(/^\/v1\/sign\/v1\//, "/v1/sign/");
    const method = req.method();
    if (method === "GET" && path === "/v1/config") {
      const info = configInfo();
      return route.fulfill({ json: { ...info, features: { ...info.features, ...this.features } } });
    }
    if (method === "POST" && path === "/v1/turn") return this.turn(route, req);
    if (method === "POST" && path === "/v1/transcribe") {
      this.transcribes.push(formFields(req));
      const tr = this.transcripts.shift();
      if (tr) return route.fulfill({ json: tr });
    }
    if (method === "POST" && path === "/v1/speech") return this.speak(route, req);
    if (method === "POST" && path === "/v1/visual" && this.visualReplies.length) {
      const body = req.postDataJSON() as { trace_id: string; session_id: string };
      this.visuals.push(body);
      const { until, ...reply } = this.visualReplies.shift()!;
      if (until) await until;
      return route.fulfill({ json: { visual: null, form: null, reason: null, ...reply, ...body } });
    }
    if (method === "POST" && path === "/v1/respeak") {
      const body = req.postDataJSON() as RespeakRequest;
      this.respeaks.push(body);
      const dialect = body.locale.startsWith("gsw-");
      return route.fulfill({ json: {
        speech_text: `[${body.locale}] ${body.text}`, locale: body.locale,
        speech_locale_used: dialect ? body.locale : "de-CH",
        voice: { locale: body.locale, speech_locale: dialect ? body.locale : "de-CH", dialect,
                 source: dialect ? "picked" : "standard", reason: `picked by you: ${body.locale} chosen in the UI` },
        trace_id: `respeak${this.respeaks.length}`.padEnd(32, "0"), session_id: body.session_id,
      } });
    }
    if (method === "GET" && path === "/v1/sign/vocabulary" && this.vocabularyReply) {
      return route.fulfill({ json: this.vocabularyReply });
    }
    if (method === "POST" && path === "/v1/sign/compose" && this.composeReply) {
      this.composes.push(req.postDataJSON() as { glosses: string[] });
      return route.fulfill({ json: this.composeReply });
    }
    if (method === "DELETE" && /^\/v1\/sessions\/[^/]+$/.test(path)) return route.fulfill({ status: 204, body: "" });
    if (method === "GET" && path === "/v1/traces") {
      const id = url.searchParams.get("session_id") ?? "";
      return route.fulfill({ json: this.sessions.get(id) ?? { session_id: id, traces: [] } });
    }
    const one = path.match(/^\/v1\/traces\/([^/]+)$/);
    if (method === "GET" && one) {
      const record = this.traces.get(decodeURIComponent(one[1]!));
      return record ? route.fulfill({ json: record }) : route.fulfill({ status: 404, json: { detail: "unknown trace" } });
    }
    this.unexpected.push(`${method} ${path}`);
    return route.fulfill({ status: 404, json: { detail: "Not Found" } });
  }

  private async speak(route: Route, req: Request): Promise<void> {
    this.speeches.push(req.postDataJSON() as SpeechRequest);
    const reply = this.speechReplies.shift();
    if (!reply) {
      this.unexpected.push("POST /v1/speech (nothing scripted)");
      return route.fulfill({ status: 503, json: { error: { code: "tts_unavailable", step: "tts", kind: "unreachable" } } });
    }
    if ("hold" in reply) return;  // never answered: the page aborts it (or the test ends)
    if ("fail" in reply) {
      return route.fulfill({ status: 503, json: { error: { code: "tts_unavailable", step: "tts", kind: "unreachable" } } });
    }
    const body = req.postDataJSON() as SpeechRequest;
    return route.fulfill({ json: { locale: body.locale, ...reply.timed } });
  }

  private async turn(route: Route, req: Request): Promise<void> {
    const body = req.postDataJSON() as TurnRequest;
    this.turns.push(body);
    const reply = this.replies.shift();
    if (!reply) {
      this.unexpected.push("POST /v1/turn (nothing scripted)");
      return route.fulfill({ status: 500, json: { error: { step: null, kind: "internal" } } });
    }
    if ("hang" in reply) return;
    const ids = { trace_id: body.trace_id, session_id: body.session_id };
    const stages = ["privacy", "guard", "answer"].map((stage) => sse("stage", { stage, ...ids })).join("");
    const end = "result" in reply
      ? sse("result", reply.result(body))
      : sse("error", { ...reply.error, ...ids });
    return route.fulfill({
      status: 200,
      headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" },
      body: stages + end,
    });
  }
}

/** The text fields of a multipart form (the recording's bytes are skipped). */
function formFields(req: Request): Record<string, string> {
  const body = req.postDataBuffer()?.toString("latin1") ?? "";
  const out: Record<string, string> = {};
  for (const m of body.matchAll(/name="([^"]+)"\r\n\r\n([^\r]*)\r\n/g)) out[m[1]!] = m[2]!;
  return out;
}
