/** Logs, like a Railway / Vercel log stream: every service's log file (logs/<service>.log) in one stream, filtered by
 * service, level and text, following new lines live. Tracebacks fold under their line. */

import { icon } from "../../components/icons.ts";
import { get, sinceOf, type LogLine } from "../../lib/api.ts";
import { debounce, h } from "../../lib/dom.ts";
import { num } from "../../lib/format.ts";
import { setQuery, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";
import { on } from "../../lib/sse.ts";

const LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"];
const MAX = 3000;
const TF = new Intl.DateTimeFormat("de-CH", { hour: "2-digit", minute: "2-digit", second: "2-digit", fractionalSecondDigits: 3 } as Intl.DateTimeFormatOptions);

function row(l: LogLine): HTMLElement {
  const lvl = l.level.toUpperCase();
  const line = h("div", { class: "tr", "data-level": lvl, "data-service": l.service, style: { position: "static", height: "auto", minHeight: "1.5rem", alignItems: "start", cursor: l.traceback.length ? "pointer" : "default" } },
    h("span", { class: "td muted" }, l.ts_ms ? TF.format(new Date(l.ts_ms)) : ""),
    h("span", { class: `td lvl-${lvl}` }, lvl),
    h("span", { class: "td", title: l.service }, l.service),
    h("span", { class: "td", style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, l.message, l.traceback.length ? h("span", { class: "muted" }, `  (${l.traceback.length} lines of traceback)`) : null));
  if (l.traceback.length) {
    let tb: HTMLElement | null = null;
    line.addEventListener("click", () => {
      if (tb) { tb.remove(); tb = null; return; }
      tb = h("div", { class: "text-block", style: { margin: "0 var(--css-space-5) var(--css-space-2) 18.5rem" } }, l.traceback.join("\n"));
      line.after(tb);
    });
  }
  return line;
}

export function mount(root: HTMLElement, route: Route) {
  setLayout("flush");
  setTitle("Logs");
  let query = route.query;
  let lines: LogLine[] = [];
  let follow = true;
  let services: string[] = [];
  let files: string[] = [];

  const search = h("input", { class: "input", type: "search", placeholder: "Search messages and exceptions", "aria-label": "Search the logs", value: query.get("q") ?? "", "data-search": "true" });
  search.addEventListener("input", debounce(() => setQuery({ q: search.value.trim() || null }), 250));
  const svcSel = h("select", { class: "input", "aria-label": "Service" });
  svcSel.addEventListener("change", () => setQuery({ service: svcSel.value || null }));
  const lvlSeg = h("div", { class: "seg", role: "group", "aria-label": "Minimum level" });
  const followBtn = h("button", { class: "btn ghost", type: "button", "aria-pressed": "true", title: "Keep the newest line in view" });
  followBtn.addEventListener("click", () => { follow = !follow; renderFollow(); if (follow) scrollEnd(); });
  const count = h("span", { class: "count" });
  const stream = h("div", { class: "table log", role: "log", "aria-live": "off", style: { overflow: "auto", flex: "1" } });
  const body = h("div");
  stream.append(h("div", { class: "thead", style: { gridTemplateColumns: "6.5rem 4.5rem 7rem 1fr" } }, h("span", null, "Time"), h("span", null, "Level"), h("span", null, "Service"), h("span", null, "Message")), body);
  root.append(h("div", { class: "filters", role: "search" }, h("span", { class: "search" }, icon("search"), search), svcSel, lvlSeg, followBtn, count), stream);

  const renderFollow = () => {
    followBtn.replaceChildren(icon(follow ? "pause" : "play"), follow ? "Following" : "Paused");
    followBtn.setAttribute("aria-pressed", String(follow));
  };
  const scrollEnd = () => requestAnimationFrame(() => { stream.scrollTop = stream.scrollHeight; });
  stream.addEventListener("scroll", () => {
    const atEnd = stream.scrollHeight - stream.scrollTop - stream.clientHeight < 40;
    if (follow !== atEnd) { follow = atEnd; renderFollow(); }
  });

  const renderControls = () => {
    const cur = query.get("service") ?? "";
    svcSel.replaceChildren(h("option", { value: "" }, "all services"), ...services.map((s) => h("option", { value: s, selected: s === cur }, s)));
    const lvl = (query.get("level") ?? "DEBUG").toUpperCase();
    lvlSeg.replaceChildren(...LEVELS.map((l) => h("button", { type: "button", "aria-pressed": l === lvl ? "true" : "false", onclick: () => setQuery({ level: l === "DEBUG" ? null : l }) }, l === "DEBUG" ? "All" : l === "WARNING" ? "Warning+" : l === "ERROR" ? "Errors" : "Info+")));
  };
  const matches = (l: LogLine) => {
    const svc = query.get("service");
    if (svc && !svc.split(",").includes(l.service)) return false;
    const min = LEVELS.indexOf((query.get("level") ?? "DEBUG").toUpperCase());
    const li = LEVELS.indexOf(l.level.toUpperCase() === "CRITICAL" ? "ERROR" : l.level.toUpperCase());
    if (li >= 0 && li < min) return false;
    const q = (query.get("q") ?? "").toLowerCase();
    return !q || l.message.toLowerCase().includes(q) || (l.exception ?? "").toLowerCase().includes(q);
  };
  const renderAll = () => {
    if (!lines.length) {
      body.replaceChildren(h("div", { class: "empty-state" },
        h("h3", null, files.length ? "No line matches" : "No log files yet"),
        files.length ? h("p", null, "Clear a filter or widen the time range.") : [
          h("p", null, "devdash tails one file per service: logs/<service>.log under the repo (DEVDASH_LOG_DIR)."),
          h("p", null, "Start a service with its output teed there, for example: uv run orchestrator serve 2>&1 | tee ../logs/orchestrator.log")]));
    } else body.replaceChildren(...lines.map(row));
    count.textContent = `${num(lines.length)} lines${files.length ? ` from ${files.length} files` : ""}`;
    if (follow) scrollEnd();
  };

  const load = async () => {
    search.value = document.activeElement === search ? search.value : query.get("q") ?? "";
    const data = await get<{ rows: LogLine[]; services: string[]; files: string[] }>("/logs", { since: sinceOf(query), service: query.get("service"), level: query.get("level"), q: query.get("q"), limit: 1500 })
      .catch(() => ({ rows: [], services: [], files: [] }));
    lines = data.rows;
    services = data.services;
    files = data.files;
    renderControls();
    renderAll();
  };
  renderFollow();
  void load();

  const off = on("log", (l) => {
    if (!services.includes(l.service)) { services = [...services, l.service].sort(); renderControls(); }
    if (!matches(l)) return;
    lines.push(l);
    if (lines.length > MAX) { lines.splice(0, lines.length - MAX); body.firstElementChild?.remove(); }
    if (lines.length === 1) renderAll();
    else body.appendChild(row(l));
    count.textContent = `${num(lines.length)} lines${files.length ? ` from ${files.length} files` : ""}`;
    if (follow) scrollEnd();
  });

  return {
    update(r: Route) { query = r.query; void load(); },
    destroy() { off(); },
  };
}
