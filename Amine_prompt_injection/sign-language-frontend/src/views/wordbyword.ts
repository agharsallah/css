/** "Wort für Wort": the easiest way in for new users. One sign per take, the user picks the right word from the
 * top 4, the picked words become a sentence (Apertus) the user confirms.
 *
 * Why: cutting a sentence into signs and recognising a new person's signing both fail often; here neither has
 * to work. Each pick can also be saved as a training sample in the user's own signing ("Aus Korrekturen
 * lernen"), so recognition gets better the more someone uses it. */

import { SignApi } from "../api";
import { errorText, fill, h, pct } from "../dom";
import { SignPlayer } from "../player/player";
import { Recorder, type RecorderState } from "../recorder";
import type { Stage } from "../stage";
import type { Candidate, Frame, SignInResponse, VocabularyEntry } from "../types";
import { alert, badge, button, card, chip, emptyState, field, iconButton, meter, section, selectField, setButton, setStatus, spinner, switchField, toast } from "../ui";
import type { SignConfirmedDetail } from "./translate";

const SIGNER_KEY = "sign-language.signer";
const LEARN_KEY = "sign-language.learn";
const SCOPE_KEY = "sign-language.scope";
const CHOICES = 4;

type Scope = "demo" | "all";

export class WordByWordView {
  readonly root: HTMLElement;
  private recorder: Recorder;
  private player = new SignPlayer();
  private vocab = new Map<string, VocabularyEntry>();
  private demoGlosses: string[] = [];
  private scope: Scope = (localStorage.getItem(SCOPE_KEY) as Scope) || "demo";
  private picked: string[] = [];
  private lastFrames: Frame[] | null = null;
  private lastResult: SignInResponse | null = null;
  private running = false;
  private showing: string | null = null;
  private unsubscribe?: () => void;
  private ui = {
    start: button({ label: "Start", icon: "play", variant: "primary", size: "lg" }),
    step: h("p", { class: "wbw-step", "aria-live": "polite" }),
    choices: h("div", { class: "choices" }),
    sentence: h("div", { class: "chips sentence" }),
    result: h("div", { class: "result" }),
    status: h("p", { class: "status", "aria-live": "polite" }),
    learn: h("input", { type: "checkbox", id: "wbw-learn" }) as HTMLInputElement,
    scope: h("select", { "aria-label": "Wortschatz" }) as HTMLSelectElement,
    other: h("input", { type: "text", list: "wbw-vocab", placeholder: "Anderes Wort … (tippen)" }) as HTMLInputElement,
    list: h("datalist", { id: "wbw-vocab" }),
    compose: button({ label: "Satz bilden", icon: "sparkles", variant: "ai", kbd: "Enter", title: "Apertus bildet aus den Wörtern einen Satz (Enter)" }),
  };
  private onKey = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement)?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (this.lastResult && /^[1-4]$/.test(e.key)) {
      const c = this.candidates()[Number(e.key) - 1];
      if (c) void this.pick(c.gloss);
    } else if (e.key === "r" || e.key === "R") this.retry();
    else if (e.key === "Backspace") this.undo();
    else if (e.key === "Enter" && this.picked.length) void this.composeSentence();
    else if (this.showing && this.player.key(e)) {
      /* handled by the player */
    } else return;
    e.preventDefault();
  };

  constructor(private stage: Stage, private api: SignApi) {
    const ui = this.ui;
    ui.learn.checked = localStorage.getItem(LEARN_KEY) !== "0";
    ui.learn.addEventListener("change", () => localStorage.setItem(LEARN_KEY, ui.learn.checked ? "1" : "0"));
    ui.scope.append(
      h("option", { value: "demo" }, "Versicherungs-Wörter (Demo, ~30)"),
      h("option", { value: "all" }, "Alle Wörter"),
    );
    ui.scope.value = this.scope;
    ui.scope.addEventListener("change", () => {
      this.scope = ui.scope.value as Scope;
      localStorage.setItem(SCOPE_KEY, this.scope);
    });
    ui.other.addEventListener("change", () => {
      const g = this.resolveGloss(ui.other.value);
      if (g) void this.pick(g);
      else ui.status.textContent = `„${ui.other.value}“ ist nicht im Wortschatz.`;
      ui.other.value = "";
    });
    ui.start.addEventListener("click", () => void (this.running ? this.stop() : this.begin()));
    ui.compose.addEventListener("click", () => void this.composeSentence());
    const clear = button({ label: "Neu", variant: "ghost" });
    clear.addEventListener("click", () => {
      this.picked = [];
      fill(ui.result);
      this.renderSentence();
    });
    const undo = button({ label: "Letztes Wort", icon: "backspace", variant: "ghost", title: "Letztes Wort entfernen (Backspace)" });
    undo.addEventListener("click", () => this.undo());

    this.root = card(
      { title: "Wort für Wort", subtitle: "Der einfachste Einstieg: ein Wort pro Aufnahme.", icon: "words", actions: [badge("Empfohlen", "success")] },
      h(
        "ol",
        { class: "steps" },
        h("li", {}, h("span", {}, h("b", {}, "Hände heben"), ", ", h("b", {}, "ein"), " Wort gebärden, Hände ganz senken.")),
        h("li", {}, h("span", {}, "Das richtige Wort antippen (oder Taste 1–4). Nicht dabei? „Nochmal“ oder tippen.")),
        h("li", {}, h("span", {}, "Nächstes Wort. Am Ende: ", h("b", {}, "Satz bilden"), ", prüfen, bestätigen.")),
      ),
      h("div", { class: "wbw-controls" }, ui.start, selectField(ui.scope)),
      switchField({ label: "Aus Korrekturen lernen", hint: "Jede Auswahl wird als eigene Aufnahme gespeichert; löschbar unter Trainieren.", input: ui.learn }),
      ui.step,
      ui.choices,
      ui.status,
      section("Ihr Satz", ui.sentence, h("div", { class: "compose-row" }, ui.compose, undo, clear)),
      ui.result,
      ui.list,
    );

    this.recorder = new Recorder(
      { auto: true, stopAfterMs: 700, maxMs: 6000, preRollFrames: 6 },
      (frames) => void this.recognize(frames),
      (s) => this.onRecorder(s),
    );
    this.renderSentence();
    this.setStep("Start drücken, dann das erste Wort gebärden.");
  }

  async activate() {
    window.addEventListener("keydown", this.onKey);
    this.unsubscribe = this.stage.subscribe((f, now) => this.recorder.push(f, now));
    if (this.showing) this.showPlayer();
    if (this.vocab.size) return;
    try {
      const v = await this.api.vocabulary();
      for (const s of v.signs) this.vocab.set(s.gloss, s);
      fill(this.ui.list, ...v.signs.filter((s) => s.samples).map((s) => h("option", { value: s.gloss }, s.text)));
    } catch (e) {
      this.ui.status.textContent = `Wortschatz: ${errorText(e)}`;
    }
    try {
      const index = (await (await fetch("/demo/index.json")).json()) as { glosses: string[] }[];
      this.demoGlosses = [...new Set(index.flatMap((s) => s.glosses))];
    } catch {
      this.demoGlosses = [];
      this.ui.scope.value = this.scope = "all";
      this.ui.scope.querySelector("option[value=demo]")?.setAttribute("disabled", "");
    }
  }

  deactivate() {
    window.removeEventListener("keydown", this.onKey);
    this.recorder.cancel();
    this.running = false;
    setButton(this.ui.start, { label: "Start", icon: "play", variant: "primary" });
    this.unsubscribe?.();
    this.hidePlayer();
  }

  // --- recording -------------------------------------------------------------------------------------------
  private async begin() {
    try {
      await this.stage.start();
    } catch (e) {
      this.ui.status.textContent = `Kamera: ${errorText(e)}`;
      return;
    }
    this.running = true;
    setButton(this.ui.start, { label: "Stopp", icon: "stop", variant: "danger" });
    if (this.showing) this.showPlayer();
    this.arm();
  }

  private stop() {
    this.running = false;
    this.recorder.cancel();
    setButton(this.ui.start, { label: "Start", icon: "play", variant: "primary" });
    this.setStep("Pausiert. Start drücken, um weiterzumachen.");
  }

  private arm() {
    if (!this.running) return;
    this.lastResult = null;
    this.recorder.start();
    this.setStep(`Wort ${this.picked.length + 1}: Hände heben und gebärden.`);
  }

  private retry() {
    fill(this.ui.choices);
    this.ui.status.textContent = "";
    if (this.running) this.arm();
    else void this.begin();
  }

  private onRecorder(s: RecorderState) {
    this.stage.recording = s === "recording";
    if (!this.running) return;
    this.stage.setBadge(s === "recording" ? "Aufnahme" : s === "armed" ? "Hände heben …" : "Wort wählen", s === "recording" ? "rec" : s === "armed" ? "armed" : "idle");
    if (s === "recording") this.setStep(`Wort ${this.picked.length + 1}: … danach Hände ganz senken.`);
  }

  private glosses(): string[] | undefined {
    return this.scope === "demo" && this.demoGlosses.length ? this.demoGlosses : undefined;
  }

  private async recognize(frames: Frame[]) {
    this.lastFrames = frames;
    this.setStep("Erkenne …", true);
    try {
      const r = await this.api.signIn(frames, {
        mode: "single", aspect: this.stage.aspect, compose: false, glosses: this.glosses(), top_n: CHOICES,
      });
      this.lastResult = r;
      this.ui.status.textContent = r.warnings.join(" · ");
      this.renderChoices();
    } catch (e) {
      this.ui.status.textContent = `Fehler: ${errorText(e)}`;
      this.arm();
    }
  }

  private candidates(): Candidate[] {
    return this.lastResult?.signs[0]?.alternatives.slice(0, CHOICES) ?? [];
  }

  // --- choosing ----------------------------------------------------------------------------------------------
  private renderChoices() {
    const cands = this.candidates();
    if (!cands.length) {
      this.setStep("Keine Gebärde gesehen. Hände deutlich ins Bild heben, dann ganz senken.");
      fill(this.ui.choices);
      this.arm();
      return;
    }
    this.setStep("Welches Wort war es?");
    const again = button({ label: "Nochmal", icon: "refresh", variant: "secondary", kbd: "R", class: "choice-again" });
    again.addEventListener("click", () => this.retry());
    fill(
      this.ui.choices,
      ...cands.map((c, i) => {
        const text = this.vocab.get(c.gloss)?.text ?? c.gloss;
        const b = h("button", { type: "button", class: `choice ${i === 0 ? "best" : ""}`, "aria-label": `${i + 1}: ${text} (${c.gloss}, ${pct(c.confidence)})` },
          h("span", { class: "choice__top" }, h("kbd", {}, String(i + 1)), i === 0 ? badge("Top", "brand") : null),
          h("b", { class: "choice__word" }, text),
          h("small", { class: "choice__gloss" }, c.gloss),
          meter({ value: c.confidence, label: `Sicherheit ${c.gloss}` }));
        b.addEventListener("click", () => void this.pick(c.gloss));
        const how = iconButton("play", `So geht ${c.gloss}`, { size: "sm", class: "choice-how" });
        how.addEventListener("click", () => void this.showSign(c.gloss));
        return h("div", { class: "choice-wrap" }, b, how);
      }),
      h("div", { class: "choices__more" }, again, this.ui.other),
    );
    (this.ui.choices.querySelector(".choice") as HTMLElement | null)?.focus();
  }

  private async pick(gloss: string) {
    this.picked.push(gloss);
    this.renderSentence();
    fill(this.ui.choices);
    const frames = this.lastFrames;
    const top = this.candidates()[0]?.gloss;
    this.lastFrames = null;
    this.lastResult = null;
    if (frames && this.ui.learn.checked) {
      try {
        await this.api.addSample(gloss, frames, localStorage.getItem(SIGNER_KEY) || undefined, this.stage.aspect);
        this.ui.status.textContent = gloss === top ? `${gloss} gespeichert.` : `${gloss} gelernt (war nicht auf Platz 1).`;
        if (gloss !== top) toast(`${gloss} gelernt: Die Erkennung kennt jetzt auch Ihre Art, es zu gebärden.`, { tone: "success" });
      } catch (e) {
        this.ui.status.textContent = `Nicht gespeichert: ${errorText(e)}`;
      }
    } else this.ui.status.textContent = "";
    this.arm();
  }

  private undo() {
    if (!this.picked.length) return;
    this.picked.pop();
    this.renderSentence();
    if (this.running && !this.lastResult) this.setStep(`Wort ${this.picked.length + 1}: Hände heben und gebärden.`);
  }

  private resolveGloss(value: string): string | null {
    const v = value.trim().toLowerCase();
    if (!v) return null;
    for (const s of this.vocab.values()) if (s.gloss.toLowerCase() === v || s.text.toLowerCase() === v) return s.gloss;
    return null;
  }

  // --- sentence ----------------------------------------------------------------------------------------------
  private renderSentence() {
    fill(
      this.ui.sentence,
      ...(this.picked.length
        ? this.picked.map((g, i) =>
            chip({
              label: g,
              meta: this.vocab.get(g)?.text ?? "",
              tone: "brand",
              removeLabel: `${g} entfernen`,
              onRemove: () => {
                this.picked.splice(i, 1);
                this.renderSentence();
              },
            }))
        : [emptyState({ icon: "words", title: "Noch keine Wörter.", text: "Gewählte Wörter erscheinen hier als Satz.", compact: true })]),
    );
    this.ui.compose.disabled = !this.picked.length;
  }

  private async composeSentence() {
    if (!this.picked.length) return;
    const glosses = [...this.picked];
    setStatus(this.ui.status, "Bilde Satz …", { busy: true });
    try {
      const r = await this.api.compose(glosses);
      this.ui.status.textContent = "";
      const text = h("textarea", { rows: "2", "aria-label": "Satz" }) as HTMLTextAreaElement;
      text.value = r.text_de;
      const confirm = button({ label: "Stimmt so · Antwort holen", icon: "send", variant: "primary" });
      confirm.addEventListener("click", () => {
        const value = text.value.trim();
        if (!value) return;
        const detail: SignConfirmedDetail = { text: value, glosses, locale: r.locale, edited: value !== r.text_de };
        window.dispatchEvent(new CustomEvent<SignConfirmedDetail>("sign-confirmed", { detail }));
        this.picked = [];
        this.renderSentence();
        fill(this.ui.result, alert(value, "success", { title: "Gesendet", class: "verdict ok" }));
      });
      fill(
        this.ui.result,
        h("div", { class: "confirm-box" },
          field("Habe ich Sie richtig verstanden? (korrigierbar)", text),
          h("div", { class: "row" }, confirm)),
        ...r.warnings.map((w) => alert(w, "warning")),
        h("p", { class: "meta-line" }, `${r.locale} · ${r.composer}`),
      );
      text.focus();
    } catch (e) {
      this.ui.status.textContent = `Fehler: ${errorText(e)}`;
    }
  }

  // --- "how is this signed?" -------------------------------------------------------------------------------
  private async showSign(gloss: string) {
    try {
      const takes = await this.api.samples(gloss);
      const take = takes.find((t) => t.source?.startsWith("signsuisse")) ?? takes[0];
      if (!take) {
        this.ui.status.textContent = `Keine Aufnahme für ${gloss}.`;
        return;
      }
      const d = await this.api.sample(take.id);
      this.player.load({
        frames: d.clip, aspect: d.aspect,
        segments: [{ gloss: d.gloss, text: d.text ?? d.gloss, start: d.start, end: d.end, url: d.reference_url }],
      });
      this.showing = gloss;
      this.showPlayer();
      this.player.playSign(0, true, 0.5);
    } catch (e) {
      this.ui.status.textContent = `Fehler: ${errorText(e)}`;
    }
  }

  private showPlayer() {
    const close = button({ label: "Vorlage schliessen", icon: "x", variant: "secondary", size: "sm" });
    close.addEventListener("click", () => this.hidePlayer());
    this.stage.showPlayer(this.player.canvas, this.stage.isRunning);
    this.stage.slot.replaceChildren(this.player.controls, close);
  }

  private hidePlayer() {
    this.player.pause();
    this.showing = null;
    this.stage.hidePlayer();
    this.stage.slot.replaceChildren();
  }

  private setStep(text: string, busy = false) {
    this.ui.step.replaceChildren(...(busy ? [spinner(), text] : [text]));
  }
}
