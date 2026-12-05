/** "Übersetzen": sign in front of the camera -> glosses -> German sentence the user confirms or corrects. */

import { SignApi } from "../api";
import { errorText, h, pct } from "../dom";
import { Recorder, type RecorderState } from "../recorder";
import type { Stage } from "../stage";
import type { Frame, Mode, SignInResponse } from "../types";
import { alert, button, card, chip, emptyState, field, icon, section, segmented, setButton, setStatus, switchField, type IconName } from "../ui";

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
    const modeSelect = segmented<Mode>({
      label: "Modus",
      options: MODES.map(([value, label]) => ({ value, label })),
      value: this.mode,
      onChange: (mode) => {
        this.mode = mode;
        this.ui.hint.lastChild!.textContent = MODES.find((m) => m[0] === mode)![2];
      },
    });
    const auto = h("input", { type: "checkbox", id: "auto" });
    auto.checked = true;
    const startButton = button({ label: "Start", icon: "play", variant: "primary", size: "lg" });
    this.ui = {
      button: startButton,
      auto,
      hint: h("p", { class: "mode-hint" }, icon("info"), h("span", {}, MODES[0][2])),
      status: h("p", { class: "status", "aria-live": "polite" }),
      result: h("div", { class: "result" }),
      history: h("ol", { class: "history" }),
    };
    this.root = card(
      { title: "Gebärden übersetzen", subtitle: "Ganze Sätze in einer Aufnahme: gebärden, prüfen, bestätigen.", icon: "message" },
      modeSelect.root,
      this.ui.hint,
      switchField({ label: "Automatisch", hint: "Startet, wenn die Hände erscheinen, endet, wenn sie gesenkt werden", input: auto }),
      h("div", { class: "row" }, startButton),
      this.ui.status,
      this.ui.result,
      section("Bestätigt",
        this.ui.history,
        emptyState({ icon: "check", title: "Noch nichts bestätigt", text: "Bestätigte Sätze erscheinen hier.", compact: true })),
    );

    this.recorder = new Recorder(
      { auto: true, stopAfterMs: 1200, maxMs: 30000, preRollFrames: 6 },
      (frames) => void this.send(frames),
      (s) => this.onState(s),
    );
    auto.addEventListener("change", () => this.recorder.configure({ auto: auto.checked }));
    startButton.addEventListener("click", () => void this.toggle());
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
    const look: Record<RecorderState, [IconName, "primary" | "secondary" | "danger"]> = {
      idle: ["play", "primary"],
      armed: ["x", "secondary"],
      recording: ["stop", "danger"],
    };
    setButton(this.ui.button, { label: labels[s][0], icon: look[s][0], variant: look[s][1] });
    this.stage.setBadge(labels[s][1], s === "recording" ? "rec" : s === "armed" ? "armed" : "idle");
  }

  private async send(frames: Frame[]) {
    setStatus(this.ui.status, `Erkenne ${frames.length} Bilder …`, { busy: true });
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
        chip({
          label: s.gloss,
          tone: s.gloss === "?" ? "error" : s.confidence < 0.6 ? "warning" : "neutral",
          confidence: s.confidence,
          title: alts || "keine Alternativen",
          class: s.gloss === "?" ? "unknown" : s.confidence < 0.6 ? "unsure" : "",
        }),
      );
    }
    const text = h("textarea", { rows: "2", "aria-label": "Erkannter Satz" }) as HTMLTextAreaElement;
    text.value = r.text_de;
    const confirm = button({ label: "Stimmt so", icon: "check", variant: "primary" });
    const retry = button({ label: "Nochmals", icon: "refresh", variant: "secondary" });
    confirm.addEventListener("click", () => this.confirm(text.value.trim(), r));
    retry.addEventListener("click", () => {
      this.ui.result.replaceChildren();
      void this.toggle();
    });
    this.ui.result.replaceChildren(
      chips.childElementCount ? chips : emptyState({ icon: "hand", title: "Keine Gebärde erkannt.", text: "Hände deutlich ins Bild heben und nochmals versuchen.", compact: true }),
      h("div", { class: "confirm-box" },
        field("Habe ich Sie richtig verstanden? Sie können den Satz korrigieren.", text),
        h("div", { class: "row" }, confirm, retry)),
      ...r.warnings.map((w) => alert(w, "warning")),
      h("p", { class: "meta-line" }, `${r.locale} · ${r.recognizer} · ${r.composer}`),
    );
    text.focus();
  }

  private confirm(text: string, r: SignInResponse) {
    if (!text) return;
    const detail: SignConfirmedDetail = { text, glosses: r.glosses, locale: r.locale, edited: text !== r.text_de };
    window.dispatchEvent(new CustomEvent<SignConfirmedDetail>("sign-confirmed", { detail }));
    this.ui.history.prepend(h("li", {}, icon("check"), h("span", {}, text, detail.edited ? h("small", {}, " (korrigiert)") : null)));
    this.ui.result.replaceChildren();
  }
}
