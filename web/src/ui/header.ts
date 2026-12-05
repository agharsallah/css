/** The header: brand, the locale picker (from /v1/config: it overrides the detected dialect), sound on/off,
 * and the settings (voice input mode, new conversation). Everything stored goes through SettingsStore. */

import logoUrl from "@css-voicebot/ui-design-token/assets/brand/css-logo.svg?url";

import type { LocaleInfo } from "../api/types";
import { h, icon } from "./dom";
import type { TextKey } from "./i18n";
import type { Settings, SettingsStore, TalkMode } from "./settings";

type T = (key: TextKey) => string;

export class Header {
  readonly root: HTMLElement;
  private readonly title = h("span", { class: "header__title" });
  private readonly localeLabel = h("span", { class: "header__label" });
  private readonly locale = h("select", { class: "css-input header__select", name: "locale" });
  private readonly mute = h("button", { type: "button", class: "header__icon", "aria-pressed": "false" });
  private readonly settingsBtn = h("summary", { class: "header__icon" }, icon("settings"));
  private readonly menu = h("div", { class: "css-card header__menu" });
  private locales: LocaleInfo[] = [];
  private t: T;

  constructor(t: T, private readonly store: SettingsStore, private readonly onNewChat: () => void) {
    this.t = t;
    this.root = h("header", { class: "header" },
      h("img", { class: "header__logo", src: logoUrl, alt: "CSS" }),
      this.title,
      h("div", { class: "header__tools" },
        h("label", { class: "header__locale" }, this.localeLabel, this.locale),
        this.mute,
        h("details", { class: "header__settings" }, this.settingsBtn, this.menu)));
    this.locale.addEventListener("change", () => store.set({ locale: this.locale.value || null }));
    this.mute.addEventListener("click", () => store.set({ muted: !store.get().muted }));
    store.subscribe((s) => this.render(s));
    this.relabel(t);
  }

  setLocales(locales: LocaleInfo[]): void {
    // sign languages are input only: they are picked by opening the sign panel
    this.locales = locales.filter((l) => l.kind !== "sign");
    this.render(this.store.get());
  }

  relabel(t: T): void {
    this.t = t;
    this.title.textContent = t("title");
    this.localeLabel.textContent = t("locale");
    this.settingsBtn.setAttribute("aria-label", t("settings"));
    this.settingsBtn.title = t("settings");
    this.render(this.store.get());
  }

  private render(s: Settings): void {
    const t = this.t;
    this.locale.replaceChildren(
      h("option", { value: "" }, t("localeAuto")),
      ...this.locales.map((l) => h("option", { value: l.code, selected: l.code === s.locale }, l.id)));
    this.locale.value = s.locale ?? "";
    this.mute.replaceChildren(icon(s.muted ? "muted" : "speaker"));
    this.mute.setAttribute("aria-pressed", String(s.muted));
    this.mute.setAttribute("aria-label", s.muted ? t("unmute") : t("mute"));
    this.mute.title = s.muted ? t("unmute") : t("mute");

    const mode = (value: TalkMode, label: string) => {
      const input = h("input", { type: "radio", name: "talk-mode", value, checked: s.talkMode === value });
      input.addEventListener("change", () => this.store.set({ talkMode: value }));
      return h("label", { class: "header__radio" }, input, label);
    };
    const newChat = h("button", { type: "button", class: "css-btn css-btn--small css-btn--secondary" }, icon("plus"),
      t("newChat"));
    newChat.addEventListener("click", () => {
      (this.menu.parentElement as HTMLDetailsElement).open = false;
      this.onNewChat();
    });
    this.menu.replaceChildren(
      h("fieldset", { class: "header__fieldset" }, h("legend", {}, t("inputMode")),
        mode("ptt", t("modePtt")), mode("review", t("modeReview"))),
      newChat);
  }
}
