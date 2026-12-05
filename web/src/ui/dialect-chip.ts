/** The dialect widget: which Swiss German region the answer's voice will use, and a one-tap correction.
 *
 *   detected   "Bärndütsch erkannt" + a confidence cue (Speech-in read the region: audio or the transcript's words)
 *   unsure     "Schweizerdeutsch – Region?" (region unknown); Speech-in's best guess is preselected in the menu
 *   picked     "Bärndütsch gewählt" (the caller chose it: here, or in the voice panel)
 *   standard   "Hochdeutsch gewählt"
 *
 * A menu button (aria-haspopup="menu") opens a menu of menuitemradio rows: Hochdeutsch, then every dialect of
 * /v1/config by its own name ("Bärndütsch", with the region beside it), and "Automatisch erkennen" once something was
 * chosen. Keyboard: Enter/Space/ArrowDown open on the checked row (ArrowUp on the last), arrows/Home/End move,
 * Enter/Space choose, Escape closes back to the button, Tab closes. Bare `gsw` (region unknown) is never offered: it
 * is Speech-in's answer, not a voice. Codes are sent, names are shown. */

import type { LocaleInfo } from "../api/types";
import { h, icon } from "./dom";
import type { T } from "./i18n";

/** Speech-in's own floor for a region it reports: at or above this the cue says "sicher". */
const SURE = 0.85;
/** The menu's "automatic" row: the next recording is detected again (settings.locale back to null). */
export const AUTO = "auto";

export type DialectView =
  | { kind: "detected"; code: string; confidence: number; method?: string | null }
  | { kind: "unsure"; suggested: string | null }
  | { kind: "picked"; code: string }
  | { kind: "standard"; code: string };

export interface DialectChipOptions {
  t: T;
  locales: LocaleInfo[];
  /** the standard German locale offered as "Hochdeutsch" (de-CH) */
  standard: string;
  view: DialectView;
  /** "up" in the dock (the menu opens above it), "down" on a sheet */
  place: "up" | "down";
  /** a row was chosen: a locale code, or AUTO */
  onPick(code: string): void;
}

/** "Bärndütsch (Bern)" -> "Bärndütsch": a dialect by its own name; the label ("Bern") when there is no name. */
export function dialectName(loc: LocaleInfo | undefined): string {
  if (!loc) return "";
  const name = (loc.name ?? "").split(" (")[0]?.trim();
  return name || loc.label;
}

/** The dialects a person can choose (bare `gsw`, region unknown, is not a voice). */
export function choosableDialects(locales: LocaleInfo[]): LocaleInfo[] {
  return locales.filter((l) => l.kind === "dialect" && l.code.includes("-"));
}

let uid = 0;

export class DialectChip {
  readonly root: HTMLElement;
  private readonly button: HTMLButtonElement;
  private readonly menu: HTMLElement;
  private view: DialectView;
  private readonly id = `dialect-${++uid}`;
  private readonly outside = (e: PointerEvent) => {
    if (!this.root.contains(e.target as Node)) this.close(false);
  };

  constructor(private readonly o: DialectChipOptions) {
    this.view = o.view;
    this.button = h("button", { type: "button", class: "dialect__btn", "aria-haspopup": "menu",
                                "aria-expanded": "false", "aria-controls": `${this.id}-menu` });
    this.menu = h("div", { class: "dialect__menu css-card", role: "menu", id: `${this.id}-menu`, hidden: true,
                           "aria-label": o.t("dialectMenu") });
    this.root = h("div", { class: "dialect", "data-place": o.place }, this.button, this.menu);
    this.button.addEventListener("click", () => (this.isOpen ? this.close(true) : this.open("checked")));
    this.button.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        this.open(e.key === "ArrowUp" ? "last" : "checked");
      }
    });
    this.menu.addEventListener("keydown", (e) => this.onMenuKey(e));
    this.render();
  }

  get isOpen(): boolean {
    return !this.menu.hidden;
  }

  get current(): DialectView {
    return this.view;
  }

  /** The view changed (a pick here or elsewhere): the chip and its menu follow. */
  set(view: DialectView): void {
    this.view = view;
    this.render();
  }

  private locale(code: string | null | undefined): LocaleInfo | undefined {
    return code ? this.o.locales.find((l) => l.code === code) : undefined;
  }

  /** What the chip says, in words (also its accessible name). */
  text(): string {
    const { t } = this.o;
    const v = this.view;
    if (v.kind === "detected") return t("dialectDetected", { name: dialectName(this.locale(v.code)) || v.code });
    if (v.kind === "picked") return t("dialectPicked", { name: dialectName(this.locale(v.code)) || v.code });
    if (v.kind === "standard") return t("dialectStandard");
    return t("dialectUnsure");
  }

  /** The row that is checked: the region in use, or (unsure) Speech-in's suggestion. */
  private checked(): string | null {
    const v = this.view;
    if (v.kind === "unsure") return v.suggested;
    return v.code;
  }

  private render(): void {
    const { t } = this.o;
    const v = this.view;
    this.root.dataset.kind = v.kind;
    // the accessible name in one piece: "Bärndütsch erkannt (sicher), Mundart ändern"
    const sure = v.kind === "detected" ? ` (${v.confidence >= SURE ? t("confidenceHigh") : t("confidenceMid")})` : "";
    this.button.setAttribute("aria-label", `${this.text()}${sure}, ${t("dialectChange")}`);
    const meter = v.kind === "detected"
      ? [h("span", { class: "dialect__meter", "data-level": v.confidence >= SURE ? "3" : "2", "aria-hidden": "true" },
          h("span", {}), h("span", {}), h("span", {}))]
      : [];
    this.button.replaceChildren(
      icon(v.kind === "unsure" ? "warning" : v.kind === "detected" ? "check" : "speaker"),
      h("span", { class: "dialect__text" }, this.text()),
      ...meter,
      icon("chevron"));

    const suggested = v.kind === "unsure" ? v.suggested : null;
    const checked = this.checked();
    const row = (code: string, name: string, region: string | null, note: string | null) => {
      const item = h("button", { type: "button", role: "menuitemradio", class: "dialect__item", tabindex: "-1",
                                 "data-code": code, "aria-checked": String(code === checked) },
        h("span", { class: "dialect__tick", "aria-hidden": "true" }, icon("check")),
        h("span", { class: "dialect__name" }, name),
        region ? h("span", { class: "dialect__region" }, region) : null,
        note ? h("span", { class: "dialect__note" }, note) : null);
      item.addEventListener("click", () => this.pick(code));
      return item;
    };
    const rows = [
      row(this.o.standard, t("standardGerman"), null, null),
      ...choosableDialects(this.o.locales).map((l) =>
        row(l.code, dialectName(l), dialectName(l) === l.label ? null : l.label,
            l.code === suggested ? t("dialectSuggested") : null)),
    ];
    if (v.kind === "picked" || v.kind === "standard") {
      const auto = row(AUTO, t("dialectAuto"), null, null);
      auto.setAttribute("aria-checked", "false");
      rows.push(auto);
    }
    this.menu.replaceChildren(...rows);
  }

  private items(): HTMLButtonElement[] {
    return [...this.menu.querySelectorAll<HTMLButtonElement>(".dialect__item")];
  }

  open(focus: "checked" | "first" | "last" = "checked"): void {
    this.menu.hidden = false;
    this.button.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", this.outside, true);
    const items = this.items();
    const target = focus === "last" ? items.at(-1)
      : focus === "first" ? items[0]
      : items.find((i) => i.getAttribute("aria-checked") === "true") ?? items[0];
    target?.focus();
    target?.scrollIntoView({ block: "nearest" });
  }

  close(focusButton: boolean): void {
    if (!this.isOpen) return;
    this.menu.hidden = true;
    this.button.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", this.outside, true);
    if (focusButton) this.button.focus();
  }

  focus(): void {
    this.button.focus();
  }

  private pick(code: string): void {
    this.close(true);
    if (code !== AUTO) {
      const loc = this.locale(code);
      this.set(loc?.kind === "dialect" ? { kind: "picked", code } : { kind: "standard", code });
    }
    this.o.onPick(code);
  }

  private onMenuKey(e: KeyboardEvent): void {
    const items = this.items();
    const at = items.indexOf(document.activeElement as HTMLButtonElement);
    const move = (i: number) => items[(i + items.length) % items.length]?.focus();
    switch (e.key) {
      case "ArrowDown":
        move(at + 1);
        break;
      case "ArrowUp":
        move(at - 1);
        break;
      case "Home":
        move(0);
        break;
      case "End":
        move(items.length - 1);
        break;
      case "Escape":
        e.stopPropagation();
        this.close(true);
        break;
      case "Tab":
        this.close(false);
        return;  // the focus moves on as usual
      default:  // Enter and Space: the row is a button, its click chooses it
        return;
    }
    e.preventDefault();
  }
}
