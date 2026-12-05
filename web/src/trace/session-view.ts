/** The turns of one conversation (GET /v1/traces?session_id=, newest first), each a link that opens its waterfall.
 * Real links (`?trace_id=…&session_id=…`): they work with the keyboard, in a new tab and without script. */

import { traceViewUrl } from "../api/client";
import type { SessionTraces, TraceSummary } from "../api/types";
import { h } from "../ui/dom";
import { clock, ms, text } from "./text";

export interface SessionView {
  root: HTMLElement;
  /** mark the open turn (aria-current) */
  select(traceId: string | null): void;
}

export function sessionView(list: SessionTraces, open: (traceId: string) => void): SessionView {
  const links = new Map<string, HTMLAnchorElement>();
  const items = list.traces.map((t) => {
    const a = turnLink(t, list.session_id);
    a.addEventListener("click", (e) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();  // same page: open without a reload (history keeps the address)
      open(t.trace_id);
    });
    links.set(t.trace_id, a);
    return h("li", { class: "turn-list__item" }, a);
  });
  const root = h("nav", { class: "trace-session", "aria-labelledby": "session-title" },
    h("h2", { class: "trace-session__title", id: "session-title" }, text.turns),
    h("p", { class: "trace-session__id" }, `${text.session} `, h("code", {}, list.session_id)),
    items.length ? h("ol", { class: "turn-list" }, ...items) : h("p", { class: "trace-empty" }, text.turnsEmpty));
  return {
    root,
    select(traceId) {
      for (const [id, a] of links) {
        if (id === traceId) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      }
    },
  };
}

function turnLink(t: TraceSummary, sessionId: string): HTMLAnchorElement {
  const badge = (value: string | null, cls: string) => (value ? h("span", { class: `css-badge ${cls}` }, value) : null);
  return h("a", { class: "turn-list__link", href: traceViewUrl(t.trace_id, sessionId), "data-trace-id": t.trace_id },
    h("span", { class: "turn-list__top" },
      h("time", { datetime: t.started_at, title: t.started_at }, clock(t.started_at)),
      t.input_mode ? h("span", { class: "turn-list__mode" }, t.input_mode) : null,
      h("span", { class: "turn-list__ms" }, ms(t.total_ms))),
    h("span", { class: "turn-list__badges" },
      badge(t.verdict, t.verdict === "PASS" ? "css-badge--info" : "css-badge--warning"),
      badge(t.label, "css-badge--ai"),
      badge(t.template ? `${text.template}: ${t.template}` : null, "css-badge--warning"),
      h("span", { class: `css-badge ${t.ok ? "css-badge--success" : "css-badge--error"}` }, t.ok ? text.ok : text.failed)),
    h("span", { class: "turn-list__phase" }, t.phase));
}
