/** One answer: the text with its numbered sources, the next step (an emergency is a `tel:` button), and the
 * actions (Nochmal when a step failed, Details = the turn's trace). */

import type { Citation, NextStep, TurnResult } from "../api/types";
import { h, icon } from "./dom";
import type { TextKey } from "./i18n";

type T = (key: TextKey) => string;

/** Where a next step leads, when it is a place on the web (module-specific: only this UI opens them). */
const NEXT_STEP_LINKS: Record<string, string> = {
  mycss: "https://my.css.ch",
  priminfo: "https://www.priminfo.admin.ch",
  advisor: "https://www.css.ch",
};

export interface CardActions {
  traceUrl: string;
  retry?: () => void;
}

export type Tone = "normal" | "emergency" | "blocked" | "failed";

export function toneOf(result: TurnResult): Tone {
  if (result.next_step.type === "emergency" || result.guard.verdict === "EMERGENCY") return "emergency";
  if (result.failures.length) return "failed";
  if (result.fallback) return "blocked";
  return "normal";
}

/** "… CHF 370 [1]." -> text with superscript links to source 1 of this card. */
function withCitations(text: string, cardId: string, known: Set<number>, t: T): (Node | string)[] {
  const out: (Node | string)[] = [];
  let last = 0;
  for (const m of text.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    const nums = m[1]!.split(",").map((n) => Number(n.trim())).filter((n) => known.has(n));
    if (!nums.length) continue;
    out.push(text.slice(last, m.index));
    const sup = h("sup", { class: "cite" });
    nums.forEach((n, i) => {
      if (i) sup.append(",");
      sup.append(h("a", { href: `#${cardId}-src-${n}`, "aria-label": `${t("source")} ${n}` }, String(n)));
    });
    out.push(sup);
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}

function sources(citations: Citation[], cardId: string, t: T): HTMLElement | null {
  if (!citations.length) return null;
  const list = h("ol", { class: "sources" });
  for (const c of citations) {
    const meta = [c.publisher, c.section].filter(Boolean).join(" · ");
    list.append(h("li", { id: `${cardId}-src-${c.n}`, value: String(c.n) },
      h("a", { href: c.url, target: "_blank", rel: "noopener noreferrer" }, c.title || c.url),
      meta ? h("span", { class: "sources__meta" }, ` ${meta}`) : null));
  }
  return h("section", { class: "answer__sources", "aria-label": t("sources") }, h("h3", {}, t("sources")), list);
}

function nextStep(step: NextStep, result: TurnResult): HTMLElement | null {
  if (step.type === "emergency") {
    const number = result.guard.emergency_number ?? step.label.match(/\d{3,}/)?.[0];
    if (!number) return null;
    return h("a", { class: "css-btn next-step next-step--emergency", href: `tel:${number}` }, icon("phone"),
      step.label || number);
  }
  if (!step.label || step.type === "none") return null;
  const href = NEXT_STEP_LINKS[step.type];
  if (!href) return h("p", { class: "next-step next-step--text" }, step.label);
  return h("a", { class: "css-btn css-btn--secondary next-step", href, target: "_blank", rel: "noopener noreferrer" },
    step.label);
}

export function answerCard(result: TurnResult, t: T, actions: CardActions): HTMLElement {
  const cardId = `a-${result.trace_id}`;
  const tone = toneOf(result);
  const known = new Set(result.citations.map((c) => c.n));
  const paragraphs = result.display_text.split(/\n{2,}/).map((p) => h("p", {}, ...withCitations(p, cardId, known, t)));
  const card = h("article", { class: "css-card answer", "data-tone": tone, "data-label": result.label, id: cardId,
                              lang: result.language },
    h("div", { class: "answer__text" }, ...paragraphs),
    result.uncertainty ? h("p", { class: "answer__note" }, result.uncertainty) : null,
    nextStep(result.next_step, result),
    sources(result.citations, cardId, t),
  );
  const footer = h("footer", { class: "answer__footer" });
  if (actions.retry) {
    const retry = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary" }, t("retry"));
    retry.addEventListener("click", actions.retry, { once: true });
    footer.append(retry);
  }
  footer.append(h("a", { class: "answer__details", href: actions.traceUrl, target: "_blank", rel: "noopener" },
    t("details")));
  card.append(footer);
  return card;
}

/** A failure the UI states itself (the turn did not finish, the recording could not be read). */
export function failureCard(text: string, t: T, actions: { retry?: () => void; traceUrl?: string | null }): HTMLElement {
  const card = h("article", { class: "css-card answer", "data-tone": "failed", role: "alert" },
    h("div", { class: "answer__text" }, h("p", {}, text)));
  const footer = h("footer", { class: "answer__footer" });
  if (actions.retry) {
    const retry = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary" }, t("retry"));
    retry.addEventListener("click", actions.retry, { once: true });
    footer.append(retry);
  }
  if (actions.traceUrl) {
    footer.append(h("a", { class: "answer__details", href: actions.traceUrl, target: "_blank", rel: "noopener" },
      t("details")));
  }
  if (footer.childElementCount) card.append(footer);
  return card;
}
