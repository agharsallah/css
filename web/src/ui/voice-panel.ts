/** The voice chip on Hören ("Stimme: Basel") and its one small panel (<details>):
 *
 *   Sprache         Automatisch, Deutsch, Français, Italiano, English  (the languages /v1/config has)
 *   Mundart         only with Deutsch: Hochdeutsch, then every dialect by its label (bare `gsw` is Speech-in only)
 *   Figur           only when both characters of the 3D avatar exist: Frau, Mann
 *   Darstellung     only when a photoreal figure exists (avatar/web/videos): 3D, Video (fotorealistisch)
 *   Spracheingabe   "Erst prüfen, dann senden" / "Gedrückt halten, sofort senden"
 *
 * Codes are stored (settings.locale: `de-CH`, `gsw-BS`, ...), labels are shown. "Automatisch": Speech-in finds the
 * language and, when it can, the region (the chip then says "Automatisch (Bern)"); a region picked here or in the
 * dialect widget is sent as the hint and wins over the detection. */

import type { LocaleInfo } from "../api/types";
import { h, icon } from "./dom";
import { UI_LANGUAGES, type T } from "./i18n";
import type { Settings, SettingsStore, TalkMode } from "./settings";

export interface VoicePanelHandlers {
  /** "Figur": show this character (and speak with its voice) */
  figure(id: string): void;
}

let uid = 0;

export class VoicePanel {
  readonly root: HTMLDetailsElement;
  private readonly chip: HTMLElement;
  private readonly panel: HTMLElement;
  private locales: LocaleInfo[] = [];
  private defaultLocale = "de-CH";
  private characters: readonly string[] = [];
  private videoFigures: readonly string[] = [];
  /** the region Speech-in detected in this conversation (shown with "Automatisch") */
  private detected: string | null = null;
  private t: T;
  private readonly id = `voice-${++uid}`;

  constructor(t: T, private readonly store: SettingsStore, private readonly handlers: VoicePanelHandlers) {
    this.t = t;
    this.chip = h("summary", { class: "voice__chip" });
    this.panel = h("div", { class: "voice__panel css-card", id: `${this.id}-panel` });
    this.root = h("details", { class: "voice" }, this.chip, this.panel);
    store.subscribe((s) => this.render(s));
    // a click outside or Escape closes it
    document.addEventListener("pointerdown", (e) => {
      if (this.root.open && !this.root.contains(e.target as Node)) this.root.open = false;
    });
    this.root.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !this.root.open) return;
      e.stopPropagation();
      this.root.open = false;
      this.chip.focus();
    });
    this.relabel(t);
  }

  setLocales(locales: LocaleInfo[], defaultLocale: string): void {
    this.locales = locales;
    this.defaultLocale = defaultLocale;
    this.render(this.store.get());
  }

  /** A region detected in this conversation (null: none, or a new conversation). */
  setDetected(code: string | null): void {
    this.detected = code;
    this.render(this.store.get());
  }

  setCharacters(ids: readonly string[]): void {
    this.characters = ids;
    this.render(this.store.get());
  }

  /** The characters with a photoreal figure: "Darstellung" is offered when there is one. */
  setVideoFigures(ids: readonly string[]): void {
    this.videoFigures = ids;
    this.render(this.store.get());
  }

  relabel(t: T): void {
    this.t = t;
    this.render(this.store.get());
  }

  private locale(code: string | null | undefined): LocaleInfo | undefined {
    return code ? this.locales.find((l) => l.code === code) : undefined;
  }

  /** The standard locale of a language: the default locale when it is that language, else its Swiss one. */
  private standardFor(language: string): string | undefined {
    const std = this.locales.filter((l) => l.language === language && l.kind === "standard");
    const def = std.find((l) => l.code === this.defaultLocale);
    return (def ?? std.find((l) => l.code.endsWith("-CH")) ?? std[0])?.code;
  }

  /** What the chip says: the dialect's label, "Hochdeutsch", the language's own name, or "Automatisch". */
  varietyLabel(code: string | null): string {
    const t = this.t;
    const loc = this.locale(code);
    if (!loc) {
      const found = this.locale(this.detected);
      return found ? t("localeAutoDetected", { label: found.label }) : t("localeAuto");
    }
    if (loc.kind === "dialect") return loc.label;
    if (loc.language === "de") return t("standardGerman");
    return (UI_LANGUAGES as readonly string[]).includes(loc.language) ? t(`lang.${loc.language as "de"}`) : loc.label;
  }

  private render(s: Settings): void {
    const t = this.t;
    const picked = this.locale(s.locale);
    const variety = this.varietyLabel(s.locale);
    this.chip.replaceChildren(
      icon("speaker"),
      h("span", { class: "voice__chip-label" }, h("span", { class: "voice__chip-key" }, `${t("voice")}: `), variety),
      icon("chevron"));
    this.chip.setAttribute("aria-label", `${t("voiceSettings")}: ${variety}`);

    const radio = (name: string, value: string, label: string, checked: boolean, onPick: () => void) => {
      const input = h("input", { type: "radio", name: `${this.id}-${name}`, value, checked });
      input.addEventListener("change", () => input.checked && onPick());
      return h("label", { class: "voice__option" }, input, h("span", {}, label));
    };
    const group = (legend: string, ...options: HTMLElement[]) =>
      h("fieldset", { class: "voice__group" }, h("legend", {}, legend), ...options);

    const languages = UI_LANGUAGES.filter((l) => this.standardFor(l));
    const language = picked?.language ?? null;
    const parts: HTMLElement[] = [
      group(t("locale"),
        radio("lang", "", t("localeAuto"), !picked, () => this.store.set({ locale: null })),
        ...languages.map((l) => radio("lang", l, t(`lang.${l}`), language === l,
          () => this.store.set({ locale: this.standardFor(l) ?? null })))),
    ];

    if (language === "de") {
      // Mundart: Hochdeutsch, then the dialects by label. Bare `gsw` (region unknown) is Speech-in only.
      const select = h("select", { class: "css-input voice__select", id: `${this.id}-dialect` },
        h("option", { value: this.standardFor("de") ?? "de-CH" }, t("standardGerman")),
        ...this.locales.filter((l) => l.kind === "dialect" && l.code !== "gsw")
          .map((l) => h("option", { value: l.code }, l.label)));
      select.value = picked?.kind === "dialect" ? picked.code : (this.standardFor("de") ?? "de-CH");
      select.addEventListener("change", () => this.store.set({ locale: select.value }));
      parts.push(h("div", { class: "voice__group" },
        h("label", { class: "voice__legend", for: select.id }, t("dialect")), select));
    }

    if (this.characters.length >= 2) {
      const current = s.character && this.characters.includes(s.character) ? s.character : this.characters[0];
      parts.push(group(t("figure"),
        ...this.characters.map((id) => radio("figure", id, id === "m" ? t("male") : t("female"), current === id,
          () => this.handlers.figure(id)))));
    }

    if (this.videoFigures.length) {
      parts.push(group(t("display"),
        radio("display", "3d", t("display3d"), s.view === "3d", () => this.store.set({ view: "3d" })),
        radio("display", "video", t("displayVideo"), s.view === "video", () => this.store.set({ view: "video" }))));
    }

    const mode = (value: TalkMode, label: string) =>
      radio("talk", value, label, s.talkMode === value, () => this.store.set({ talkMode: value }));
    parts.push(group(t("inputMode"), mode("review", t("modeReview")), mode("ptt", t("modePtt"))));

    // keep focus where it was when a choice re-renders the panel
    const focused = document.activeElement as HTMLInputElement | HTMLSelectElement | null;
    const key = focused && this.panel.contains(focused) ? `${focused.name || focused.id}|${focused.value}` : null;
    this.panel.replaceChildren(...parts);
    if (key) {
      const again = [...this.panel.querySelectorAll<HTMLInputElement | HTMLSelectElement>("input, select")]
        .find((el) => `${el.name || el.id}|${el.value}` === key);
      again?.focus();
    }
  }
}
