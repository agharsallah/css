/** The input bar: one text field (typing always works), Send, the talk button and the sign-language button.
 *
 * Review: the transcript lands in the field, still editable. Words Speech-in was unsure of (`words[].flag`) are
 * underlined by a mirror layer behind the transparent field (a textarea cannot style its own text); the amounts
 * and negations to check (`read_back`) are shown above it. */

import type { ReadBack, TranscriptWord } from "../api/types";
import type { Snapshot } from "../state/machine";
import { bindTalk, type TalkHandlers } from "../voice/talk-input";
import { h, icon } from "./dom";
import type { TextKey } from "./i18n";
import type { TalkMode } from "./settings";

type T = (key: TextKey) => string;

export interface InputBarHandlers {
  send(text: string): void;
  openSign(): void;
  /** the field was emptied while a transcript was under review */
  reviewDropped(): void;
  talk: Omit<TalkHandlers, "sliding">;
}

const PUNCT = /^[.,;:!?¿¡"'«»„“”()[\]…]+|[.,;:!?¿¡"'«»„“”()[\]…]+$/g;
const bare = (w: string) => w.replace(PUNCT, "").toLowerCase();

export class InputBar {
  readonly root: HTMLFormElement;
  readonly text: HTMLTextAreaElement;
  private readonly mirror: HTMLDivElement;
  private readonly readBack: HTMLDivElement;
  private readonly hint: HTMLParagraphElement;
  private readonly sendBtn: HTMLButtonElement;
  private readonly talkBtn: HTMLButtonElement;
  private readonly signBtn: HTMLButtonElement;
  private readonly talkLabel: HTMLSpanElement;
  /** the words to underline: bare word -> flags, consumed in order */
  private flags: { word: string; flag: "low" | "check" }[] = [];
  private t: T;
  private mode: TalkMode = "ptt";

  constructor(t: T, private readonly handlers: InputBarHandlers) {
    this.t = t;
    this.text = h("textarea", { class: "input__text", rows: "1", name: "question", autocomplete: "off",
                                enterkeyhint: "send" });
    this.mirror = h("div", { class: "input__mirror", "aria-hidden": "true" });
    this.readBack = h("div", { class: "input__readback", hidden: true });
    this.hint = h("p", { class: "input__hint", "aria-live": "polite" });
    this.sendBtn = h("button", { type: "submit", class: "css-btn css-btn--ai input__send" }, icon("send"));
    this.talkLabel = h("span", { class: "visually-hidden" });
    this.talkBtn = h("button", { type: "button", class: "input__talk", "aria-pressed": "false" }, icon("mic"),
      this.talkLabel);
    this.signBtn = h("button", { type: "button", class: "input__sign" }, icon("sign"));
    this.root = h("form", { class: "input", "data-state": "idle" },
      this.readBack,
      h("div", { class: "input__row" },
        this.signBtn,
        h("div", { class: "input__field" }, this.mirror, this.text),
        this.talkBtn,
        this.sendBtn),
      this.hint);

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
      if (!this.text.value.trim() && this.root.classList.contains("input--review")) {
        this.clear();
        handlers.reviewDropped();
        return;
      }
      this.renderMirror();
    });
    this.text.addEventListener("scroll", () => (this.mirror.scrollTop = this.text.scrollTop));
    this.signBtn.addEventListener("click", () => handlers.openSign());
    bindTalk(this.talkBtn, { ...handlers.talk, sliding: (away) => this.sliding(away) });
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

  relabel(t: T): void {
    this.t = t;
    this.text.placeholder = t("placeholder");
    this.text.setAttribute("aria-label", t("placeholder"));
    this.sendBtn.setAttribute("aria-label", t("send"));
    this.sendBtn.title = t("send");
    this.signBtn.setAttribute("aria-label", t("sign"));
    this.signBtn.title = t("sign");
    this.setTalkMode(this.mode);
  }

  setTalkMode(mode: TalkMode): void {
    this.mode = mode;
    this.root.dataset.talkMode = mode;
    const label = mode === "ptt" ? this.t("talkHold") : this.t("talkTap");
    this.talkLabel.textContent = label;
    this.talkBtn.title = label;
  }

  /** Mirror the machine: what can be pressed, what the talk button shows. Typing stays possible in every state. */
  setState(snap: Snapshot): void {
    this.root.dataset.state = snap.state;
    const recording = snap.state === "recording";
    this.talkBtn.setAttribute("aria-pressed", String(recording));
    if (recording) this.say(this.mode === "ptt" ? this.t("talkSlide") : this.t("talkStop"));
    else if (this.hint.dataset.kind === "talk") this.say("");
  }

  /** A short line under the bar (talk hints, "recording cancelled"). */
  say(text: string, kind: "talk" | "info" = "talk"): void {
    this.hint.textContent = text;
    this.hint.dataset.kind = text ? kind : "";
  }

  private sliding(away: boolean): void {
    this.talkBtn.dataset.away = String(away);
  }

  /** Review mode: put the transcript in the field, underline the unsure words, show the read-back. */
  review(text: string, words: TranscriptWord[], readBack: ReadBack | null): void {
    this.flags = words.filter((w) => w.flag === "low" || w.flag === "check")
      .map((w) => ({ word: bare(w.word), flag: w.flag as "low" | "check" }));
    this.text.value = text;
    this.root.classList.toggle("input--review", true);
    this.renderMirror();
    this.renderReadBack(readBack);
    this.text.focus();
    this.text.setSelectionRange(text.length, text.length);
  }

  clear(): void {
    this.text.value = "";
    this.flags = [];
    this.root.classList.remove("input--review");
    this.mirror.replaceChildren();
    this.readBack.replaceChildren();
    this.readBack.hidden = true;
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
    const amounts = rb?.items.filter((i) => i.type === "amount") ?? [];
    const negations = rb?.items.filter((i) => i.type === "negation") ?? [];
    if (!rb && !this.flags.length) {
      this.readBack.hidden = true;
      return;
    }
    this.readBack.replaceChildren(
      h("span", { class: "input__readback-title" }, this.t("readBack")),
      ...amounts.map((a) => h("span", { class: `css-badge ${a.confidence < 0.5 ? "css-badge--warning" : "css-badge--info"}` },
        [a.label, a.text].filter(Boolean).join(" "))),
      ...negations.map((n) => h("span", { class: "css-badge css-badge--warning" }, `«${n.text}»`)),
      ...(this.flags.length ? [h("span", { class: "input__readback-hint" }, this.t("unsure"))] : []),
    );
    this.readBack.hidden = false;
  }
}
