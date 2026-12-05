/** Gebärden: sign language as a full way in. sign-language/frontend's camera stage and "Übersetzen" view are
 * mounted as they are, with their SignApi pointed at the orchestrator's relay (/api/v1/sign). Loaded on demand
 * (MediaPipe is big).
 *
 *   from 64em   the pane lies over Hören (`dialog.show()`, not modal): the sheet beside it stays readable, and it
 *               stays open across turns; Esc or the close button end sign mode and bring the avatar back
 *   below       it fills the screen (`showModal()`) and closes on "Stimmt so", so the answer is seen
 *
 * Added here: the landmarks-only line, "Diese Gebärden kenne ich" (GET /v1/sign/vocabulary, by topic, the signs
 * without samples marked), and "Gebärden antippen": tapped signs -> POST /v1/sign/compose -> the same kind of
 * confirm field, so the demo never dead-ends when the camera fails. Only landmarks leave the browser. */

import "./panel.css";

import { SignApi } from "sign-language-frontend/src/api";
import { Stage } from "sign-language-frontend/src/stage";
import type { VocabularyEntry } from "sign-language-frontend/src/types";
import { TranslateView, type SignConfirmedDetail } from "sign-language-frontend/src/views/translate";

import { h, icon } from "../ui/dom";
import type { T } from "../ui/i18n";

export type { SignConfirmedDetail };

const TOPICS = ["conversation", "question", "insurance", "health", "time"] as const;
const WIDE = "(min-width: 64em)";

export interface SignPanelHandlers {
  confirmed(detail: SignConfirmedDetail): void;
  /** sign mode ended (focus goes back to the dock's Gebärden button) */
  closed(): void;
  /** the reviewed text for a call that failed (service_unavailable) */
  failure(): string;
}

export class SignPanel {
  readonly dialog: HTMLDialogElement;
  private readonly stage = new Stage();
  private readonly view: TranslateView;
  private readonly heading = h("h2", { class: "sign__title", id: "sign-title" });
  private readonly closeBtn = h("button", { type: "button", class: "sign__close" }, icon("close"));
  private readonly privacy = h("p", { class: "sign__privacy" });
  private readonly vocab = h("details", { class: "sign__vocab" });
  private readonly vocabSummary = h("summary", { class: "sign__vocab-summary" });
  private readonly vocabBody = h("div", { class: "sign__vocab-body" });
  private readonly tapped: string[] = [];
  private entries: VocabularyEntry[] | null = null;
  private loading = false;
  private asideRun = 0;
  private t: T;
  private label = "DSGS";

  constructor(t: T, host: HTMLElement, private readonly handlers: SignPanelHandlers,
              private readonly api = new SignApi("/api/v1/sign")) {
    this.t = t;
    this.view = new TranslateView(this.stage, api);
    this.vocab.append(this.vocabSummary, this.vocabBody);
    this.dialog = h("dialog", { class: "sign", "aria-labelledby": "sign-title" },
      h("div", { class: "sign__head" }, this.heading, this.closeBtn),
      h("div", { class: "sign__body" },
        h("div", { class: "sign__stage" }, this.stage.root, this.privacy),
        this.view.root,
        this.vocab));
    this.closeBtn.addEventListener("click", () => this.close());
    this.dialog.addEventListener("close", () => this.ended());
    // a non-modal dialog does not close on Esc by itself
    this.dialog.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && this.dialog.open && !this.dialog.matches(":modal")) {
        e.preventDefault();
        this.close();
      }
    });
    this.vocab.addEventListener("toggle", () => this.vocab.open && void this.loadVocabulary());
    host.append(this.dialog);
    this.relabel(t);
  }

  get isOpen(): boolean {
    return this.dialog.open;
  }

  /** True while the pane has stepped aside (stepAside) for the avatar's signed answer. */
  get isAside(): boolean {
    return this.dialog.open && "aside" in this.dialog.dataset;
  }

  /** From 64em the pane lies over the avatar: it steps aside (sign mode stays on, the camera keeps running) until
   * `until` settles, so the avatar's signed answer is seen. Full screen (phones) it has closed already. */
  stepAside(until: Promise<unknown>): void {
    if (!this.dialog.open || this.dialog.matches(":modal")) return;
    const mine = ++this.asideRun;
    this.dialog.dataset.aside = "";
    const back = () => {
      if (mine === this.asideRun) delete this.dialog.dataset.aside;
    };
    until.then(back, back);
  }

  /** The sign language's label from /v1/config (`kind: sign`, e.g. "DSGS"). */
  setLanguage(label: string): void {
    this.label = label;
    this.relabel(this.t);
  }

  relabel(t: T): void {
    this.t = t;
    this.heading.textContent = `${t("signTitle")} (${this.label})`;
    this.closeBtn.setAttribute("aria-label", t("signClose"));
    this.closeBtn.title = t("signClose");
    this.privacy.textContent = t("landmarksOnly");
    this.vocabSummary.textContent = t("signVocab");
    if (this.entries) this.renderVocabulary();
  }

  open(): void {
    window.addEventListener("sign-confirmed", this.onConfirmed);
    this.view.activate();
    if (this.dialog.open) return;
    if (window.matchMedia(WIDE).matches) this.dialog.show();
    else this.dialog.showModal();
    this.closeBtn.focus();
  }

  close(): void {
    if (this.dialog.open) this.dialog.close();
    else this.ended();
  }

  private ended(): void {
    this.asideRun++;
    delete this.dialog.dataset.aside;
    window.removeEventListener("sign-confirmed", this.onConfirmed);
    this.view.deactivate();
    this.stage.stop();
    this.handlers.closed();
  }

  /** A confirmed sentence becomes a turn. Full screen (phones): the pane closes so the answer is seen. */
  private onConfirmed = (e: Event) => {
    const detail = (e as CustomEvent<SignConfirmedDetail>).detail;
    if (this.dialog.matches(":modal")) this.close();
    this.handlers.confirmed(detail);
  };

  // --- "Diese Gebärden kenne ich" and "Gebärden antippen" ----------------------------------------------------
  private async loadVocabulary(): Promise<void> {
    if (this.entries || this.loading) return;
    this.loading = true;
    try {
      const res = await this.api.vocabulary();
      this.entries = res.signs;
      this.renderVocabulary();
    } catch {
      this.vocabBody.replaceChildren(h("p", { class: "sign__error", role: "alert" }, this.handlers.failure()));
    } finally {
      this.loading = false;
    }
  }

  private renderVocabulary(): void {
    const t = this.t;
    const signs = (this.entries ?? []).filter((s) => s.kind === "sign");  // letters and digits: spelled
    const topics = [...TOPICS, ...new Set(signs.map((s) => s.topic ?? "other").filter((x) => !(TOPICS as readonly string[]).includes(x)))];
    const groups = topics.map((topic) => {
      const items = signs.filter((s) => (s.topic ?? "other") === topic);
      if (!items.length) return null;
      const name = (TOPICS as readonly string[]).includes(topic) ? t(`topic.${topic as "time"}`) : t("topic.other");
      return h("section", { class: "sign__topic" },
        h("h4", {}, name),
        h("ul", { class: "sign__signs" }, ...items.map((s) => {
          const untrained = s.samples === 0;
          const btn = h("button", { type: "button", class: `sign__sign${untrained ? " sign__sign--untrained" : ""}`,
                                    "data-gloss": s.gloss, title: s.text },
            h("span", { class: "sign__gloss" }, s.gloss),
            untrained ? h("span", { class: "sign__untrained" }, t("untrained")) : null);
          btn.addEventListener("click", () => this.tap(s.gloss));
          return h("li", {}, btn);
        })));
    });
    this.vocabBody.replaceChildren(
      h("p", { class: "sign__note" }, t("spellNote")),
      ...groups.filter((g): g is HTMLElement => g !== null),
      this.composer());
  }

  private readonly composeArea = h("section", { class: "sign__compose", "aria-labelledby": "sign-tap-title" });

  private composer(): HTMLElement {
    this.renderComposer();
    return this.composeArea;
  }

  private tap(gloss: string): void {
    this.tapped.push(gloss);
    this.renderComposer();
  }

  private renderComposer(result?: HTMLElement): void {
    const t = this.t;
    const chips = h("ul", { class: "sign__tapped", "aria-live": "polite" }, ...this.tapped.map((g, i) => {
      const chip = h("button", { type: "button", class: "css-badge sign__chip", "aria-label": t("signRemove", { gloss: g }) },
        g, icon("close"));
      chip.addEventListener("click", () => {
        this.tapped.splice(i, 1);
        this.renderComposer();
      });
      return h("li", {}, chip);
    }));
    const compose = h("button", { type: "button", class: "sign__btn", disabled: !this.tapped.length }, t("compose"));
    compose.addEventListener("click", () => void this.compose());
    this.composeArea.replaceChildren(
      h("h4", { id: "sign-tap-title" }, t("signTap")),
      h("p", { class: "sign__note" }, t("signTapHint")),
      chips, compose, ...(result ? [result] : []));
  }

  private async compose(): Promise<void> {
    const glosses = [...this.tapped];
    if (!glosses.length) return;
    try {
      const res = await this.api.compose(glosses);
      const text = h("textarea", { class: "sign__confirm-text", rows: "2", id: "sign-compose-text" });
      text.value = res.text_de;
      const confirm = h("button", { type: "button", class: "sign__btn sign__btn--main" }, this.t("signConfirm"));
      confirm.addEventListener("click", () => {
        const value = text.value.trim();
        if (!value) return;
        this.tapped.length = 0;
        this.renderComposer();
        // the same event the camera path fires: one way into a turn
        window.dispatchEvent(new CustomEvent<SignConfirmedDetail>("sign-confirmed", {
          detail: { text: value, glosses: res.glosses, locale: res.locale, edited: value !== res.text_de } }));
      });
      this.renderComposer(h("div", { class: "sign__confirm" },
        h("label", { class: "sign__field", for: text.id }, this.t("signConfirmQ")), text,
        h("div", { class: "sign__row" }, confirm),
        ...res.warnings.map((w) => h("p", { class: "sign__warning" }, w))));
      text.focus();
    } catch {
      this.renderComposer(h("p", { class: "sign__error", role: "alert" }, this.handlers.failure()));
    }
  }
}
