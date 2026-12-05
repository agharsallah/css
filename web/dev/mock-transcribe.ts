/** DEV ONLY. A fake of the orchestrator's `POST /v1/transcribe`, for trying push-to-talk and review-first without
 * Speech-in (its models run on Hugging Face Jobs, not on a laptop). Never part of a build: `apply: "serve"`, and
 * vite.config.ts adds it only with `WEB_MOCK_TRANSCRIBE=1` (`pnpm dev:mock`).
 *
 * Script the next transcripts, then record as usual in the browser:
 *
 *   curl -s localhost:5180/__mock/transcribe -H 'Content-Type: application/json' \
 *        -d '{"text": "Meine Franchise ist ~300 Franken", "locale": "gsw-BS", "language": "de"}'
 *
 * `text`: a word written `~word` comes back as a low-confidence word (p 0.4, flag "low"), `?word` as "check"
 * (p 0.6). `locale` and `language` (Speech-in's fields) are required. Optional: `dialect` ({locale, label, id, confidence}), `needs_confirmation` (default
 * false), `words`, `read_back` (Speech-in's shapes, else derived), `error` (a voice error code: answered as the
 * orchestrator does). Each scripted answer is used once, in order. With nothing scripted the request goes on to
 * the real orchestrator, so its own error path (e.g. `speech_in_unavailable`) stays testable on the same server.
 * `GET /__mock/transcribe` lists what is queued and the recordings received (size and type only).
 */

import type { IncomingMessage, ServerResponse } from "node:http";
import { randomUUID } from "node:crypto";

import type { Plugin } from "vite";

interface Word {
  word: string;
  p: number;
  flag: "low" | "check" | null;
}
interface Script {
  text: string;
  locale: string;
  language: string;
  dialect?: { locale: string; label?: string; id?: string; confidence?: number };
  needs_confirmation?: boolean;
  words?: Word[];
  read_back?: unknown;
  error?: "speech_in_unavailable" | "not_understood";
}

const STATUS = { speech_in_unavailable: 503, not_understood: 422 } as const;
const AMOUNT = /^\d[\d'’]*(?:[.,]\d+)?$/;
const CURRENCY = /^(franken|fr\.?|chf|francs?|franchi)$/i;

function words(text: string): Word[] {
  return text.split(/\s+/).filter(Boolean).map((raw) => {
    if (raw.startsWith("~")) return { word: raw.slice(1), p: 0.4, flag: "low" };
    if (raw.startsWith("?")) return { word: raw.slice(1), p: 0.6, flag: "check" };
    return { word: raw, p: 0.95, flag: null };
  });
}

/** Amounts ("300 Franken") read back as Speech-in does, roughly (the real one is detection-transcription/src/confirm.py). */
function readBack(ws: Word[]): unknown {
  const items = ws.flatMap((w, i) => {
    const next = ws[i + 1];
    if (!AMOUNT.test(w.word) || !next || !CURRENCY.test(next.word.replace(/[.,;:!?]$/, ""))) return [];
    return [{ type: "amount", label: null, text: `${w.word} ${next.word}`, value: Number(w.word.replace(/['’]/g, "")),
              unit: "CHF", confidence: Math.min(w.p, next.p) }];
  });
  if (!items.length) return null;
  return { prompt: `Zur Kontrolle: ${items.map((i) => i.text).join(", ")}. Stimmt das so?`, items,
           uncertain: items.some((i) => i.confidence < 0.5) };
}

/** The form fields of a multipart body (the audio part is skipped). Good enough for a dev fake. */
function formFields(body: Buffer): Record<string, string> {
  const text = body.toString("latin1");
  const fields: Record<string, string> = {};
  for (const m of text.matchAll(/name="([a-z_]+)"\r\n\r\n([^\r]*)\r\n/g)) fields[m[1]!] = m[2]!;
  return fields;
}

function readBody(req: IncomingMessage): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

function json(res: ServerResponse, status: number, body: unknown) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify(body));
}

export function mockTranscribePlugin(): Plugin {
  const queue: Script[] = [];
  const received: { bytes: number; type: string; fields: Record<string, string> }[] = [];
  return {
    name: "css-mock-transcribe",
    apply: "serve",
    configureServer(server) {
      server.config.logger.warn("  ➜  DEV MOCK: POST /api/v1/transcribe is faked while /__mock/transcribe has a script");
      server.middlewares.use("/__mock/transcribe", async (req, res) => {
        if (req.method === "GET") return json(res, 200, { queued: queue, received });
        if (req.method === "DELETE") {
          queue.length = 0;
          received.length = 0;
          return json(res, 200, { queued: queue });
        }
        const body = JSON.parse((await readBody(req)).toString("utf-8") || "{}") as Script | Script[];
        const scripts = Array.isArray(body) ? body : [body];
        if (scripts.some((s) => !s.error && (!s.text || !s.locale || !s.language))) {
          return json(res, 400, { detail: "each script needs text, locale and language (or an error code)" });
        }
        queue.push(...scripts);
        return json(res, 200, { queued: queue.length });
      });
      server.middlewares.use("/api/v1/transcribe", async (req, res, next) => {
        if (req.method !== "POST" || !queue.length) return next();  // the real orchestrator answers
        const script = queue.shift()!;
        const body = await readBody(req);
        const fields = formFields(body);
        received.push({ bytes: body.length, type: String(req.headers["content-type"] ?? "").split(";")[0] ?? "", fields });
        const ids = { trace_id: fields.trace_id || randomUUID().replace(/-/g, ""), session_id: fields.session_id || null };
        await new Promise((r) => setTimeout(r, 400));  // about what a short clip takes
        if (script.error) {
          return json(res, STATUS[script.error], { error: { code: script.error, step: "speech_in", kind: "mock",
                                                            status: null, ...ids } });
        }
        const ws = script.words ?? words(script.text);
        const locale = script.locale;
        return json(res, 200, {
          text: ws.map((w) => w.word).join(" "),
          language: script.language,
          locale,
          dialect: { locale, label: "", id: "", confidence: 1, source: "mock", use_for_voice: true, ...script.dialect },
          stt: { model: "dev-mock", confidence: 0.9 },
          needs_confirmation: script.needs_confirmation ?? false,
          words: ws,
          read_back: script.read_back !== undefined ? script.read_back : readBack(ws),
          ...ids,
        });
      });
    },
  };
}
