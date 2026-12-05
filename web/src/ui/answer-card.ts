/** One question, one sheet. It appears the moment the question is sent, with the question as its title and the
 * three checks (`event: stage`: privacy, guard, answer) as they happen; then the result fills it, whole, in this
 * order:
 *
 *   1 question (via tag, glosses)   2 emergency call   3 trust line + answer text with numbered markers
 *   4 uncertainty   4b visual (a chart or slides, when one was offered: it arrives after the answer)
 *   5 next step   6 sources   7 record line   8 actions (listen, Details, Nochmal)
 *
 * Five tones (precedence: emergency, failed, blocked, clarify, normal) choose the frame; every text comes from the
 * backend (the TurnResult, or config/responses.yaml through virtual:responses). */

import { renderVisual } from "extra-generation-web";

import type { Citation, InputMode, NextStep, Stage, TurnResult } from "../api/types";
import { decimal, type T } from "./i18n";
import { h, hidden, icon } from "./dom";

/** Where a next step leads, when it is a place on the web (module-specific: only this UI opens them). */
const NEXT_STEP_LINKS: Record<string, string> = {
  mycss: "https://my.css.ch",
  priminfo: "https://www.priminfo.admin.ch",
  advisor: "https://www.css.ch",
};

const STAGES: Stage[] = ["privacy", "guard", "answer"];
const MARK_MS = 2000;

export type Tone = "normal" | "clarify" | "blocked" | "failed" | "emergency";
export type SheetState = "pending" | "cancelled" | Tone;

export function toneOf(result: TurnResult): Tone {
  if (result.next_step.type === "emergency" || result.guard.verdict === "EMERGENCY") return "emergency";
  if (result.failures.length) return "failed";
  if (result.fallback) return "blocked";
  if (result.behaviour === "CLARIFY") return "clarify";
  return "normal";
}

export interface Question {
  text: string;
  mode: InputMode;
  /** sign: the recognised glosses, and whether the customer corrected the sentence */
  glosses?: string[];
  edited?: boolean;
}

export interface SheetActions {
  traceUrl?: string | null;
  retry?: () => void;
  /** "Antwort anhören" / "Stopp" (not on a signed turn) */
  listen?: () => void;
}

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export const hostOf = (url: string): string => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
};

/** The `[n]` markers of a text, in order (a marker may name several sources: "[1, 2]"). */
export function markersOf(text: string, known: Set<number>): number[] {
  return [...text.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)]
    .flatMap((m) => m[1]!.split(",").map((n) => Number(n.trim())))
    .filter((n) => known.has(n));
}

/** The distinct publishers, in order of first citation in the text (then the rest of the list). */
export function publishersOf(text: string, citations: Citation[]): string[] {
  const byN = new Map(citations.map((c) => [c.n, c]));
  const order = [...markersOf(text, new Set(byN.keys())), ...citations.map((c) => c.n)];
  const out: string[] = [];
  for (const n of order) {
    const c = byN.get(n);
    const name = c?.publisher || (c ? hostOf(c.url) : "");
    if (name && !out.includes(name)) out.push(name);
  }
  return out;
}

export class Sheet {
  readonly root: HTMLElement;
  readonly question: Question;
  state: SheetState = "pending";
  result: TurnResult | null = null;
  private readonly head: HTMLElement;
  private readonly body: HTMLElement;
  private stages: HTMLOListElement | null = null;
  private listenBtn: HTMLButtonElement | null = null;
  private listenAction: (() => void) | null = null;
  private peek: HTMLElement | null = null;
  private dialect: HTMLElement | null = null;
  private visualSlot: HTMLElement | null = null;

  constructor(question: Question, private readonly t: T, private readonly onCancel: () => void) {
    this.question = question;
    const via = question.mode === "voice" ? t("viaVoice") : question.mode === "sign" ? t("viaSign") : null;
    const glosses = question.glosses?.length
      ? h("p", { class: "sheet__glosses" }, `${t("signsLabel")}: ${question.glosses.join(" · ")}`,
        question.edited ? h("span", { class: "sheet__edited" }, ` · ${t("edited")}`) : null)
      : null;
    this.head = h("header", { class: "sheet__head" },
      h("h2", { class: "sheet__question" }, question.text),
      via ? h("span", { class: "sheet__via" }, via) : null,
      glosses);
    this.body = h("div", { class: "sheet__body" });
    this.root = h("article", { class: "sheet answer", "data-tone": "pending" }, this.head, this.body);
    this.pending();
  }

  // --- in progress ----------------------------------------------------------------------------------------
  private pending(): void {
    this.state = "pending";
    this.visualSlot = null;
    this.root.dataset.tone = "pending";
    this.root.removeAttribute("role");
    this.root.setAttribute("aria-busy", "true");
    this.stages = h("ol", { class: "stages", "aria-label": this.t("stagesLabel") },
      ...STAGES.map((s) => h("li", { class: "stages__row", "data-stage": s, "data-status": "wait" },
        h("span", { class: "stages__mark", "aria-hidden": "true" }),
        h("span", { class: "stages__text" }, this.t(`stageWait.${s}`)))));
    const cancel = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary sheet__cancel" },
      this.t("cancel"));
    cancel.addEventListener("click", () => this.onCancel());
    this.body.replaceChildren(this.stages, cancel);
  }

  /** "Nochmal": the same question runs again in this sheet. */
  restart(): void {
    this.result = null;
    this.pending();
  }

  /** A stage started: it runs, every row above it is done. */
  stage(stage: Stage): void {
    const at = STAGES.indexOf(stage);
    this.stages?.querySelectorAll<HTMLElement>(".stages__row").forEach((row, i) => {
      const s = row.dataset.stage as Stage;
      const status = i < at ? "done" : i === at ? "run" : "wait";
      if (row.dataset.status === status) return;
      row.dataset.status = status;
      row.querySelector(".stages__text")!.textContent =
        this.t(status === "done" ? `stageDone.${s}` : status === "run" ? `stage.${s}` : `stageWait.${s}`);
    });
  }

  /** The result is here: every row that started is done (shown for an instant, then the answer replaces them). */
  private tickAll(): void {
    this.stages?.querySelectorAll<HTMLElement>(".stages__row").forEach((row) => {
      if (row.dataset.status === "run") {
        row.dataset.status = "done";
        row.querySelector(".stages__text")!.textContent = this.t(`stageDone.${row.dataset.stage as Stage}`);
      }
    });
    this.stages = null;
  }

  cancel(): void {
    this.tickAll();
    this.state = "cancelled";
    this.root.dataset.tone = "cancelled";
    this.root.removeAttribute("aria-busy");
    this.body.replaceChildren();
  }

  // --- finished ---------------------------------------------------------------------------------------------
  answer(result: TurnResult, actions: SheetActions): void {
    const t = this.t;
    this.tickAll();
    this.result = result;
    const tone = toneOf(result);
    this.state = tone;
    const id = `a-${result.trace_id}`;
    this.root.id = id;
    this.root.lang = result.language;
    this.root.dataset.tone = tone;
    this.root.dataset.label = result.label;
    this.root.removeAttribute("aria-busy");
    if (tone === "failed" || tone === "emergency") this.root.setAttribute("role", "alert");
    else this.root.removeAttribute("role");

    const cites = tone === "normal" || tone === "emergency";  // reviewed texts (blocked, failed) cite nothing
    const citations = cites ? result.citations : [];
    const known = new Set(citations.map((c) => c.n));
    const markers = markersOf(result.display_text, known);
    const text = h("div", { class: "answer__text" },
      ...result.display_text.split(/\n{2,}/).map((p) =>
        h("p", { class: tone === "clarify" ? "answer__ask" : undefined },
          ...this.withMarkers(p, id, citations))));
    this.peek = h("div", { class: "peek", role: "tooltip", hidden: true, id: `${id}-peek` });
    text.append(this.peek);

    const parts: (HTMLElement | null)[] = [
      tone === "emergency" ? this.emergency(result) : null,
      tone === "normal" ? this.trust(result, id) : null,
      text,
      result.uncertainty ? h("aside", { class: "sheet__unsure" },
        h("h3", { class: "sheet__unsure-title" }, icon("warning"), t("unsureTitle")),
        h("p", {}, result.uncertainty)) : null,
      tone === "emergency" ? null : this.nextStep(result.next_step, tone),
      citations.length && tone === "normal" ? this.sources(citations, id, markers) : null,
      this.record(result, citations.length),
      this.actions(actions, !!result.failures.length),
    ];
    this.visualSlot = null;
    this.body.replaceChildren(...parts.filter((p): p is HTMLElement => p !== null));
    this.root.classList.remove("sheet--arrived");
    void this.root.offsetWidth;  // restart the arrival motion for "Nochmal"
    this.root.classList.add("sheet--arrived");
  }

  // --- the visual (a chart or slides, extra_generation) -------------------------------------------------------
  /** A visual was offered with this answer: a quiet placeholder under the text (and the uncertainty) until it
   * arrives. The answer is complete without it. */
  expectVisual(form: string): void {
    if (this.state !== "normal" || this.visualSlot) return;
    const after = this.body.querySelector(".sheet__unsure") ?? this.body.querySelector(".answer__text");
    if (!after) return;
    this.visualSlot = h("section", { class: "answer__visual", "aria-label": this.t("visualLabel"),
                                     "aria-busy": "true", "data-form": form },
      h("p", { class: "answer__visual-wait" }, this.t(form === "slides" ? "visualWait.slides" : "visualWait.chart")));
    after.after(this.visualSlot);
  }

  /** Draw the visual in its placeholder. The JSON is untrusted: the renderer validates it first; anything it
   * refuses removes the placeholder (false), the answer stands alone. */
  showVisual(json: unknown): boolean {
    const slot = this.visualSlot;
    if (!slot) return false;
    const animate = !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const drawn = renderVisual(slot, json, { animate });
    if (!drawn.ok) {
      console.warn("visual refused", drawn.errors);
      this.dropVisual();
      return false;
    }
    slot.removeAttribute("aria-busy");
    return true;
  }

  /** No visual after all (none made, the service down, a newer answer): the placeholder goes without a word. */
  dropVisual(): void {
    this.visualSlot?.remove();
    this.visualSlot = null;
  }

  /** A turn that did not finish (or a failure the UI states itself): the reviewed text, "Nochmal", "Details". */
  fail(message: string, actions: SheetActions): void {
    this.tickAll();
    this.result = null;
    this.state = "failed";
    this.root.dataset.tone = "failed";
    this.root.setAttribute("role", "alert");
    this.root.removeAttribute("aria-busy");
    this.body.replaceChildren(
      h("div", { class: "answer__text" }, h("p", {}, message)),
      this.actions({ ...actions, listen: undefined }, true));
  }

  /** The listen control: "Antwort anhören", or "Stopp" while this sheet's voice plays. */
  setSpeaking(on: boolean): void {
    const btn = this.listenBtn;
    if (!btn) return;
    btn.setAttribute("aria-pressed", String(on));
    btn.replaceChildren(icon(on ? "stop" : "play"), on ? this.t("stop") : this.t("listen"));
  }

  /** Spoken turns: the dialect widget in the head (which region the voice used, correctable); typed turns: a quiet
   * note of the dialect picked (or nothing). */
  setDialect(el: HTMLElement | string | null): void {
    this.dialect?.remove();
    this.dialect = el === null ? null
      : typeof el === "string" ? h("span", { class: "sheet__via sheet__dialect-note" }, el)
      : h("div", { class: "sheet__dialect" }, el);
    if (this.dialect) this.head.append(this.dialect);
  }

  /** After a correction: "Auf Bärndütsch anhören" beside the widget (one offer at a time). */
  offerRespeak(label: string, onClick: () => void): void {
    const slot = this.dialect;
    if (!slot || slot.tagName !== "DIV") return;
    slot.querySelector(".sheet__respeak")?.remove();
    const btn = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary sheet__respeak" },
      icon("play"), label);
    btn.addEventListener("click", () => {
      btn.remove();
      onClick();
    });
    slot.append(btn);
  }

  /** The listen control now replays another rendering of the answer (a respoken dialect). */
  setListen(listen: () => void): void {
    if (this.listenBtn) this.listenAction = listen;
  }

  /** Muted, or no speech output: the listen control waits. */
  setListenAvailable(available: boolean): void {
    if (this.listenBtn) this.listenBtn.disabled = !available;
  }

  /** The folded row's parts: the question, its via tag, a tone mark in words, the source count. */
  summary(): HTMLElement {
    const t = this.t;
    const r = this.result;
    const via = this.question.mode === "voice" ? t("viaVoice") : this.question.mode === "sign" ? t("viaSign") : null;
    const mark = this.state === "emergency" && r
      ? h("span", { class: "fold__mark fold__mark--emergency" }, icon("phone"), r.next_step.label || t("state.error"))
      : this.state === "failed"
        ? h("span", { class: "fold__mark fold__mark--failed" }, icon("warning"), t("state.error"))
        : this.state === "cancelled" ? h("span", { class: "fold__mark" }, t("cancelled")) : null;
    const n = this.state === "normal" && r ? r.citations.length : 0;
    return h("span", { class: "fold__row", "data-tone": this.state },
      h("span", { class: "fold__q" }, this.question.text),
      h("span", { class: "fold__meta" },
        via ? h("span", { class: "fold__via" }, via) : null,
        mark,
        n ? h("span", { class: "fold__count" }, n === 1 ? t("sourceOne") : t("sourceMany", { n })) : null));
  }

  // --- parts ------------------------------------------------------------------------------------------------
  /** "… CHF 370 [1]." -> text with numbered markers that link to source n of this sheet, with a peek. */
  private withMarkers(text: string, id: string, citations: Citation[]): (Node | string)[] {
    const byN = new Map(citations.map((c) => [c.n, c]));
    const out: (Node | string)[] = [];
    let last = 0;
    for (const m of text.matchAll(/\s*\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
      const nums = m[1]!.split(",").map((n) => Number(n.trim())).filter((n) => byN.has(n));
      out.push(text.slice(last, m.index));
      last = m.index + m[0].length;
      if (!nums.length) continue;  // a marker without its source (blocked texts cite nothing): dropped
      out.push(" ");
      nums.forEach((n) => out.push(this.marker(byN.get(n)!, id)));
    }
    out.push(text.slice(last));
    return out;
  }

  private marker(c: Citation, id: string): HTMLElement {
    const a = h("a", { class: "cite", href: `#${id}-src-${c.n}`, "data-n": String(c.n),
                       "aria-label": this.t("sourceMarker", { n: c.n, title: c.title || hostOf(c.url) }) },
      String(c.n));
    const show = () => this.showPeek(a, c);
    a.addEventListener("pointerenter", show);
    a.addEventListener("focus", show);
    a.addEventListener("pointerleave", () => this.hidePeek());
    a.addEventListener("blur", () => this.hidePeek());
    a.addEventListener("keydown", (e) => e.key === "Escape" && this.hidePeek());
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const row = document.getElementById(`${id}-src-${c.n}`);
      if (!row) return;
      row.scrollIntoView({ block: "nearest", behavior: reducedMotion() ? "auto" : "smooth" });
      row.classList.remove("is-marked");
      void row.offsetWidth;
      row.classList.add("is-marked");
      window.setTimeout(() => row.classList.remove("is-marked"), MARK_MS);
    });
    return a;
  }

  /** A preview at the marker: title, publisher · section, host. Not a second link. */
  private showPeek(marker: HTMLElement, c: Citation): void {
    const peek = this.peek;
    if (!peek) return;
    const meta = [c.publisher, c.section].filter(Boolean).join(" · ");
    peek.replaceChildren(
      h("span", { class: "peek__title" }, c.title || hostOf(c.url)),
      ...(meta ? [h("span", { class: "peek__meta" }, meta)] : []),
      h("span", { class: "peek__host" }, hostOf(c.url)));
    peek.hidden = false;
    marker.setAttribute("aria-describedby", peek.id);
    // place it under the marker, kept inside the text's width
    const box = peek.parentElement!.getBoundingClientRect();
    const at = marker.getBoundingClientRect();
    const width = peek.offsetWidth;
    const x = Math.max(0, Math.min(at.left - box.left + at.width / 2 - width / 2, box.width - width));
    peek.style.setProperty("--peek-x", `${Math.round(x)}px`);
    peek.style.setProperty("--peek-y", `${Math.round(at.bottom - box.top)}px`);
  }

  private hidePeek(): void {
    if (this.peek) this.peek.hidden = true;
  }

  private trust(result: TurnResult, id: string): HTMLElement {
    const n = result.citations.length;
    if (!n) return h("p", { class: "sheet__trust sheet__trust--none" }, this.t("noSources"));
    const publishers = publishersOf(result.display_text, result.citations).join(", ");
    return h("a", { class: "sheet__trust", href: `#${id}-sources` }, icon("check"),
      n === 1 ? this.t("trustOne", { publishers }) : this.t("trust", { n, publishers }));
  }

  private emergency(result: TurnResult): HTMLElement | null {
    const step = result.next_step;
    const number = result.guard.emergency_number ?? step.label.match(/\d{3,}/)?.[0];
    if (!number) return null;
    return h("a", { class: "css-btn sheet__call", href: `tel:${number}` }, icon("phone"), step.label || number);
  }

  private nextStep(step: NextStep, tone: Tone): HTMLElement | null {
    if (!step.label || step.type === "none" || step.type === "emergency") return null;
    const href = NEXT_STEP_LINKS[step.type];
    if (!href) return h("p", { class: "sheet__next sheet__next--text" }, step.label);  // doctor: a line, no link
    return h("a", { class: `css-btn css-btn--secondary sheet__next${tone === "blocked" ? " sheet__next--main" : ""}`,
                    href, target: "_blank", rel: "noopener noreferrer" },
      step.label, icon("external"), hidden(this.t("newTab")));
  }

  private sources(citations: Citation[], id: string, markers: number[]): HTMLElement {
    const t = this.t;
    const list = h("ol", { class: "sources" });
    for (const c of citations) {
      const host = hostOf(c.url);
      const count = markers.filter((n) => n === c.n).length;
      const meta = [c.publisher, c.section, host].filter(Boolean).join(" · ");
      const link = h("a", { class: "source", href: c.url, target: "_blank", rel: "noopener noreferrer" },
        h("span", { class: "source__n", "aria-hidden": "true" }, String(c.n)),
        h("span", { class: "source__main" },
          h("span", { class: "source__title" }, c.title || host),
          h("span", { class: "source__meta" }, meta)),
        count ? h("span", { class: "source__count" }, count === 1 ? t("citedOne") : t("cited", { n: count })) : null,
        icon("external"), hidden(t("newTab")));
      const light = (on: boolean) => this.root.querySelectorAll(`.cite[data-n="${c.n}"]`)
        .forEach((m) => m.classList.toggle("is-lit", on));
      link.addEventListener("pointerenter", () => light(true));
      link.addEventListener("pointerleave", () => light(false));
      link.addEventListener("focus", () => light(true));
      link.addEventListener("blur", () => light(false));
      list.append(h("li", { id: `${id}-src-${c.n}`, value: String(c.n) }, link));
    }
    return h("section", { class: "sheet__sources", id: `${id}-sources`, "aria-labelledby": `${id}-sources-h` },
      h("h3", { id: `${id}-sources-h` }, t("sources")), list);
  }

  /** "Persönliche Angaben entfernt · 2 Quellen · Antwort nach 9,4 s": each part only when it is true. */
  private record(result: TurnResult, sources: number): HTMLElement | null {
    const t = this.t;
    const total = result.timings_ms?.total;
    const parts = [
      result.pii_found ? t("piiRemoved") : null,
      sources ? (sources === 1 ? t("sourceOne") : t("sourceMany", { n: sources })) : null,
      typeof total === "number" ? t("answeredAfter", { s: decimal(result.language || "de", total / 1000) }) : null,
    ].filter((p): p is string => !!p);
    return parts.length ? h("p", { class: "sheet__record" }, parts.join(" · ")) : null;
  }

  private actions(actions: SheetActions, failed: boolean): HTMLElement {
    const t = this.t;
    const footer = h("footer", { class: "sheet__actions" });
    this.listenBtn = null;
    this.listenAction = actions.listen ?? null;
    if (actions.listen) {
      const listen = h("button", { type: "button", class: "sheet__listen", "aria-pressed": "false" });
      listen.addEventListener("click", () => this.listenAction?.());
      this.listenBtn = listen;
      this.setSpeaking(false);
      footer.append(listen);
    }
    if (failed && actions.retry) {
      const retry = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary" }, icon("redo"),
        t("retry"));
      retry.addEventListener("click", () => actions.retry?.(), { once: true });
      footer.append(retry);
    }
    if (actions.traceUrl) {
      footer.append(h("a", { class: "sheet__details", href: actions.traceUrl, target: "_blank", rel: "noopener" },
        t("details"), hidden(t("newTab"))));
    }
    return footer;
  }
}
