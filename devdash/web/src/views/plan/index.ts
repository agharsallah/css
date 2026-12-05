/** Plan: E2E_PLAN.md read-only. The status of each step, the loop limits, the run log and the decisions. */

import { json } from "../../components/drawer.ts";
import { icon } from "../../components/icons.ts";
import { pill } from "../../components/pill.ts";
import { get, type PlanData } from "../../lib/api.ts";
import { h, richText } from "../../lib/dom.ts";
import { type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";

function table(rows: Record<string, string>[]): HTMLElement {
  const cols = Object.keys(rows[0] ?? {});
  return h("div", { class: "t-scroll" }, h("table", { class: "t" },
    h("thead", null, h("tr", null, cols.map((c) => h("th", null, c)))),
    h("tbody", null, rows.map((r) => h("tr", null, cols.map((c) => h("td", null, richText(r[c] ?? ""))))))));
}

export function mount(root: HTMLElement, _route: Route) {
  setLayout("padded");
  setTitle("Plan");
  root.append(h("div", { class: "skeleton", style: { height: "12rem" } }));
  let alive = true;
  void get<PlanData>("/plan").then((p) => {
    if (!alive) return;
    if (p.missing) {
      root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "No plan file"), h("p", null, `devdash reads ${p.missing} (DEVDASH_PLAN_FILE).`)));
      return;
    }
    const done = p.status.filter((s) => s.state === "done").length;
    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "row between" }, h("h2", null, p.title ?? "Plan"), h("span", { class: "muted" }, `${done} of ${p.status.length} steps done`)),
      h("div", { class: "steps", role: "list" }, p.status.map((s) => h("div", { class: "step-box", "data-state": s.state, role: "listitem" },
        h("span", { class: "muted" }, `Step ${s.step}`), h("span", { class: "strong" }, s.title), pill(s.state, s.state === "done" ? "ok" : s.state === "blocked" ? "warn" : "mute")))),
      h("div", { class: "grid g-main" },
        h("section", { class: "panel" }, h("header", null, h("h2", null, "Steps")), h("div", { class: "body stack" }, p.steps.map((s) =>
          h("details", { open: s.state !== "done" ? true : null },
            h("summary", { class: "row" }, h("span", { class: "strong" }, `Step ${s.step}: ${s.title}`), s.state ? pill(s.state, s.state === "done" ? "ok" : s.state === "blocked" ? "warn" : "mute") : null),
            s.goal ? h("p", null, richText(s.goal)) : null,
            s.notes.length ? h("ul", { class: "list" }, s.notes.map((n) => h("li", null, richText(n)))) : h("p", { class: "muted" }, "No notes yet."))))),
        h("section", { class: "panel" }, h("header", null, h("h2", null, "Loop limits"), h("span", { class: "hint" }, icon("bolt"))), h("div", { class: "body" }, Object.keys(p.limits).length ? json(p.limits, { open: 2 }) : h("p", { class: "muted" }, "None set.")))),
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Run log")), h("div", { class: "body flush" }, p.run_log.length ? table(p.run_log) : h("p", { class: "muted", style: { padding: "var(--css-space-3)" } }, "Empty."))),
      h("section", { class: "panel" }, h("header", null, h("h2", null, "Decisions")), h("div", { class: "body flush" }, p.decisions.length ? table(p.decisions) : h("p", { class: "muted", style: { padding: "var(--css-space-3)" } }, "Empty.")))));
  }).catch(() => root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "Could not load the plan"))));
  return { destroy() { alive = false; } };
}
