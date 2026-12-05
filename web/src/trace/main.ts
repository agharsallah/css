/** trace.html: the audit view of the app's turns (E2E_PLAN.md Step 6).
 *
 *   ?trace_id=<id>     one turn: what it was and its waterfall (GET /api/v1/traces/{id})
 *   ?session_id=<id>   the conversation's turns, newest first (GET /api/v1/traces?session_id=); one opens on click
 *
 * Both together: the list with that turn open (the app's "Details" link). Opening a turn from the list keeps the
 * page (history.pushState); Back goes to the previous turn. Same tokens and API client as the app.
 */

import "@css-voicebot/ui-design-token/css";
import "@css-voicebot/ui-design-token/css/base";
import "@css-voicebot/ui-design-token/css/components";
import "./trace.css";

import faviconUrl from "@css-voicebot/ui-design-token/assets/brand/css-favicon.svg?url";
import logoUrl from "@css-voicebot/ui-design-token/assets/brand/css-logo.svg?url";

import { OrchestratorClient, traceViewUrl } from "../api/client";
import { ApiFailure, isAbort } from "../api/errors";
import { failureMessage } from "../api/messages";
import { h } from "../ui/dom";
import { sessionView, type SessionView } from "./session-view";
import { text } from "./text";
import { turnView } from "./turn-view";

const LANGUAGE = "de";
const api = new OrchestratorClient();

document.head.append(h("link", { rel: "icon", type: "image/svg+xml", href: faviconUrl }));
document.title = text.title;

const sessionBox = h("aside", { class: "trace-page__session", "aria-busy": "false" });
const turnBox = h("div", { class: "trace-page__turn", "aria-live": "polite", "aria-busy": "false" });
document.querySelector("#app")!.append(
  h("header", { class: "trace-header" },
    h("img", { class: "trace-header__logo", src: logoUrl, alt: "CSS" }),
    h("h1", { class: "trace-header__title" }, text.title),
    h("a", { class: "css-btn css-btn--small css-btn--secondary trace-header__back", href: "./" }, text.back)),
  h("main", { class: "trace-page" }, sessionBox, turnBox));

let session: { id: string; view: SessionView } | null = null;
let sessionWanted: string | null = null;
let turnLoad: AbortController | null = null;

function params(): { traceId: string | null; sessionId: string | null } {
  const q = new URLSearchParams(location.search);
  return { traceId: q.get("trace_id") || null, sessionId: q.get("session_id") || null };
}

/** A message in place of a view: the reason, never an English error string or a stack trace. */
function notice(textValue: string, kind: "info" | "error" = "info"): HTMLElement {
  return h("p", { class: `css-alert ${kind === "error" ? "css-alert--error" : "css-alert--info"} trace-notice`,
                  role: kind === "error" ? "alert" : "status" }, textValue);
}

function failureText(e: unknown, notFound: string): string {
  if (e instanceof ApiFailure && e.detail.status === 404) return notFound;
  return failureMessage(e instanceof ApiFailure ? e.code : "service_unavailable", LANGUAGE).display;
}

async function showTurn(traceId: string, { focus }: { focus: boolean }): Promise<void> {
  turnLoad?.abort();
  const ctrl = new AbortController();
  turnLoad = ctrl;
  session?.view.select(traceId);
  turnBox.setAttribute("aria-busy", "true");
  turnBox.replaceChildren(notice(text.loading));
  try {
    const record = await api.trace(traceId, ctrl.signal);
    if (ctrl.signal.aborted) return;
    turnBox.replaceChildren(turnView(record));
    if (focus) turnBox.querySelector<HTMLElement>("#turn-title")?.focus();
    // opened without its conversation (an old link): list the conversation's turns too
    if (!sessionWanted && record.session_id) void showSession(record.session_id, traceId);
  } catch (e) {
    if (isAbort(e) || ctrl.signal.aborted) return;
    turnBox.replaceChildren(notice(failureText(e, text.notFound), "error"));
  } finally {
    if (turnLoad === ctrl) turnBox.setAttribute("aria-busy", "false");
  }
}

async function showSession(sessionId: string, openTraceId: string | null): Promise<void> {
  if (session?.id === sessionId) {
    session.view.select(openTraceId);
    return;
  }
  if (sessionWanted === sessionId) return;  // already on its way
  sessionWanted = sessionId;
  sessionBox.setAttribute("aria-busy", "true");
  sessionBox.replaceChildren(notice(text.turnsLoading));
  try {
    const list = await api.traces(sessionId);
    const view = sessionView(list, (traceId) => {
      history.pushState(null, "", traceViewUrl(traceId, sessionId));
      void showTurn(traceId, { focus: true });
    });
    session = { id: sessionId, view };
    view.select(params().traceId);
    sessionBox.replaceChildren(view.root);
  } catch (e) {
    sessionBox.replaceChildren(notice(failureText(e, text.listUnavailable), "error"));
  } finally {
    sessionBox.setAttribute("aria-busy", "false");
  }
}

function render(focus: boolean): void {
  const { traceId, sessionId } = params();
  document.body.dataset.view = traceId ? "turn" : sessionId ? "session" : "empty";
  if (sessionId) void showSession(sessionId, traceId);
  if (traceId) void showTurn(traceId, { focus });
  else turnBox.replaceChildren(notice(sessionId ? text.pick : text.noParams));
}

window.addEventListener("popstate", () => render(true));
render(false);
