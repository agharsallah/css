/** "Übersetzen": sign in front of the camera -> glosses -> German sentence the user confirms or corrects. */

import { SignApi } from "../api";
import { errorText, h, pct } from "../dom";
import { Recorder, type RecorderState } from "../recorder";
import type { Stage } from "../stage";
import type { Frame, Mode, SignInResponse } from "../types";

/** Fired on window when the user confirms a sentence: the hook to send it on (e.g. to answer-engine). */
export interface SignConfirmedDetail {
  text: string;
  glosses: string[];
  locale: string;
  edited: boolean;
}

const MODES: [Mode, string, string][] = [
  ["sentence", "Satz", "Mehrere Gebärden; zwischen den Gebärden die Hände kurz senken (bis unter die Brust oder aus dem Bild)."],
  ["single", "Eine Gebärde", "Die ganze Aufnahme ist eine Gebärde."],
  ["spell", "Buchstabieren", "Fingeralphabet und Zahlen; jeden Buchstaben kurz halten."],
];

export class TranslateView {
  readonly root: HTMLElement;
  private recorder: Recorder;
  private mode: Mode = "sentence";
  private last?: SignInResponse;
  private ui: {
    button: HTMLButtonElement;
    auto: HTMLInputElement;
    hint: HTMLElement;
    status: HTMLElement;
    result: HTMLElement;
    history: HTMLElement;
  };
  private unsubscribe?: () => void;

  constructor(private stage: Stage, private api: SignApi) {
    const modeSelect = h("div", { class: "segmented", role: "radiogroup", "aria-label": "Modus" });
    for (const [mode, label] of MODES) {
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(mode === this.mode) }, label);
      b.addEventListener("click", () => {
        this.mode = mode;
        modeSelect.querySelectorAll("button").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
        this.ui.hint.textContent = MODES.find((m) => m[0] === mode)![2];
      });
      modeSelect.append(b);
    }
    const auto = h("input", { type: "checkbox", id: "auto" });
    auto.checked = true;
    const button = h("button", { type: "button", class: "primary big" }, "Start");
    this.ui = {
      button,
      auto,
      hint: h("p", { class: "hint" }, MODES[0][2]),
      status: h("p", { class: "status", "aria-live": "polite" }),
      result: h("div", { class: "result" }),
      history: h("ol", { class: "history" }),
    };
    this.root = h(
      "section",
      { class: "panel" },
      h("h2", {}, "Gebärden übersetzen"),
      modeSelect,
      this.ui.hint,
      h("label", { class: "check", for: "auto" }, auto, " Automatisch: startet, wenn die Hände erscheinen, endet, wenn sie gesenkt werden"),
      button,
      this.ui.status,
      this.ui.result,
      h("h3", {}, "Bestätigt"),
      this.ui.history,
    );

    this.recorder = new Recorder(
      { auto: true, stopAfterMs: 1200, maxMs: 30000, preRollFrames: 6 },
      (frames) => void this.send(frames),
      (s) => this.onState(s),
    );
    auto.addEventListener("change", () => this.recorder.configure({ auto: auto.checked }));
    button.addEventListener("click", () => void this.toggle());
  }

  activate() {
    this.unsubscribe = this.stage.subscribe((f, now) => this.recorder.push(f, now));
  }

  deactivate() {
    this.recorder.cancel();
    this.unsubscribe?.();
  }

  private async toggle() {
    if (this.recorder.state !== "idle") {
      this.recorder.state === "armed" ? this.recorder.cancel() : this.recorder.stop();
      return;
    }
    try {
      await this.stage.start();
      this.recorder.start();
    } catch (e) {
      this.ui.status.textContent = errorText(e);
      this.stage.setBadge("Fehler", "error");
    }
  }

  private onState(s: RecorderState) {
    this.stage.recording = s === "recording";
    const labels: Record<RecorderState, [string, string]> = {
      idle: ["Start", "Bereit"],
      armed: ["Abbrechen", "Warte auf Hände …"],
      recording: ["Stopp", "Aufnahme läuft"],
    };
    this.ui.button.textContent = labels[s][0];
    this.stage.setBadge(labels[s][1], s === "recording" ? "rec" : s === "armed" ? "armed" : "idle");
  }

  private async send(frames: Frame[]) {
    this.ui.status.textContent = `Erkenne ${frames.length} Bilder …`;
    try {
      this.last = await this.api.signIn(frames, { mode: this.mode, aspect: this.stage.aspect });
      this.ui.status.textContent = "";
      this.render(this.last);
    } catch (e) {
      this.ui.status.textContent = `Fehler: ${errorText(e)}`;
    }
  }

  private render(r: SignInResponse) {
    const chips = h("div", { class: "chips" });
    for (const s of r.signs) {
      const alts = s.alternatives.map((a) => `${a.gloss} ${pct(a.confidence)}`).join(" · ");
      chips.append(
        h(
          "span",
          { class: `chip ${s.gloss === "?" ? "unknown" : s.confidence < 0.6 ? "unsure" : ""}`, title: alts || "keine Alternativen" },
          h("b", {}, s.gloss),
          h("small", {}, pct(s.confidence)),
        ),
      );
    }
    const text = h("textarea", { rows: "2", "aria-label": "Erkannter Satz" }) as HTMLTextAreaElement;
    text.value = r.text_de;
    const confirm = h("button", { type: "button", class: "primary" }, "Stimmt so");
    const retry = h("button", { type: "button" }, "Nochmals");
    confirm.addEventListener("click", () => this.confirm(text.value.trim(), r));
    retry.addEventListener("click", () => {
      this.ui.result.replaceChildren();
      void this.toggle();
    });
    this.ui.result.replaceChildren(
      chips.childElementCount ? chips : h("p", { class: "muted" }, "Keine Gebärde erkannt."),
      h("label", { class: "field" }, "Habe ich Sie richtig verstanden? Sie können den Satz korrigieren.", text),
      h("div", { class: "row" }, confirm, retry),
      ...r.warnings.map((w) => h("p", { class: "warning" }, w)),
      h("p", { class: "muted small" }, `${r.locale} · ${r.recognizer} · ${r.composer}`),
    );
    text.focus();
  }

  private confirm(text: string, r: SignInResponse) {
    if (!text) return;
    const detail: SignConfirmedDetail = { text, glosses: r.glosses, locale: r.locale, edited: text !== r.text_de };
    window.dispatchEvent(new CustomEvent<SignConfirmedDetail>("sign-confirmed", { detail }));
    this.ui.history.prepend(h("li", {}, text, detail.edited ? h("small", {}, " (korrigiert)") : null));
    this.ui.result.replaceChildren();
  }
}
