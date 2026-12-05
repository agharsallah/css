/** One conversation: its turns in order with their labels, the memory hints the trace holds (slots the model filled,
 * the calculator's inputs, a pending question, retrieved pages) and a link to each turn's trace. */

import { icon } from "../../components/icons.ts";
import { pill, statusPill } from "../../components/pill.ts";
import { stepBar } from "../traces/index.ts";
import { get, type TraceRow } from "../../lib/api.ts";
import { h, type Child } from "../../lib/dom.ts";
import { compact, dateTime, ms, shortId, time } from "../../lib/format.ts";
import { href, type Route } from "../../lib/router.ts";
import { setTitle } from "../../lib/shell.ts";

type Turn = TraceRow & { hints: Record<string, unknown> };

function hints(hn: Record<string, unknown>): Child {
  const parts: Child[] = [];
  const list = (v: unknown) => (Array.isArray(v) ? v.map(String) : []);
  if (hn.understood) parts.push(h("span", null, "understood ", h("b", null, String(hn.understood))));
  if (list(hn.slots).length) parts.push(h("span", null, "slots ", list(hn.slots).map((x) => h("code", null, x)).flatMap((c) => [c, " "])));
  if (list(hn.calculator_inputs).length) parts.push(h("span", null, "calculator ", list(hn.calculator_inputs).map((x) => h("code", null, x)).flatMap((c) => [c, " "])));
  if (hn.pending_question) parts.push(h("span", null, "pending question ", h("b", null, String(hn.pending_question))));
  if (hn.additional_bill) parts.push(h("span", null, "additional bill"));
  if (hn.retrieved !== undefined && hn.retrieved !== null) parts.push(h("span", null, `${hn.retrieved} passages${hn.pages ? ` from ${hn.pages} pages` : ""}`));
  if (hn.template_key) parts.push(h("span", null, "template ", h("code", null, String(hn.template_key))));
  if (hn.history !== undefined) parts.push(h("span", { class: "muted" }, `guard saw ${hn.history} earlier messages`));
  return parts.length ? h("div", { class: "row muted", style: { gap: "var(--css-space-4)" } }, parts) : null;
}

export function mount(root: HTMLElement, route: Route) {
  const id = route.params.id ?? "";
  setTitle(shortId(id, 28), h("a", { href: href("/sessions") }, "Sessions"));
  root.append(h("div", { class: "skeleton", style: { height: "10rem" } }));
  get<{ session_id: string; source: string; holdout: boolean; turns: Turn[] }>(`/traces/sessions/${encodeURIComponent(id)}`).then((s) => {
    const first = s.turns[0];
    const last = s.turns[s.turns.length - 1];
    const failed = s.turns.filter((t) => t.status !== "ok").length;
    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "kpis" },
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Turns"), h("span", { class: "v" }, String(s.turns.length)), h("span", { class: "d" }, `${dateTime(first?.started_ms)} to ${time(last?.started_ms)}`)),
        h("div", { class: "kpi", "data-tone": failed ? "err" : null }, h("span", { class: "k" }, "Failed or degraded"), h("span", { class: "v" }, String(failed))),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Time in the chain"), h("span", { class: "v" }, ms(s.turns.reduce((a, t) => a + t.total_ms, 0)))),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Apertus tokens"), h("span", { class: "v" }, compact(s.turns.reduce((a, t) => a + t.tokens, 0)))),
        h("div", { class: "kpi" }, h("span", { class: "k" }, "Source"), h("span", { class: "v", style: { fontSize: "1rem" } }, s.source), h("span", { class: "d" }, s.holdout ? "holdout case: text hidden" : last?.dialect ?? last?.locale ?? ""))),
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Conversation"), h("span", { class: "hint" }, "masked user text, labels and memory hints per turn")),
        h("div", { class: "body timeline" }, s.turns.map((t, i) => h("article", { class: "turn" },
          h("div", { class: "idx" }, `#${i + 1}`),
          h("div", { class: "stack", style: { gap: "var(--css-space-2)" } },
            h("div", { class: "row between" },
              h("div", { class: "row" }, statusPill(t.status), pill(t.verdict ?? "–"), pill(t.label ?? "–"), t.template ? pill(`template ${t.template}`, "mute") : null, h("span", { class: "muted" }, `${time(t.started_ms)}, ${t.input_mode ?? ""} ${t.dialect ?? t.locale ?? ""}`)),
              h("div", { class: "row" }, h("span", { style: { width: "6rem", display: "inline-block" } }, stepBar(t)), h("span", { class: "muted" }, ms(t.total_ms)), h("a", { class: "btn ghost", href: href(`/traces/${encodeURIComponent(t.trace_id)}`) }, "Trace", icon("chevronRight")))),
            s.holdout ? h("div", { class: "muted" }, "holdout case: text hidden") : t.text ? h("div", { class: "text-block" }, t.text) : h("div", { class: "muted" }, "no text logged"),
            hints(t.hints),
            t.failures.length || t.errors.length ? h("div", { class: "row" }, [...t.failures, ...t.errors].map((f) => pill(f, "err"))) : null)))))));
  }).catch(() => root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "Unknown session"), h("p", null, "It is not in the indexed traces."), h("a", { class: "btn", href: href("/sessions") }, "Back to sessions"))));
}
