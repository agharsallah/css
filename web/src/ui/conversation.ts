/** Lesen: one sheet per question. The current turn is shown in full; when a new question is sent the previous
 * sheet folds into one row (a native <details>: opening it shows the sheet again, sources and actions included).
 * The latest emergency sheet of the session never folds: its call button stays reachable. Before the first
 * question: the empty state (heading, line, disclosure, three starter questions, what is down right now).
 * The turns are announced as they arrive (role=log); a failed or emergency sheet is an alert. */

import { Sheet, type Question } from "./answer-card";
import { h } from "./dom";
import type { T } from "./i18n";

export interface ConversationHandlers {
  /** a starter question: sent as a typed turn */
  starter(text: string): void;
}

export class Conversation {
  readonly root: HTMLElement;
  private readonly inner: HTMLElement;
  private readonly empty: HTMLElement;
  private readonly log: HTMLOListElement;
  private readonly sheets: { sheet: Sheet; item: HTMLLIElement }[] = [];
  private availability: string[] = [];
  private t: T;

  constructor(t: T, private readonly handlers: ConversationHandlers) {
    this.t = t;
    this.empty = h("div", { class: "empty" });
    this.log = h("ol", { class: "turns", role: "log", "aria-live": "polite", "aria-relevant": "additions" });
    this.inner = h("div", { class: "lesen__inner" }, this.empty, this.log);
    this.root = h("section", { class: "lesen" }, this.inner);
    this.relabel(t);
  }

  relabel(t: T): void {
    this.t = t;
    this.root.setAttribute("aria-label", t("conversation"));
    this.renderEmpty();
  }

  /** One line per feature that is down (the reviewed texts), shown in the empty state. */
  setAvailability(lines: string[]): void {
    this.availability = lines;
    this.renderEmpty();
  }

  private renderEmpty(): void {
    const t = this.t;
    const starters = (["starter1", "starter2", "starter3"] as const).map((key) => {
      const b = h("button", { type: "button", class: "starter" }, t(key));
      b.addEventListener("click", () => this.handlers.starter(t(key)));
      return h("li", {}, b);
    });
    this.empty.replaceChildren(
      h("h1", { class: "empty__title" }, t("subtitle")),
      h("p", { class: "empty__intro" }, t("intro")),
      h("p", { class: "empty__disclosure" }, t("disclosure")),
      h("h2", { class: "empty__starters-title", id: "starters-title" }, t("starters")),
      h("ul", { class: "empty__starters", "aria-labelledby": "starters-title" }, ...starters),
      ...this.availability.map((line) => h("p", { class: "empty__down", role: "status" }, line)));
    this.empty.hidden = this.sheets.length > 0;
  }

  /** A question was sent: earlier sheets fold, a new sheet shows the question and the three checks. */
  begin(question: Question, onCancel: () => void): Sheet {
    this.foldEarlier();
    const sheet = new Sheet(question, this.t, onCancel);
    const item = h("li", { class: "turn turn--current" }, sheet.root);
    this.sheets.push({ sheet, item });
    this.log.append(item);
    this.empty.hidden = true;
    this.scrollTo(item);
    return sheet;
  }

  /** "Abbrechen": the sheet folds to its question line, marked "abgebrochen". */
  cancel(sheet: Sheet): void {
    sheet.cancel();
    const entry = this.sheets.find((s) => s.sheet === sheet);
    if (entry) this.fold(entry);
  }

  all(): Sheet[] {
    return this.sheets.map((s) => s.sheet);
  }

  clear(): void {
    this.sheets.length = 0;
    this.log.replaceChildren();
    this.renderEmpty();
  }

  /** Bring a sheet's question to the top of the column (the answer follows under it). */
  scrollTo(el: HTMLElement): void {
    el.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }

  private foldEarlier(): void {
    const lastEmergency = [...this.sheets].reverse().find((s) => s.sheet.state === "emergency");
    for (const entry of this.sheets) {
      if (entry !== lastEmergency) this.fold(entry);
      entry.item.classList.remove("turn--current");
    }
  }

  private fold(entry: { sheet: Sheet; item: HTMLLIElement }): void {
    const { sheet, item } = entry;
    if (item.dataset.folded) return;
    item.dataset.folded = "true";
    item.classList.remove("turn--current");
    if (sheet.state === "cancelled" || sheet.state === "pending") {
      // nothing to open again: one line
      item.replaceChildren(h("div", { class: "fold fold--flat" }, sheet.summary()));
      return;
    }
    const summary = h("summary", { class: "fold__summary" }, sheet.summary());
    item.replaceChildren(h("details", { class: "fold", "data-tone": sheet.state }, summary, sheet.root));
  }
}
