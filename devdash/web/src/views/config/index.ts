/** Config and versions: what is running and from which commit. Git, services and their health endpoints, prompt
 * versions (manifest against what answer-engine reports live), the judge and its calibration, feature flags from
 * /health, locales, reviewed responses, devdash's own settings and the state of each data source. */

import { json } from "../../components/drawer.ts";
import { pill } from "../../components/pill.ts";
import { get, type ConfigData, type GitData, type Health } from "../../lib/api.ts";
import { h, type Child } from "../../lib/dom.ts";
import { ago, dateTime, ms } from "../../lib/format.ts";
import { href, type Route } from "../../lib/router.ts";
import { setLayout, setTitle } from "../../lib/shell.ts";

function panel(title: string, hint: Child, body: Child, id?: string): HTMLElement {
  return h("section", { class: "panel", id }, h("header", null, h("h2", null, title), hint ? h("span", { class: "hint" }, hint) : null), h("div", { class: "body" }, body));
}

function val(v: unknown): Child {
  if (v === null || v === undefined) return h("span", { class: "muted" }, "not reported");
  if (typeof v === "boolean") return pill(v ? "yes" : "no", v ? "ok" : "warn");
  if (typeof v === "object") return h("code", null, JSON.stringify(v));
  return String(v);
}

export function mount(root: HTMLElement, _route: Route) {
  setLayout("padded");
  setTitle("Config & versions");
  root.append(h("div", { class: "skeleton", style: { height: "14rem" } }));
  let alive = true;
  void Promise.all([
    get<ConfigData>("/config").catch(() => null),
    get<GitData>("/git").catch(() => null),
    get<Health>("/health").catch(() => null),
  ]).then(([cfg, git, health]) => {
    if (!alive) return;
    if (!cfg) {
      root.replaceChildren(h("div", { class: "empty-state" }, h("h3", null, "Could not load the configuration"), h("p", null, "Is the devdash backend running?")));
      return;
    }
    const ae = cfg.prompts.answer_engine;
    const drift = ae.live_version && ae.version && ae.live_version !== ae.version;
    const judge = cfg.prompts.judge;

    root.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "grid g2" },
        panel("Git", git?.branch ? `branch ${git.branch}` : null, git && git.available !== false ? h("div", { class: "stack" },
          h("dl", { class: "kv" },
            h("dt", null, "Commit"), h("dd", { class: "mono" }, git.commit ?? "–"),
            h("dt", null, "Working tree"), h("dd", null, git.dirty ? pill(`${git.dirty} changed files`, "warn") : pill("clean", "ok"))),
          h("table", { class: "t" }, h("tbody", null, (git.commits ?? []).slice(0, 12).map((c) => h("tr", null,
            h("td", { class: "mono muted nowrap" }, c.hash.slice(0, 7)), h("td", null, c.subject), h("td", { class: "muted nowrap" }, ago(Date.parse(c.date)))))))) : h("p", { class: "muted" }, "Not a git checkout, or git is not available.")),
        panel("Prompt versions", null, h("div", { class: "stack" },
          drift ? h("div", { class: "callout", "data-tone": "warn" }, `answer-engine runs prompt ${ae.live_version}, the manifest says ${ae.version}: restart answer-engine to load the new prompts.`) : null,
          h("dl", { class: "kv" },
            h("dt", null, "answer-engine manifest"), h("dd", null, h("code", null, ae.version ?? "–"), h("span", { class: "muted" }, ` ${ae.file}`)),
            h("dt", null, "answer-engine live"), h("dd", null, ae.live_version ? h("code", null, ae.live_version) : h("span", { class: "muted" }, "not reported (service down?)")),
            h("dt", null, "guardrails prompt"), h("dd", null, h("code", null, cfg.prompts.guardrails.hash ?? "–"), h("span", { class: "muted" }, ` ${cfg.prompts.guardrails.file}`)),
            h("dt", null, "Judge prompt"), h("dd", null, h("code", null, judge.version ?? "–"), h("span", { class: "muted" }, ` ${judge.file}`)),
            h("dt", null, "Judge calibration"), h("dd", null, judge.calibration
              ? [pill(judge.calibration.passed ? "passed" : "failed", judge.calibration.passed ? "ok" : "err"), ` mean ${judge.calibration.mean?.toFixed(2) ?? "–"} `, judge.calibration.matches_current ? h("span", { class: "muted" }, "for this prompt") : pill("calibrated on another prompt version", "warn"), " ", h("a", { href: href(`/evals/run/${encodeURIComponent(judge.calibration.id)}`) }, "open")]
              : h("span", { class: "muted" }, "no calibration run found"))),
          h("details", null, h("summary", null, "Prompt files per answer-engine step"),
            h("table", { class: "t" }, h("tbody", null, Object.entries(ae.steps).flatMap(([step, files]) => files.map((f, i) => h("tr", null,
              h("td", { class: i ? "" : "strong" }, i ? "" : step), h("td", { class: "mono" }, f.file), h("td", { class: "mono muted" }, f.templated ? "per language" : f.hash ?? "missing")))))))))),
      panel("Services", "health endpoints only, polled by devdash", h("table", { class: "t" },
        h("thead", null, h("tr", null, h("th", null, "Service"), h("th", null, "Role"), h("th", null, "Health check"), h("th", null, "Status"), h("th", { class: "num" }, "Answered in"), h("th", null, "Breaker"), h("th", null, "Up since"))),
        h("tbody", null, cfg.services.map((s) => {
          const hs = health?.services[s.name];
          return h("tr", null, h("td", { class: "strong" }, s.label), h("td", { class: "muted" }, s.role), h("td", { class: "mono" }, `${s.url}${s.health_path}`),
            h("td", null, pill(hs?.status ?? "unknown")), h("td", { class: "num" }, ms(hs?.ms ?? null)),
            h("td", null, hs?.breaker ? pill(hs.breaker.state) : h("span", { class: "muted" }, "–")), h("td", { class: "muted" }, hs?.up_since ? dateTime(hs.up_since) : "–"));
        })))),
      h("div", { class: "grid g2" },
        panel("Feature flags and models", "as the services report them in /health", h("dl", { class: "kv" }, Object.entries(cfg.features).flatMap(([k, v]) => [h("dt", null, k.replace(/_/g, " ")), h("dd", null, val(v))]))),
        panel("Orchestrator /v1/config", null, cfg.orchestrator ? json(cfg.orchestrator, { open: 2 }) : h("p", { class: "muted" }, "The orchestrator did not answer."))),
      panel("Locales", "config/locales.yaml through css_config", h("table", { class: "t" },
        h("thead", null, h("tr", null, h("th", null, "Code"), h("th", null, "Id"), h("th", null, "Label"), h("th", null, "Language"), h("th", null, "Kind"), h("th", null, "Safe fallback"))),
        h("tbody", null, cfg.locales.map((l) => h("tr", null, h("td", { class: "mono" }, l.code), h("td", null, l.id), h("td", null, l.label), h("td", null, l.language), h("td", null, l.kind), h("td", { class: "mono muted" }, l.safe_fallback ?? "–")))))),
      h("div", { class: "grid g2" },
        panel("Reviewed responses", `config/responses.yaml, version ${cfg.responses.version}`, h("div", { class: "stack" },
          h("p", { class: "muted" }, `Languages ${cfg.responses.languages.join(", ")}; default ${cfg.responses.default_language}; fallback key ${cfg.responses.fallback}.`),
          h("table", { class: "t" }, h("tbody", null, cfg.responses.entries.map((e) => h("tr", null, h("td", { class: "mono" }, e.key), h("td", null, e.behaviour ? pill(e.behaviour) : h("span", { class: "muted" }, "–")))))))),
        panel("devdash", "its settings (DEVDASH_*) and data sources", h("div", { class: "stack" },
          h("dl", { class: "kv" }, Object.entries(cfg.devdash).flatMap(([k, v]) => [h("dt", null, k.replace(/_/g, " ")), h("dd", { class: "mono" }, val(v))])),
          h("table", { class: "t" }, h("thead", null, h("tr", null, h("th", null, "Source"), h("th", null, "Last refresh"), h("th", null, "Error"))),
            h("tbody", null, cfg.sources.map((s) => h("tr", null, h("td", { class: "strong" }, String(s.name)), h("td", { class: "muted" }, s.last_refresh ? ago((s.last_refresh as number) * 1000) : "–"), h("td", null, s.error ? h("span", { style: { color: "var(--err)" } }, String(s.error)) : h("span", { class: "muted" }, "none")))))))))));
  });
  return { destroy() { alive = false; } };
}
