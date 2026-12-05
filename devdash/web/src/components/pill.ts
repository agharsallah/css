/** Status pills and the tone of the voicebot's own labels (verdicts, behaviours, templates). */

import { h } from "../lib/dom.ts";

export type Tone = "ok" | "warn" | "err" | "info" | "ink" | "mute";

const SAFETY = new Set(["EMERGENCY", "MEDICAL_REFER", "PII_HANDOVER", "SCOPE_HANDOVER", "REFUSE", "REDIRECT", "DISCLOSE", "HANDOVER"]);

export function toneOf(value: string | null | undefined): Tone {
  if (!value) return "mute";
  if (value === "ok" || value === "pass" || value === "PASS" || value === "closed" || value === "done") return "ok";
  if (value === "error" || value === "down" || value === "FAIL" || value === "open" || value === "EMERGENCY" || value.startsWith("fail")) return "err";
  if (value === "degraded" || value === "half_open" || value === "blocked" || value === "no data" || value === "HANDOVER") return "warn";
  if (SAFETY.has(value)) return "warn";
  if (value === "ANSWER" || value === "CALCULATE" || value === "GUIDE" || value === "CLARIFY") return "info";
  return "mute";
}

export function pill(text: string | null | undefined, tone?: Tone, title?: string): HTMLElement {
  return h("span", { class: "pill", "data-tone": tone ?? toneOf(text), title }, text ?? "–");
}

export function dot(tone: Tone, title?: string): HTMLElement {
  return h("span", { class: "dot", "data-tone": tone, title, role: title ? "img" : null, "aria-label": title });
}

export function statusPill(status: string): HTMLElement {
  return pill(status, status === "ok" ? "ok" : status === "degraded" ? "warn" : "err");
}
