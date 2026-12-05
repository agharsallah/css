/** A fake of the orchestrator's HTTP contract, served by intercepting the page's /api/* requests (no server, no real
 * service). It answers only what a test scripted; anything else is a 404 and is recorded in `unexpected`, so a test
 * can assert that the page made no call it did not plan for.
 *
 *   GET  /api/v1/config                       configInfo()
 *   POST /api/v1/turn  (Accept: SSE)          `event: stage` privacy, guard, answer, then `event: result` (the next
 *                                             scripted TurnResult) or `event: error` (a turn that did not finish)
 *   GET  /api/v1/traces/{id}                  a scripted TraceRecord, else 404 {"detail": "unknown trace"}
 *   GET  /api/v1/traces?session_id=&limit=    the scripted list, else {"session_id", "traces": []}
 */

import type { Page, Request, Route } from "@playwright/test";

import type { SessionTraces, TraceRecord, TurnRequest } from "../src/api/types";
import { configInfo, type WireTurnResult } from "./fixtures";

type TurnReply =
  | { result: (req: TurnRequest) => WireTurnResult }
  | { error: { step: string | null; kind: string } };

const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

export class FakeOrchestrator {
  readonly turns: TurnRequest[] = [];
  readonly unexpected: string[] = [];
  private readonly replies: TurnReply[] = [];
  private readonly traces = new Map<string, TraceRecord>();
  private readonly sessions = new Map<string, SessionTraces>();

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
    const path = url.pathname.replace(/^\/api/, "");
    const method = req.method();
    if (method === "GET" && path === "/v1/config") return route.fulfill({ json: configInfo() });
    if (method === "POST" && path === "/v1/turn") return this.turn(route, req);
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

  private async turn(route: Route, req: Request): Promise<void> {
    const body = req.postDataJSON() as TurnRequest;
    this.turns.push(body);
    const reply = this.replies.shift();
    if (!reply) {
      this.unexpected.push("POST /v1/turn (nothing scripted)");
      return route.fulfill({ status: 500, json: { error: { step: null, kind: "internal" } } });
    }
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
