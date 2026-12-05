import "@css-voicebot/ui-design-token/css";
import "./styles/theme.css";
import "./styles/app.css";

import { icon } from "./components/icons.ts";
import { isDrawerOpen } from "./components/drawer.ts";
import { isPaletteOpen, openPalette, type Command } from "./components/palette.ts";
import { tableKey } from "./components/table.ts";
import { h } from "./lib/dom.ts";
import { navigate, route, setQuery, start, type Route } from "./lib/router.ts";
import { bindShell } from "./lib/shell.ts";
import { connect, on, onState } from "./lib/sse.ts";

// --- routes: one folder per view, loaded when first opened ---------------------------------------------------
route("/", "overview", () => import("./views/overview/index.ts"));
route("/traces", "traces", () => import("./views/traces/index.ts"));
route("/traces/:id", "trace", () => import("./views/trace/index.ts"));
route("/sessions", "sessions", () => import("./views/sessions/index.ts"));
route("/sessions/:id", "session", () => import("./views/sessions/detail.ts"));
route("/evals", "evals", () => import("./views/evals/index.ts"));
route("/evals/run/:id", "eval-run", () => import("./views/evals/run.ts"));
route("/evals/compare", "eval-compare", () => import("./views/evals/compare.ts"));
route("/errors", "errors", () => import("./views/errors/index.ts"));
route("/logs", "logs", () => import("./views/logs/index.ts"));
route("/stats", "stats", () => import("./views/stats/index.ts"));
route("/config", "config", () => import("./views/config/index.ts"));
route("/plan", "plan", () => import("./views/plan/index.ts"));

interface NavItem { path: string; label: string; icon: string; names: string[]; key: string }
const NAV: { group: string; items: NavItem[] }[] = [
  { group: "Monitor", items: [
    { path: "/", label: "Overview", icon: "overview", names: ["overview"], key: "o" },
    { path: "/traces", label: "Traces", icon: "traces", names: ["traces", "trace"], key: "t" },
    { path: "/sessions", label: "Sessions", icon: "sessions", names: ["sessions", "session"], key: "s" },
    { path: "/errors", label: "Errors", icon: "errors", names: ["errors"], key: "e" },
    { path: "/logs", label: "Logs", icon: "logs", names: ["logs"], key: "l" },
    { path: "/stats", label: "Stats", icon: "stats", names: ["stats"], key: "a" },
  ] },
  { group: "Quality", items: [
    { path: "/evals", label: "Evals", icon: "evals", names: ["evals", "eval-run", "eval-compare"], key: "v" },
  ] },
  { group: "Project", items: [
    { path: "/config", label: "Config & versions", icon: "config", names: ["config"], key: "c" },
    { path: "/plan", label: "Plan", icon: "plan", names: ["plan"], key: "p" },
  ] },
];
const RANGES: [string, string][] = [["15m", "15m"], ["1h", "1h"], ["6h", "6h"], ["24h", "24h"], ["7d", "7d"], ["all", "All"]];

// --- shell ---------------------------------------------------------------------------------------------------
const app = document.getElementById("app") as HTMLElement;
const title = h("h1", { "aria-live": "polite" });
const content = h("main", { class: "content", id: "content", tabindex: "-1" });
const errBadge = h("span", { class: "badge", hidden: true });
let liveErrors = 0;

const links = new Map<NavItem, HTMLAnchorElement>();
const rail = h("nav", { class: "rail", "aria-label": "Views" },
  h("div", { class: "rail-brand" }, h("img", { src: "/favicon.svg", alt: "" }), h("div", null, h("strong", null, "devdash"), h("span", null, "CSS voicebot"))),
  NAV.map((g) => [h("div", { class: "rail-group" }, g.group), g.items.map((it) => {
    const a = h("a", { href: `#${it.path}`, title: `${it.label} (g ${it.key})` }, icon(it.icon), h("span", { class: "label" }, it.label), it.path === "/errors" ? errBadge : null);
    a.addEventListener("click", (e) => { e.preventDefault(); navigate(it.path); });
    links.set(it, a);
    return a;
  })]),
  h("div", { class: "rail-foot" }, h("div", null, h("kbd", null, "⌘K"), " jump anywhere"), h("div", null, h("kbd", null, "/"), " search  ", h("kbd", null, "j"), h("kbd", null, "k"), " move"), h("div", null, h("kbd", null, "g"), " then a letter: go")));

const rangeSeg = h("div", { class: "seg", role: "group", "aria-label": "Time range" });
const renderRange = (r: Route) => {
  const cur = r.query.get("range") || localStorage.getItem("devdash.range") || "24h";
  rangeSeg.replaceChildren(...RANGES.map(([v, label]) => {
    const b = h("button", { type: "button", "aria-pressed": v === cur ? "true" : "false", "data-range": v }, label);
    b.addEventListener("click", () => { localStorage.setItem("devdash.range", v); setQuery({ range: v }); });
    return b;
  }));
};
const live = h("span", { class: "live", "data-state": "connecting", role: "status" }, h("i"), h("span", null, "Connecting"));
onState((st) => {
  live.dataset.state = st;
  (live.lastChild as HTMLElement).textContent = st === "live" ? "Live" : st === "down" ? "Offline" : "Reconnecting";
});
const themeBtn = h("button", { class: "btn ghost", type: "button", "aria-label": "Switch theme" });
const renderTheme = () => themeBtn.replaceChildren(icon(document.documentElement.dataset.theme === "dark" ? "sun" : "moon"));
const toggleTheme = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("devdash.theme", next);
  renderTheme();
};
themeBtn.addEventListener("click", toggleTheme);
renderTheme();
const paletteBtn = h("button", { class: "btn palette-btn", type: "button", "aria-label": "Open the command palette" }, h("span", { class: "row" }, icon("search"), h("span", { class: "label" }, "Search or jump to")), h("kbd", null, "⌘K"));
paletteBtn.addEventListener("click", () => openPalette(commands()));
const shell = h("div", { class: "shell", "data-rail": localStorage.getItem("devdash.rail") || "open" },
  rail,
  h("div", { class: "main" }, h("header", { class: "topbar" }, title, h("span", { class: "spacer" }), paletteBtn, rangeSeg, live, themeBtn), content));
app.appendChild(shell);
bindShell(title, content);

function commands(): Command[] {
  const views = NAV.flatMap((g) => g.items).map((it) => ({ id: it.path, label: `Go to ${it.label}`, hint: `g ${it.key}`, icon: it.icon, run: () => navigate(it.path) }));
  return [
    ...views,
    { id: "theme", label: "Switch light / dark theme", icon: "moon", run: toggleTheme },
    { id: "rail", label: "Collapse or expand the sidebar", icon: "menu", run: () => { const v = shell.dataset.rail === "collapsed" ? "open" : "collapsed"; shell.dataset.rail = v; localStorage.setItem("devdash.rail", v); } },
    { id: "errors-only", label: "Traces with an error or a degraded result", icon: "errors", run: () => navigate("/traces", { status: "failed" }) },
    { id: "slow", label: "Slow traces (over 20 s)", icon: "traces", run: () => navigate("/traces", { min_ms: "20000", sort: "total_ms" }) },
    { id: "live", label: "Live traces only (no eval runs)", icon: "traces", run: () => navigate("/traces", { source: "live" }) },
    { id: "compare", label: "Compare the two latest eval runs", icon: "compare", run: () => navigate("/evals/compare") },
    ...RANGES.map(([v, label]) => ({ id: `range-${v}`, label: `Time range: ${label}`, icon: "stats", run: () => { localStorage.setItem("devdash.range", v); setQuery({ range: v }); } })),
  ];
}

// --- keyboard ------------------------------------------------------------------------------------------------
let gPending = 0;
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    openPalette(commands());
    return;
  }
  const t = e.target as HTMLElement;
  const typing = t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName);
  if (typing || e.metaKey || e.ctrlKey || e.altKey || isPaletteOpen() || isDrawerOpen()) return;
  if (e.key === "/") {
    const search = document.querySelector<HTMLInputElement>("[data-search]");
    if (search) { e.preventDefault(); search.focus(); search.select(); }
    return;
  }
  if (gPending && Date.now() - gPending < 1200) {
    gPending = 0;
    const item = NAV.flatMap((g) => g.items).find((it) => it.key === e.key);
    if (item) { e.preventDefault(); navigate(item.path); }
    return;
  }
  if (e.key === "g") { gPending = Date.now(); return; }
  tableKey(e);
});

// --- live ----------------------------------------------------------------------------------------------------
connect();
on("trace", (row) => {
  if (row.status === "error") {
    liveErrors++;
    errBadge.textContent = String(liveErrors);
    errBadge.hidden = false;
  }
});

start(content, (r) => {
  for (const [it, a] of links) {
    if (it.names.includes(r.name)) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  if (r.name === "errors") { liveErrors = 0; errBadge.hidden = true; }
  renderRange(r);
});
