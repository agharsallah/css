/** Trace detail: facts of the turn, the span tree + waterfall, the selected span's model, tokens, timing, error and
 * detail, and the previous / next turn of the same conversation. */

import { json } from "../../components/drawer.ts";
import { icon } from "../../components/icons.ts";
import { pill, statusPill } from "../../components/pill.ts";
import { waterfall } from "../../components/waterfall.ts";
import { ApiError, get, type Span, type TraceDetail } from "../../lib/api.ts";
import { copy, h, type Child } from "../../lib/dom.ts";
import { compact, dateTime, ms, shortId } from "../../lib/format.ts";
import { href, navigate, type Route } from "../../lib/router.ts";
import { setTitle } from "../../lib/shell.ts";

function fact(label: string, value: Child): HTMLElement {
  return h("div", null, h("dt", null, label), h("dd", null, value ?? "–"));
}

function spanPanel(span: Span, abs: number | null): HTMLElement {
  const usage = (span.detail?.usage ?? null) as Record<string, number> | null;
  const detail = { ...(span.detail ?? {}) };
  delete detail.usage;
  return h("div", { class: "stack" },
    h("div", { class: "row between" }, h("h2", null, span.name), span.ok === false || span.error ? pill(span.error ?? "error", "err") : pill("ok", "ok")),
    h("dl", { class: "kv" },
      h("dt", null, "Duration"), h("dd", { class: "strong" }, ms(span.ms ?? 0)),
      h("dt", null, "Starts at"), h("dd", null, abs !== null ? `${ms(abs)} into the turn` : "–"),
      h("dt", null, "Parent"), h("dd", null, span.parent ?? "the turn"),
      h("dt", null, "Model"), h("dd", null, span.model ?? "no model call"),
      usage ? [h("dt", null, "Tokens"), h("dd", null, `${compact(usage.total_tokens ?? null)} total (${compact(usage.prompt_tokens ?? null)} prompt, ${compact(usage.completion_tokens ?? null)} completion)`)] : null),
    Object.keys(detail).length ? [h("h3", null, "Detail"), json(detail, { open: 3 })] : h("p", { class: "muted" }, "No detail recorded for this span."));
}

export function mount(root: HTMLElement, route: Route) {
  const id = route.params.id ?? "";
  setTitle(shortId(id, 24), h("a", { href: href("/traces") }, "Traces"));
  root.append(h("div", { class: "skeleton", style: { height: "12rem" } }));
  let onKey: ((e: KeyboardEvent) => void) | null = null;

  get<TraceDetail>(`/traces/${encodeURIComponent(id)}`).then((d) => {
    const s = d.summary;
    const rec = d.record;
    const prev = h("button", { class: "btn", type: "button", disabled: !d.prev, title: "Previous turn of this session ([)" }, icon("chevronLeft"), "Previous turn");
    const next = h("button", { class: "btn", type: "button", disabled: !d.next, title: "Next turn of this session (])" }, "Next turn", icon("chevronRight"));
    prev.addEventListener("click", () => d.prev && navigate(`/traces/${encodeURIComponent(d.prev)}`));
    next.addEventListener("click", () => d.next && navigate(`/traces/${encodeURIComponent(d.next)}`));
    onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) return;
      if (e.key === "[" && d.prev) navigate(`/traces/${encodeURIComponent(d.prev)}`);
      if (e.key === "]" && d.next) navigate(`/traces/${encodeURIComponent(d.next)}`);
    };
    document.addEventListener("keydown", onKey);
    const copyBtn = h("button", { class: "btn ghost", type: "button", title: "Copy the trace id" }, icon("copy"), "Copy id");
    copyBtn.addEventListener("click", () => copy(s.trace_id));

    const failures: Child[] = [
      ...s.failures.map((f) => h("li", null, pill("failed step", "err"), " ", h("code", null, f))),
      ...s.errors.filter((e) => !s.failures.includes(e)).map((e) => h("li", null, pill("span error", "err"), " ", h("code", null, e))),
      ...s.failed_checks.map((c) => h("li", null, pill("check", "warn"), " ", h("code", null, c), h("span", { class: "muted" }, " answer-engine output check (repaired or noted)"))),
    ];
    const absOf = new Map<string, number>();
    const side = h("div", { class: "body" });
    const wf = waterfall(rec.spans, rec.total_ms, (span) => side.replaceChildren(spanPanel(span, absOf.get(span.name) ?? null)));
    // absolute offsets for the side panel, the same rule as the waterfall
    for (const sp of rec.spans) {
      const parent = sp.parent ? absOf.get(sp.parent) ?? 0 : 0;
      if (!absOf.has(sp.name)) absOf.set(sp.name, parent + (sp.start_ms ?? 0));
    }
    wf.select(rec.spans[0]?.name ?? "");

    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "row between" },
        h("div", { class: "row" }, statusPill(s.status), h("span", { class: "mono" }, s.trace_id), copyBtn,
          s.holdout ? pill("holdout case", "warn", "Holdout eval case: its text is never shown") : null, pill(s.source)),
        h("div", { class: "head-actions" },
          d.position ? h("span", { class: "muted" }, `turn ${d.position.turn} of ${d.position.of}`) : null, prev, next,
          s.session_id ? h("a", { class: "btn", href: href(`/sessions/${encodeURIComponent(s.session_id)}`) }, icon("sessions"), "Session") : null)),
      h("dl", { class: "facts" },
        fact("Started", dateTime(s.started_ms)), fact("Duration", ms(s.total_ms)), fact("Phases", s.phase),
        fact("Input", `${s.input_mode ?? "–"}${s.locale ? ` in ${s.locale}` : ""}`), fact("Dialect", s.dialect ?? "none"),
        fact("Client", s.client ?? (s.source === "live" ? "web app" : "–")),
        fact("Verdict", pill(s.verdict ?? "–")), fact("Guard rule", s.guard_rule ?? "–"), fact("Label", pill(s.label ?? "–")),
        fact("Template", s.template ?? "generated"), fact("Spoken in", s.speech_locale ?? "–"),
        fact("Privacy", s.pii_found ? `masked: ${s.pii_categories.join(", ") || "yes"}` : "nothing found"),
        fact("Citations", s.citations ?? "–"), fact("Apertus calls", s.apertus_calls), fact("Tokens", compact(s.tokens)),
        s.tts_provider ? fact("TTS", `${s.tts_provider}${s.tts_fallbacks ? `, ${s.tts_fallbacks} fallbacks` : ""}`) : null),
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Masked user text"), h("span", { class: "hint" }, "after privacy-filter; never the raw words")),
        h("div", { class: "body" }, s.holdout ? h("p", { class: "muted" }, "A holdout eval case: its words are not shown (no-overfitting rule).")
          : s.text ? h("div", { class: "text-block" }, s.text) : h("p", { class: "muted" }, "No text in the trace: privacy-filter did not fully run, or the turn was spoken (lengths only)."))),
      failures.length ? h("section", { class: "panel" }, h("header", null, h("h2", null, "What went wrong")), h("div", { class: "body" }, h("ul", { class: "list" }, failures))) : null,
      h("div", { class: "grid g-main" },
        h("section", { class: "panel" }, h("header", null, h("h2", null, "Spans"), h("span", { class: "hint" }, `${rec.spans.length} spans, ${ms(rec.total_ms)}`)), h("div", { class: "body flush" }, wf.el)),
        h("section", { class: "panel" }, h("header", null, h("h2", null, "Selected span")), side)),
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Record"), h("span", { class: "hint" }, "the JSONL line(s) as written, phases merged")),
        h("div", { class: "body" }, json(rec, { open: 1 })))));
  }).catch((e: unknown) => {
    root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, e instanceof ApiError && e.status === 404 ? "This trace is not in the index" : "Could not load the trace"),
      h("p", null, e instanceof ApiError && e.status === 404 ? "It may be older than the indexed range, or the id is wrong." : "Is the devdash backend running?"),
      h("a", { class: "btn", href: href("/traces") }, "Back to traces")));
  });

  return { destroy() { if (onKey) document.removeEventListener("keydown", onKey); } };
}
