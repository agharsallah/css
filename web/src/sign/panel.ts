/** The sign-language panel: sign-language/frontend's camera stage and "Übersetzen" view, mounted as they are,
 * with their SignApi pointed at the orchestrator's relay (/api/v1/sign). When the user confirms a sentence the
 * view fires `sign-confirmed`; the panel hands it on and closes. Loaded on demand (MediaPipe is big). */

import "./panel.css";

import { SignApi } from "sign-language-frontend/src/api";
import { Stage } from "sign-language-frontend/src/stage";
import { TranslateView, type SignConfirmedDetail } from "sign-language-frontend/src/views/translate";

import { h, icon } from "../ui/dom";
import type { TextKey } from "../ui/i18n";

export type { SignConfirmedDetail };

export class SignPanel {
  readonly dialog: HTMLDialogElement;
  private readonly stage = new Stage();
  private readonly view: TranslateView;
  private readonly heading = h("h2", { class: "sign__title" });
  private readonly closeBtn = h("button", { type: "button", class: "sign__close" }, icon("close"));
  private onConfirmed: ((d: SignConfirmedDetail) => void) | null = null;

  constructor(t: (key: TextKey) => string, api = new SignApi("/api/v1/sign")) {
    this.view = new TranslateView(this.stage, api);
    this.dialog = h("dialog", { class: "sign", "aria-labelledby": "sign-title" },
      h("div", { class: "sign__head" }, this.heading, this.closeBtn),
      h("div", { class: "sign__body" }, h("div", { class: "sign__stage" }, this.stage.root), this.view.root));
    this.heading.id = "sign-title";
    this.relabel(t);
    this.closeBtn.addEventListener("click", () => this.close());
    this.dialog.addEventListener("close", () => this.stopCamera());
    document.body.append(this.dialog);
  }

  relabel(t: (key: TextKey) => string): void {
    this.heading.textContent = t("signTitle");
    this.closeBtn.setAttribute("aria-label", t("signClose"));
    this.closeBtn.title = t("signClose");
  }

  open(onConfirmed: (d: SignConfirmedDetail) => void): void {
    this.onConfirmed = onConfirmed;
    window.addEventListener("sign-confirmed", this.confirmed);
    this.view.activate();
    if (!this.dialog.open) this.dialog.showModal();
  }

  close(): void {
    if (this.dialog.open) this.dialog.close();
    else this.stopCamera();
  }

  private stopCamera(): void {
    window.removeEventListener("sign-confirmed", this.confirmed);
    this.view.deactivate();
    this.stage.stop();
  }

  private confirmed = (e: Event) => {
    const detail = (e as CustomEvent<SignConfirmedDetail>).detail;
    const handler = this.onConfirmed;
    this.close();
    handler?.(detail);
  };
}
