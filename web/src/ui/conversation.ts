/** The conversation: user bubbles and answer cards, announced to screen readers as they arrive (role=log). */

import type { InputMode, TurnResult } from "../api/types";
import { answerCard, failureCard, type CardActions } from "./answer-card";
import { h } from "./dom";
import type { TextKey } from "./i18n";

type T = (key: TextKey) => string;

export class Conversation {
  readonly root: HTMLElement;
  private readonly log: HTMLOListElement;

  constructor(private readonly t: () => T) {
    this.log = h("ol", { class: "conversation__log", role: "log", "aria-live": "polite", "aria-relevant": "additions" });
    this.root = h("section", { class: "conversation", "aria-label": t()("conversation") }, this.log);
  }

  private add(el: HTMLElement, cls: string): HTMLElement {
    const item = h("li", { class: `conversation__item ${cls}` }, el);
    this.log.append(item);
    item.scrollIntoView({ block: "end", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    return item;
  }

  welcome(text: string): void {
    this.add(h("p", { class: "bubble bubble--bot" }, text), "conversation__item--bot");
  }

  user(text: string, mode: InputMode): void {
    const t = this.t();
    const via = mode === "voice" ? t("viaVoice") : mode === "sign" ? t("viaSign") : null;
    this.add(h("div", { class: "bubble bubble--user" },
      h("p", {}, text),
      via ? h("span", { class: "bubble__via" }, via) : null), "conversation__item--user");
  }

  answer(result: TurnResult, actions: CardActions): void {
    this.add(answerCard(result, this.t(), actions), "conversation__item--bot");
  }

  failure(text: string, actions: { retry?: () => void; traceUrl?: string | null }): void {
    this.add(failureCard(text, this.t(), actions), "conversation__item--bot");
  }

  /** A short line under the last answer (e.g. the spoken output is not available). */
  notice(text: string): void {
    this.add(h("p", { class: "notice", role: "status" }, text), "conversation__item--notice");
  }

  clear(): void {
    this.log.replaceChildren();
  }
}
