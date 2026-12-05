/** Hören, the ear: the avatar (the voice orb when its files are missing) on the brand's flat dark blue, the state
 * line, the spoken text as a caption, which variety was spoken, and the voice controls (the voice chip, sound
 * on/off, Stopp). From 64em it is the left column; below it is a 4rem strip (orb) or a 12rem band (3D avatar) that
 * folds to the strip.
 *
 * State line (role=status): the machine's state and the stage texts, "Stimme wird vorbereitet …" until the voice
 * is audible, and from 5 s into a turn the elapsed seconds (a client timer: honest about a long wait). */

import type { LocaleInfo, TurnResult } from "../api/types";
import type { Snapshot, State } from "../state/machine";
import type { SpeechStart } from "../voice/speaker";
import { h, icon } from "./dom";
import { stateLabel, UI_LANGUAGES, type T } from "./i18n";
import type { SettingsStore } from "./settings";
import type { VoicePanel } from "./voice-panel";

export type SpeechPhase = "none" | "preparing" | "playing";

const TURN_STATES: State[] = ["transcribing", "sending", "answering"];
const ELAPSED_FROM_MS = 5000;

export interface HoerenHandlers {
  /** "Stopp": the voice ends at once */
  stop(): void;
}

/** What Hören says about the voice of one answer: which variety spoke (against the turn's locale, after the
 * call: the locale that really spoke, so a tts-api fallback shows), where the sources are, or that the answer
 * was not spoken. */
export function spokenLines(t: T, locales: LocaleInfo[], result: TurnResult, spoken: string | null): string[] {
  if (!spoken) return [t("textOnly")];
  const variety = (code: string): string => {
    const loc = locales.find((l) => l.code === code);
    if (!loc) return code;
    if (loc.kind === "dialect") return code === "gsw" ? t("dialect") : t("dialectOf", { label: loc.label });
    if (loc.language === "de") return t("standardGerman");
    return (UI_LANGUAGES as readonly string[]).includes(loc.language) ? t(`lang.${loc.language as "de"}`) : loc.label;
  };
  const chosen = locales.find((l) => l.code === result.locale);
  const lines = [chosen?.kind === "dialect" && spoken !== result.locale
    ? t("spokenInstead", { spoken: variety(spoken), chosen: variety(result.locale) })
    : t("spokenIn", { variety: variety(spoken) })];
  const n = result.citations.length;
  if (n && !result.fallback) lines.push(n === 1 ? t("sourcesInAnswerOne") : t("sourcesInAnswer", { n }));
  return lines;
}

export class Hoeren {
  readonly root: HTMLElement;
  readonly figure: HTMLElement;
  private readonly status = h("p", { class: "hoeren__status", role: "status" });
  private readonly loadingLine = h("p", { class: "hoeren__loading", hidden: true });
  private readonly caption = h("blockquote", { class: "hoeren__caption" });
  private readonly spokenLine = h("p", { class: "hoeren__spoken" });
  private readonly noticeLine = h("p", { class: "hoeren__notice", role: "status" });
  private readonly muteBtn = h("button", { type: "button", class: "hoeren__btn", "aria-pressed": "false" });
  private readonly stopBtn = h("button", { type: "button", class: "hoeren__btn hoeren__stop", hidden: true });
  private readonly foldBtn = h("button", { type: "button", class: "hoeren__btn hoeren__fold", "aria-expanded": "true" });
  private snap: Snapshot = { state: "idle", stage: null, from: "idle" };
  private phase: SpeechPhase = "none";
  private turnStart = 0;
  private tick = 0;
  private frame = 0;
  private greetingText = "";
  private t: T;

  constructor(t: T, private readonly store: SettingsStore, voice: VoicePanel, handlers: HoerenHandlers) {
    this.t = t;
    this.figure = h("div", { class: "hoeren__figure" });
    this.root = h("section", { class: "hoeren", "data-figure": "orb", "data-phase": "none" },
      this.figure,
      h("div", { class: "hoeren__text" }, this.status, this.loadingLine, this.caption, this.spokenLine, this.noticeLine),
      h("div", { class: "hoeren__controls" }, voice.root, this.muteBtn, this.stopBtn, this.foldBtn));
    this.muteBtn.addEventListener("click", () => store.set({ muted: !store.get().muted }));
    this.stopBtn.addEventListener("click", () => handlers.stop());
    this.foldBtn.addEventListener("click", () => store.set({ bandFolded: !store.get().bandFolded }));
    store.subscribe(() => this.renderControls());
    this.relabel(t);
  }

  relabel(t: T): void {
    this.t = t;
    this.root.setAttribute("aria-label", t("voice"));
    this.stopBtn.replaceChildren(icon("stop"), h("span", {}, t("stop")));
    this.renderControls();
    this.renderStatus();
  }

  private renderControls(): void {
    const t = this.t;
    const s = this.store.get();
    // a toggle: "Ton aus", pressed while the sound is off (the icon says it too)
    this.muteBtn.replaceChildren(icon(s.muted ? "muted" : "speaker"),
      h("span", { class: "hoeren__btn-label" }, t("mute")));
    this.muteBtn.setAttribute("aria-pressed", String(s.muted));
    this.muteBtn.title = s.muted ? t("unmute") : t("mute");
    this.root.dataset.folded = String(s.bandFolded);
    this.foldBtn.setAttribute("aria-expanded", String(!s.bandFolded));
    this.foldBtn.setAttribute("aria-label", s.bandFolded ? t("unfoldBand") : t("foldBand"));
    this.foldBtn.title = s.bandFolded ? t("unfoldBand") : t("foldBand");
    this.foldBtn.replaceChildren(icon("chevron"));
  }

  /** "orb" or "3d": the 3D avatar fills the pane (a 12rem band under 64em); the orb uses the 4rem strip. */
  setFigure(kind: "orb" | "3d"): void {
    this.root.dataset.figure = kind;
  }

  /** While the 3D avatar loads: "Avatar wird geladen … 42 %"; null when done (or not loading). */
  setLoading(percent: number | null): void {
    this.loadingLine.hidden = percent === null;
    if (percent !== null) this.loadingLine.textContent = `${this.t("avatarLoading")} ${Math.round(percent)} %`;
  }

  /** Before the first question: the character's greeting (German) or `welcome`, shown, never spoken. */
  greeting(text: string): void {
    this.greetingText = text;
    if (this.caption.dataset.kind === "greeting" || !this.caption.dataset.kind) this.showGreeting();
  }

  private showGreeting(): void {
    this.caption.dataset.kind = "greeting";
    this.caption.removeAttribute("aria-hidden");
    this.caption.replaceChildren(this.greetingText);
  }

  /** New conversation: the greeting again, nothing spoken. */
  reset(): void {
    this.endCaption();
    this.spokenLine.textContent = "";
    this.noticeLine.textContent = "";
    this.showGreeting();
  }

  /** A turn starts: the last answer's caption, variety line and notice go. */
  turnStarted(): void {
    this.endCaption();
    this.caption.dataset.kind = "none";
    this.caption.replaceChildren();
    this.spokenLine.textContent = "";
    this.noticeLine.textContent = "";
  }

  // --- the machine and the voice ----------------------------------------------------------------------------
  setState(snap: Snapshot): void {
    const was = TURN_STATES.includes(this.snap.state);
    const is = TURN_STATES.includes(snap.state);
    if (is && !was) {
      this.turnStart = performance.now();
      window.clearInterval(this.tick);
      this.tick = window.setInterval(() => this.renderStatus(), 1000);
    } else if (!is && was) {
      window.clearInterval(this.tick);
      this.turnStart = 0;
    }
    this.snap = snap;
    this.renderStatus();
  }

  /** The voice of an answer: being prepared (the /v1/speech call), audible (caption when it was a spoken
   * question), or over. */
  speech(phase: SpeechPhase, start?: SpeechStart & { caption: boolean }): void {
    this.phase = phase;
    this.root.dataset.phase = phase;
    this.stopBtn.hidden = phase === "none";
    if (phase === "playing" && start?.caption) this.startCaption(start);
    if (phase === "none") this.endCaption();
    this.renderStatus();
  }

  /** Which variety was spoken, or "Antwort als Text". */
  spoken(lines: string[]): void {
    this.spokenLine.textContent = lines.join(" · ");
  }

  /** A reviewed text said once (tts-api down). */
  notice(text: string): void {
    this.noticeLine.textContent = text;
  }

  private renderStatus(): void {
    const t = this.t;
    let text: string;
    if (this.phase === "preparing" && !TURN_STATES.includes(this.snap.state)) text = t("preparing");
    else if (this.phase === "playing") text = t("state.speaking");
    else if (this.snap.state === "speaking") text = t("preparing");
    else text = stateLabel(t, this.snap.state, this.snap.stage);
    if (this.turnStart) {
      const ms = performance.now() - this.turnStart;
      if (ms >= ELAPSED_FROM_MS) text = `${text} · ${t("elapsed", { s: Math.floor(ms / 1000) })}`;
    }
    if (this.status.textContent !== text) this.status.textContent = text;
  }

  // --- the caption --------------------------------------------------------------------------------------------
  /** The spoken text under the avatar, as a quotation. With word timings the word being spoken is set in weight
   * 500 and the caption follows it; without (the orb's stream, a voice without timings) it stands still. Hidden
   * from screen readers while the audio plays: the same content is on the sheet. */
  private startCaption(start: SpeechStart): void {
    cancelAnimationFrame(this.frame);
    const timed = !!(start.words?.length && start.wtimes?.length === start.words.length);
    this.caption.dataset.kind = "spoken";
    this.caption.dataset.timed = String(timed);
    this.caption.setAttribute("aria-hidden", "true");
    this.caption.scrollTop = 0;
    if (!timed) {
      this.caption.replaceChildren(start.text);
      return;
    }
    const spans = start.words!.map((w) => h("span", { class: "hoeren__word" }, w));
    this.caption.replaceChildren(...spans.flatMap((s, i) => (i ? [" ", s] : [s])));
    const t0 = performance.now();
    const times = start.wtimes!;
    let current = -1;
    const step = () => {
      const now = performance.now() - t0;
      let i = current;
      while (i + 1 < times.length && times[i + 1]! <= now) i++;
      if (i !== current) {
        spans[current]?.removeAttribute("data-current");
        current = i;
        const span = spans[i];
        if (span) {
          span.dataset.current = "true";
          const top = span.offsetTop - this.caption.offsetTop;
          if (top + span.offsetHeight > this.caption.scrollTop + this.caption.clientHeight || top < this.caption.scrollTop) {
            this.caption.scrollTop = top;
          }
        }
      }
      if (current < times.length - 1) this.frame = requestAnimationFrame(step);
    };
    this.frame = requestAnimationFrame(step);
  }

  private endCaption(): void {
    cancelAnimationFrame(this.frame);
    this.caption.querySelector("[data-current]")?.removeAttribute("data-current");
    this.caption.removeAttribute("aria-hidden");
  }
}
