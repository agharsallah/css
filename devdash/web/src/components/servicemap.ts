/** The architecture as a live map: browser (or an MCP client through mcp-server) -> orchestrator -> privacy-filter -> guardrails -> answer-engine ->
 * knowledge-api / Apertus, plus Speech-in, tts-api and sign-api. Nodes take their colour from /health (and the
 * orchestrator's breaker per service); edges carry the traffic and p95 of the selected range from the traces. A trace
 * arriving live runs along its path once. */

import type { Edge, Health, ServiceMap, TraceRow } from "../lib/api.ts";
import { s } from "../lib/dom.ts";
import { ms, num } from "../lib/format.ts";

interface NodeDef { id: string; label: string; sub: string; x: number; y: number; health?: string }

const W = 150;
const H = 46;
const NODES: NodeDef[] = [
  { id: "browser", label: "web app", sub: "browser :5180", x: 10, y: 110, health: "web" },
  { id: "mcp", label: "MCP clients", sub: "mcp-server :8090", x: 10, y: 210, health: "mcp" },
  { id: "orchestrator", label: "orchestrator", sub: ":8060", x: 215, y: 160, health: "orchestrator" },
  { id: "speech_in", label: "Speech-in", sub: ":8001", x: 445, y: 10, health: "speech_in" },
  { id: "privacy", label: "privacy-filter", sub: ":8010", x: 445, y: 70, health: "privacy" },
  { id: "guardrails", label: "guardrails", sub: ":8020", x: 445, y: 130, health: "guardrails" },
  { id: "answer", label: "answer-engine", sub: ":8040", x: 445, y: 190, health: "answer" },
  { id: "tts", label: "tts-api", sub: ":8000", x: 445, y: 250, health: "tts" },
  { id: "sign", label: "sign-api", sub: ":8050", x: 445, y: 310, health: "sign" },
  { id: "apertus", label: "Apertus", sub: "8B + 70B, CSCS", x: 690, y: 100 },
  { id: "knowledge", label: "knowledge-api", sub: ":8030 corpus", x: 690, y: 220, health: "knowledge" },
];
const PATH_OF_TRACE = ["orchestrator>privacy", "orchestrator>guardrails", "orchestrator>answer", "answer>knowledge", "answer>apertus"];

function anchor(n: NodeDef, side: "l" | "r"): [number, number] {
  return [side === "l" ? n.x : n.x + W, n.y + H / 2];
}

export function serviceMap(onNode: (id: string, healthName?: string) => void) {
  const svg = s("svg", { viewBox: "0 0 850 366", role: "img", "aria-label": "Service map of the voicebot" });
  const byId = new Map(NODES.map((n) => [n.id, n]));
  const edgeEls = new Map<string, { path: SVGPathElement; flow: SVGPathElement; label: SVGTextElement; title: SVGTitleElement }>();
  const edgeLayer = s("g");
  const nodeLayer = s("g");
  svg.append(edgeLayer, nodeLayer);

  const edgeKeys = ["browser>orchestrator", "mcp>orchestrator", "orchestrator>speech_in", "orchestrator>privacy", "orchestrator>guardrails", "orchestrator>answer", "orchestrator>tts", "orchestrator>sign", "answer>knowledge", "answer>apertus", "guardrails>apertus", "privacy>apertus"];
  for (const key of edgeKeys) {
    const [a, b] = key.split(">") as [string, string];
    const na = byId.get(a);
    const nb = byId.get(b);
    if (!na || !nb) continue;
    const back = nb.x < na.x || (a === "privacy" || a === "guardrails");
    const [x1, y1] = anchor(na, "r");
    const [x2, y2] = anchor(nb, "l");
    let d = `M${x1},${y1} C${x1 + 50},${y1} ${x2 - 50},${y2} ${x2},${y2}`;
    if (back) d = `M${x1},${y1} C${x1 + 60},${y1} ${x2 - 60},${y2} ${x2},${y2}`;
    const title = s("title", {}, key.replace(">", " to "));
    const path = s("path", { d, class: "edge" }, title);
    const flow = s("path", { d, class: "flow" });
    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2 + (a === "orchestrator" ? 0 : -4);
    const label = s("text", { x: a === "orchestrator" ? x2 - 8 : mx, y: a === "orchestrator" ? y2 - 6 : my - 4, class: "elabel", "text-anchor": a === "orchestrator" ? "end" : "middle" });
    edgeLayer.append(path, flow, label);
    edgeEls.set(key, { path, flow, label, title });
  }

  const nodeEls = new Map<string, { g: SVGGElement; sub: SVGTextElement; title: SVGTitleElement; fuse: SVGGElement }>();
  for (const n of NODES) {
    const title = s("title", {}, n.label);
    const sub = s("text", { x: n.x + 26, y: n.y + 33, class: "sub" }, n.sub);
    const fuse = s("g", { visibility: "hidden" }, s("rect", { x: n.x + W - 22, y: n.y - 7, width: 30, height: 14, rx: 7, class: "fuse" }), s("text", { x: n.x + W - 7, y: n.y + 3, "text-anchor": "middle", style: "font-size:9px;font-weight:700;fill:var(--panel)" }, "open"));
    const g = s("g", { class: "node", tabindex: "0", role: "button", "data-node": n.id, "aria-label": n.label },
      title,
      s("rect", { x: n.x, y: n.y, width: W, height: H, rx: 8 }),
      s("circle", { cx: n.x + 14, cy: n.y + 17, r: 4.5, class: "lamp" }),
      s("text", { x: n.x + 26, y: n.y + 20, class: "name" }, n.label),
      sub, fuse);
    g.addEventListener("click", () => onNode(n.id, n.health));
    g.addEventListener("keydown", (e) => { if ((e as KeyboardEvent).key === "Enter") onNode(n.id, n.health); });
    nodeLayer.appendChild(g);
    nodeEls.set(n.id, { g, sub, title, fuse });
  }

  const update = (health: Health | null, map: ServiceMap | null) => {
    for (const n of NODES) {
      const el = nodeEls.get(n.id);
      if (!el) continue;
      let status = "unknown";
      let sub = n.sub;
      let tip = n.label;
      if (n.id === "apertus" && health) {
        const svc = ["privacy", "guardrails", "answer"].map((k) => health.services[k]).filter(Boolean);
        const configured = svc.map((x) => x?.detail?.llm_configured).filter((v) => v !== undefined);
        status = !svc.length ? "unknown" : svc.every((x) => x?.status === "down") ? "unknown" : configured.some((v) => v === false) ? "degraded" : "ok";
        tip = "Apertus: configured in privacy-filter, guardrails and answer-engine (no health endpoint of its own)";
      } else if (n.health && health?.services[n.health]) {
        const h = health.services[n.health];
        if (h) {
          status = h.status;
          sub = `${n.sub}${h.ms !== null && h.ms !== undefined && h.status !== "down" ? `  ${h.ms} ms` : h.status === "down" ? "  down" : ""}`;
          tip = `${n.label}: ${h.status}${h.error ? ` (${h.error})` : ""}`;
          const br = h.breaker?.state;
          el.g.setAttribute("data-breaker", br ?? "closed");
          el.fuse.setAttribute("visibility", br === "open" || br === "half_open" ? "visible" : "hidden");
          if (br && br !== "closed") tip += `, breaker ${br}`;
        }
      }
      el.g.setAttribute("data-status", status);
      el.sub.textContent = sub;
      el.title.textContent = tip;
    }
    const edges = new Map<string, Edge>((map?.edges ?? []).map((e) => [`${e.from}>${e.to}`, e]));
    const maxCalls = Math.max(1, ...[...edges.values()].map((e) => e.calls));
    for (const [key, el] of edgeEls) {
      const e = edges.get(key);
      const calls = e?.calls ?? 0;
      const hot = !!e && e.errors > 0 && e.errors / Math.max(1, e.calls) >= 0.01; // red from 1 % of calls failing
      el.path.setAttribute("class", `edge${calls ? " busy" : ""}${hot ? " err" : ""}`);
      el.path.setAttribute("stroke-width", String(calls ? 1.25 + 3 * Math.sqrt(calls / maxCalls) : 1));
      el.label.textContent = calls ? `${num(calls)}  p95 ${ms(e?.p95)}${e?.errors ? `  ${e.errors} err` : ""}` : "";
      el.label.setAttribute("class", `elabel${hot ? " err" : ""}`);
      el.title.textContent = `${key.replace(">", " to ")}: ${num(calls)} calls in range, p50 ${ms(e?.p50)}, p95 ${ms(e?.p95)}, ${e?.errors ?? 0} with an error`;
    }
  };

  const pulse = (row: TraceRow) => {
    const entrance = row.source === "mcp" ? "mcp>orchestrator" : "browser>orchestrator";
    const keys = [entrance, ...PATH_OF_TRACE.filter((k) => {
      const to = k.split(">")[1] ?? "";
      if (to === "knowledge") return "answer.retrieve" in row.steps;
      if (to === "apertus") return row.apertus_calls > 0;
      return to in row.steps;
    })];
    if ("speech_in" in row.steps) keys.push("orchestrator>speech_in");
    if ("tts" in row.steps) keys.push("orchestrator>tts");
    keys.forEach((k, i) => {
      const el = edgeEls.get(k);
      if (!el) return;
      setTimeout(() => {
        el.flow.classList.remove("pulse");
        void el.flow.getBoundingClientRect();
        el.flow.classList.add("pulse");
      }, i * 120);
    });
  };

  return { el: svg, update, pulse };
}
