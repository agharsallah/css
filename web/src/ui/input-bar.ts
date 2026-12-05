/** Fragen, the dock: one bar, three ways in (voice, keyboard, sign language). Exactly one filled button at a time,
 * and it is always the next thing to do:
 *
 *   idle, field empty     Mikrofon          idle, text present   Frage senden
 *   recording             Mikrofon (pressed, listening cyan); the field is the level bar, the seconds, the hint
 *   transcribing          none; "Verstehe …" and Abbrechen
 *   review                Frage senden; Neu aufnehmen, Verwerfen; the read-back row above the field
 *   sending, answering    none until text is typed (barge-in)
 *   speaking              Mikrofon (Stopp is on Hören)
 *
 * Review: the transcript lands in the field, still editable. Words Speech-in was unsure of (`words[].flag`) are
 * underlined by a mirror layer behind the transparent field (a textarea cannot style its own text): `low` wavy,
 * `check` dotted, so the cue does not rest on colour. The amounts and negations to check (`read_back`) are badges;
 * a tap on one selects its text in the field. */

import type { ReadBack, ReadBackItem, TranscriptWord } from "../api/types";
import type { Snapshot, State } from "../state/machine";
import { bindTalk, type TalkHandlers } from "../voice/talk-input";
import { h, icon } from "./dom";
import type { T } from "./i18n";
import type { TalkMode } from "./settings";

export interface InputBarHandlers {
  send(text: string): void;
  openSign(): void;
  /** review: Verwerfen (or the field was emptied) */
  reviewDropped(): void;
  /** review: Neu aufnehmen */
  rerecord(): void;
  /** transcribing: Abbrechen */
  cancelTranscribe(): void;
  /** the microphone's loudness and the recording's length, for the recording view */
  level(): number;
  elapsedMs(): number;
  talk: Omit<TalkHandlers, "sliding">;
}

/** Who Speech-in heard (TranscribeResult.dialect). */
export interface Heard {
  label: string;
  source?: string;
  use_for_voice?: boolean;
}

/** From here the seconds of a recording are set in the warning colour (Speech-in stops taking audio at 60 s). */
export const WARN_RECORDING_MS = 50_000;

const PUNCT = /^[.,;:!?¿¡"'«»„“”()[\]…]+|[.,;:!?¿¡"'«»„“”()[\]…]+$/g;
const bare = (w: string) => w.replace(PUNCT, "").toLowerCase();

type Filled = "mic" | "send" | "none";

export class InputBar {
  readonly root: HTMLFormElement;
  readonly text: HTMLTextAreaElement;
  readonly signBtn: HTMLButtonElement;
  private readonly mirror = h("div", { class: "dock__mirror", "aria-hidden": "true" });
  private readonly field: HTMLElement;
  private readonly review = h("div", { class: "dock__review", hidden: true });
  private readonly readBack = h("div", { class: "dock__readback" });
  private readonly heard = h("p", { class: "dock__heard" });
  private readonly recView: HTMLElement;
  private readonly levelBar = h("span", { class: "dock__level-bar" });
  private readonly level: HTMLElement;
  private readonly seconds = h("span", { class: "dock__seconds" });
  private readonly recHint = h("span", { class: "dock__rec-hint" });
  private readonly understanding = h("p", { class: "dock__understanding" });
  private readonly hint = h("p", { class: "dock__hint", "aria-live": "polite" });
  private readonly avail = h("p", { class: "dock__avail" });
  private readonly sendBtn: HTMLButtonElement;
  private readonly talkBtn: HTMLButtonElement;
  private readonly cancelBtn: HTMLButtonElement;
  private readonly discardBtn: HTMLButtonElement;
  private readonly rerecordBtn: HTMLButtonElement;
  private readonly unsureHint = h("span", { class: "dock__unsure" });
  /** the words to underline: bare word -> flags, consumed in order */
  private flags: { word: string; flag: "low" | "check" }[] = [];
  private t: T;
  private mode: TalkMode = "review";
  private state: State = "idle";
  private signOpen = false;
  private voiceDown: string | null = null;
  private signDown: string | null = null;
  private frame = 0;

  constructor(t: T, private readonly handlers: InputBarHandlers) {
    this.t = t;
    this.text = h("textarea", { class: "dock__text", rows: "1", name: "question", autocomplete: "off",
                                enterkeyhint: "send" });
    this.field = h("div", { class: "dock__field" }, this.mirror, this.text);
    this.level = h("span", { class: "dock__level", role: "meter", "aria-valuemin": "0", "aria-valuemax": "100" },
      this.levelBar);
    this.recView = h("div", { class: "dock__rec", hidden: true }, this.level, this.seconds, this.recHint);
    const labelled = (cls: string, name: Parameters<typeof icon>[0], type: "button" | "submit" = "button") =>
      h("button", { type, class: cls }, icon(name), h("span", { class: "dock__label" }));
    this.signBtn = labelled("dock__btn dock__sign", "sign");
    this.talkBtn = labelled("dock__btn dock__talk", "mic");
    this.talkBtn.setAttribute("aria-pressed", "false");
    this.sendBtn = labelled("dock__btn dock__send", "send", "submit");
    this.cancelBtn = h("button", { type: "button", class: "dock__btn dock__cancel" });
    this.discardBtn = h("button", { type: "button", class: "dock__btn dock__discard" });
    this.rerecordBtn = h("button", { type: "button", class: "dock__btn dock__rerecord" });
    this.review.append(this.readBack, this.heard);
    this.root = h("form", { class: "dock", "data-state": "idle", "data-filled": "mic" },
      h("div", { class: "dock__inner" },
        this.review,
        h("div", { class: "dock__row" },
          this.signBtn, this.field, this.recView, this.understanding, this.cancelBtn, this.talkBtn, this.sendBtn),
        h("div", { class: "dock__review-actions" }, this.unsureHint, this.discardBtn, this.rerecordBtn),
        this.hint,
        this.avail));

    this.root.addEventListener("submit", (e) => {
      e.preventDefault();
      this.submit();
    });
    this.text.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        this.submit();
      }
    });
    this.text.addEventListener("input", () => {
      if (!this.text.value.trim() && this.state === "review") {
        this.clear();
        handlers.reviewDropped();
        return;
      }
      this.renderMirror();
      this.render();
    });
    this.text.addEventListener("scroll", () => (this.mirror.scrollTop = this.text.scrollTop));
    this.signBtn.addEventListener("click", () => handlers.openSign());
    this.cancelBtn.addEventListener("click", () => handlers.cancelTranscribe());
    this.discardBtn.addEventListener("click", () => {
      this.clear();
      handlers.reviewDropped();
      this.text.focus();
    });
    this.rerecordBtn.addEventListener("click", () => handlers.rerecord());
    bindTalk(this.talkBtn, { ...handlers.talk, sliding: (away) => (this.talkBtn.dataset.away = String(away)) });
    this.relabel(t);
  }

  private submit(): void {
    const text = this.text.value.trim();
    if (!text) {
      this.text.focus();
      return;
    }
    this.handlers.send(text);
  }

  private setLabel(btn: HTMLButtonElement, text: string): void {
    btn.querySelector(".dock__label")!.textContent = text;
  }

  relabel(t: T): void {
    this.t = t;
    this.text.placeholder = t("placeholder");
    this.text.setAttribute("aria-label", t("placeholder"));
    this.setLabel(this.sendBtn, t("send"));
    this.setLabel(this.signBtn, t("sign"));
    this.setLabel(this.talkBtn, t("mic"));
    this.cancelBtn.textContent = t("cancel");
    this.discardBtn.replaceChildren(icon("trash"), t("discard"));
    this.rerecordBtn.replaceChildren(icon("redo"), t("rerecord"));
    this.understanding.textContent = t("state.transcribing");
    this.unsureHint.textContent = this.flags.length ? t("unsure") : "";
    this.level.setAttribute("aria-label", t("recLevel"));
    this.setTalkMode(this.mode);
    this.renderAvailability();
  }

  setTalkMode(mode: TalkMode): void {
    this.mode = mode;
    this.root.dataset.talkMode = mode;
    const hint = mode === "ptt" ? this.t("talkHold") : this.t("talkTap");
    this.talkBtn.title = hint;
    this.recHint.textContent = mode === "ptt" ? this.t("talkSlide") : this.t("talkStop");
  }

  /** Mirror the machine: what can be pressed, which button is filled. Typing stays possible in every state but
   * recording and transcribing. */
  setState(snap: Snapshot): void {
    const was = this.state;
    this.state = snap.state;
    this.root.dataset.state = snap.state;
    const recording = snap.state === "recording";
    this.talkBtn.setAttribute("aria-pressed", String(recording));
    this.recView.hidden = !recording;
    this.field.hidden = recording || snap.state === "transcribing";
    this.understanding.hidden = snap.state !== "transcribing";
    this.cancelBtn.hidden = snap.state !== "transcribing";
    this.review.hidden = snap.state !== "review";
    if (snap.state !== "review" && was === "review") this.clearReview();
    if (recording) this.startMeter();
    else this.stopMeter();
    if (recording && this.hint.dataset.kind === "info") this.say("");
    this.render();
  }

  /** Sign mode is open beside the dock: its own Start is the next thing to do, the mic is not filled. */
  setSignOpen(open: boolean): void {
    this.signOpen = open;
    this.signBtn.setAttribute("aria-expanded", String(open));
    this.render();
  }

  /** `features` of /v1/config: a part that is down disables its button, with the reviewed text as its reason. */
  setAvailability(voiceDown: string | null, signDown: string | null): void {
    this.voiceDown = voiceDown;
    this.signDown = signDown;
    this.renderAvailability();
  }

  private renderAvailability(): void {
    this.talkBtn.disabled = !!this.voiceDown;
    this.talkBtn.title = this.voiceDown ?? (this.mode === "ptt" ? this.t("talkHold") : this.t("talkTap"));
    this.rerecordBtn.disabled = !!this.voiceDown;
    this.signBtn.disabled = !!this.signDown;
    this.signBtn.title = this.signDown ?? this.t("sign");
    const lines = [this.voiceDown, this.signDown].filter((l, i, all): l is string => !!l && all.indexOf(l) === i);
    this.avail.textContent = lines.join(" ");
    this.avail.hidden = !lines.length;
    this.render();
  }

  private filled(): Filled {
    const text = !!this.text.value.trim();
    switch (this.state) {
      case "idle":
      case "error":
        return text ? "send" : this.voiceDown || this.signOpen ? "none" : "mic";
      case "speaking":
        return text ? "send" : this.voiceDown ? "none" : "mic";
      case "recording":
        return "mic";
      case "review":
        return "send";
      case "sending":
      case "answering":
        return text ? "send" : "none";
      default:
        return "none";
    }
  }

  private render(): void {
    const filled = this.filled();
    this.root.dataset.filled = filled;
    const text = !!this.text.value.trim();
    // the send button is there when there is something to send
    this.sendBtn.hidden = !(text || this.state === "review");
    this.talkBtn.hidden = this.state === "transcribing" || this.state === "review";
    this.signBtn.hidden = this.state === "recording" || this.state === "transcribing" || this.state === "review";
    this.sendBtn.classList.toggle("is-filled", filled === "send");
    this.talkBtn.classList.toggle("is-filled", filled === "mic");
  }

  /** A short line under the bar (talk hints, "recording cancelled", a reviewed failure text). */
  say(text: string, kind: "talk" | "info" | "alert" = "info"): void {
    this.hint.textContent = text;
    this.hint.dataset.kind = text ? kind : "";
    if (kind === "alert" && text) this.hint.setAttribute("role", "alert");
    else this.hint.removeAttribute("role");
  }

  focusField(): void {
    this.text.focus();
  }

  // --- recording view -------------------------------------------------------------------------------------
  private startMeter(): void {
    cancelAnimationFrame(this.frame);
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    let lastSecond = -1;
    const step = () => {
      const level = this.handlers.level();
      if (!reduced) this.levelBar.style.setProperty("--level", level.toFixed(3));
      this.level.setAttribute("aria-valuenow", String(Math.round(level * 100)));
      const ms = this.handlers.elapsedMs();
      const s = Math.floor(ms / 1000);
      if (s !== lastSecond) {
        lastSecond = s;
        this.seconds.textContent = this.t("elapsed", { s });
        this.recView.dataset.warn = String(ms >= WARN_RECORDING_MS);
      }
      this.frame = requestAnimationFrame(step);
    };
    this.seconds.textContent = this.t("elapsed", { s: 0 });
    this.recView.dataset.warn = "false";
    this.frame = requestAnimationFrame(step);
  }

  private stopMeter(): void {
    cancelAnimationFrame(this.frame);
    this.levelBar.style.setProperty("--level", "0");
  }

  // --- review -------------------------------------------------------------------------------------------------
  /** Put the transcript in the field, underline the unsure words, show the read-back and who was heard. */
  showReview(text: string, words: TranscriptWord[], readBack: ReadBack | null, heard: Heard | null): void {
    this.flags = words.filter((w) => w.flag === "low" || w.flag === "check")
      .map((w) => ({ word: bare(w.word), flag: w.flag as "low" | "check" }));
    this.text.value = text;
    this.renderMirror();
    this.renderReadBack(readBack);
    this.renderHeard(heard);
    this.unsureHint.textContent = this.flags.length ? this.t("unsure") : "";
    this.review.hidden = false;
    this.render();
    this.text.focus();
    this.text.setSelectionRange(text.length, text.length);
  }

  clear(): void {
    this.text.value = "";
    this.clearReview();
    this.render();
  }

  private clearReview(): void {
    this.flags = [];
    this.mirror.replaceChildren();
    this.readBack.replaceChildren();
    this.heard.textContent = "";
    this.unsureHint.textContent = "";
    this.review.hidden = true;
  }

  get value(): string {
    return this.text.value.trim();
  }

  private renderMirror(): void {
    if (!this.flags.length) {
      this.mirror.replaceChildren();
      return;
    }
    const pending = [...this.flags];
    const parts: (Node | string)[] = [];
    for (const token of this.text.value.split(/(\s+)/)) {
      const i = token.trim() ? pending.findIndex((f) => f.word === bare(token)) : -1;
      if (i < 0) {
        parts.push(token);
        continue;
      }
      const [f] = pending.splice(i, 1);
      parts.push(h("mark", { class: `flag flag--${f!.flag}` }, token));
    }
    parts.push("​");  // keeps a trailing newline's height
    this.mirror.replaceChildren(...parts);
  }

  private renderReadBack(rb: ReadBack | null): void {
    const items = rb?.items ?? [];
    if (!items.length) {
      this.readBack.replaceChildren();
      this.readBack.hidden = true;
      return;
    }
    this.readBack.hidden = false;
    this.readBack.replaceChildren(
      h("span", { class: "dock__readback-title" }, this.t("readBack")),
      ...items.map((item) => this.badge(item)));
  }

  /** amount: label + text; negation: «text». Unsure (confidence < 0.5): a warning badge with an icon. A tap selects
   * the item's text in the field, so a wrong number is one tap and a few keys away. */
  private badge(item: ReadBackItem): HTMLButtonElement {
    const unsure = item.confidence < 0.5;
    const label = item.type === "negation" ? `«${item.text}»` : [item.label, item.text].filter(Boolean).join(" ");
    const btn = h("button", { type: "button",
                              class: `css-badge dock__badge ${unsure || item.type === "negation" ? "css-badge--warning" : "css-badge--info"}` },
      unsure ? icon("warning") : null, label);
    btn.addEventListener("click", () => {
      const at = this.text.value.toLowerCase().indexOf(item.text.toLowerCase());
      this.text.focus();
      if (at >= 0) this.text.setSelectionRange(at, at + item.text.length);
    });
    return btn;
  }

  /** "Gehört als Basel (gewählt)" for the picker's dialect, "Gehört als Basel" for the classifier's, nothing for a
   * language default or a fallback. A dialect heard but not used for the voice: the answer is spoken in Hochdeutsch. */
  private renderHeard(heard: Heard | null): void {
    const t = this.t;
    if (!heard || (heard.source !== "ui" && heard.source !== "classifier")) {
      this.heard.textContent = "";
      return;
    }
    const line = t("heardAs", { label: heard.label }) + (heard.source === "ui" ? ` (${t("chosen")})` : "");
    this.heard.replaceChildren(line, heard.use_for_voice === false ? h("span", {}, ` ${t("heardStandard")}`) : "");
  }
}

