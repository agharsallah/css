/** The header: the brand, "Assistent · KI" (that it is an AI is said in words, not in a colour), and
 * "Neu beginnen" (clears the sheets and the server session). The voice controls live on Hören (voice-panel.ts). */

import logoUrl from "@css-voicebot/ui-design-token/assets/brand/css-logo.svg?url";

import { h, icon } from "./dom";
import type { T } from "./i18n";

export class Header {
  readonly root: HTMLElement;
  private readonly title = h("span", { class: "header__title" });
  private readonly ai = h("span", { class: "header__ai" });
  private readonly newLabel = h("span", { class: "header__new-label" });
  private readonly newChat = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary header__new" });

  constructor(t: T, onNewChat: () => void) {
    this.newChat.append(icon("plus"), this.newLabel);
    this.newChat.addEventListener("click", () => onNewChat());
    this.root = h("header", { class: "header" },
      h("img", { class: "header__logo", src: logoUrl, alt: "CSS" }),
      h("p", { class: "header__name" }, this.title, h("span", { class: "header__dot", "aria-hidden": "true" }, "·"),
        this.ai),
      this.newChat);
    this.relabel(t);
  }

  relabel(t: T): void {
    // "CSS Assistent" without the brand word: the logo says CSS
    this.title.textContent = t("title").replace(/\s*CSS\s*/, " ").trim();
    this.ai.textContent = t("ai");
    this.newLabel.textContent = t("newChat");
    this.newChat.title = t("newChat");
  }
}
