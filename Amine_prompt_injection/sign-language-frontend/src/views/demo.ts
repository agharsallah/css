/** "Demo": insurance scenarios as landmark clips (built by `sign-api demo-clips`).
 *
 * 1. Watch: a clear avatar with slow motion, frame steps, movement paths and zoomed hand shapes (SignPlayer).
 * 2. Recognise + answer: the clip goes through sign-api; the confirmed sentence goes to answer-engine.
 * 3. Practise: "Jetzt du" loops one sign slowly in the corner while the camera records you, and says whether
 *    sign-api recognised your sign. Works without a live signer or camera for steps 1 and 2. */

import { SignApi } from "../api";
import { errorText, fill, h, pct } from "../dom";
import { SignPlayer, type Segment } from "../player/player";
import { Recorder, type RecorderState } from "../recorder";
import type { Stage } from "../stage";
import type { Frame, SignInResponse } from "../types";
import { alert, badge, button, card, chip, emptyState, field, section, setStatus, skeleton } from "../ui";
import type { SignConfirmedDetail } from "./translate";

interface ScenarioInfo {
  id: string;
  title: string;
  level: "easy" | "normal";
  signs: { gloss: string; source: string | null; url: string | null }[];
  glosses: string[];
  german: string;
  missing: string[];
  frames: number;
  file: string;
}
interface ScenarioClip extends ScenarioInfo {
  aspect: number;
  clip: Frame[];
  segments?: Segment[];
}

export class DemoView {
  readonly root: HTMLElement;
  private player = new SignPlayer();
  private list = h("div", { class: "scenarios" });
  private result = h("div", { class: "result" });
  private practiceBox = h("div", { class: "practice" });
  private status = h("p", { class: "status", "aria-live": "polite" });
  private current?: ScenarioClip;
  private recognized = false;
  private practicing: number | null = null;
  private recorder: Recorder;
  private unsubscribe?: () => void;
  private onKey = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement)?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (this.current && this.player.key(e)) e.preventDefault();
  };

  constructor(private stage: Stage, private api: SignApi) {
    this.root = card(
      { title: "Demo: Fragen an die Krankenkasse", subtitle: "Szenario wählen: die Gebärden laufen als Figur ab (Referenz: Signsuisse/SGB-FSS).", icon: "presentation" },
      h("p", { class: "hint small" }, "Langsam abspielen, Bild für Bild ansehen, eine Gebärde wiederholen, dann selbst nachmachen. Tasten: ",
        h("kbd", {}, "Leertaste"), " ", h("kbd", {}, "←"), h("kbd", {}, "→"), " Bild, ", h("kbd", {}, "↑"), h("kbd", {}, "↓"), " Tempo, ", h("kbd", {}, "["), h("kbd", {}, "]"), " Gebärde."),
      this.list,
      this.status,
      this.result,
      this.practiceBox,
    );
    this.practiceBox.hidden = true;
    this.player.onEnded = () => {
      if (!this.recognized) void this.recognize();
    };
    this.recorder = new Recorder(
      { auto: true, stopAfterMs: 700, maxMs: 8000, preRollFrames: 6 },
      (frames) => void this.checkAttempt(frames),
      (s) => this.onRecorder(s),
    );
  }

  async activate() {
    window.addEventListener("keydown", this.onKey);
    this.stage.slot.replaceChildren(this.player.controls);
    if (this.current) this.stage.showPlayer(this.player.canvas, this.practicing !== null);
    if (this.list.childElementCount) return;
    fill(this.list, ...Array.from({ length: 4 }, () => h("div", { class: "scenario-skeleton" }, skeleton(2, { label: "Szenarien laden …" }))));
    try {
      const res = await fetch("/demo/index.json");
      if (!res.ok) throw new Error("keine Demo-Clips");
      const index = (await res.json()) as ScenarioInfo[];
      fill(
        this.list,
        ...index.map((s) => {
          const ok = !s.missing.length && s.frames > 0;
          const b = h("button", { type: "button", class: `scenario ${s.level === "easy" ? "easy" : ""}` },
            s.level === "easy" ? badge("einfach · live nachmachen", "success") : null,
            h("b", {}, s.title), h("small", {}, s.glosses.join(" ")));
          if (!ok) {
            b.setAttribute("disabled", "");
            b.title = `Fehlende Gebärden: ${s.missing.join(", ")}`;
          }
          b.addEventListener("click", () => void this.open(s, b));
          return b;
        }),
      );
    } catch {
      fill(this.list, emptyState({
        icon: "presentation",
        title: "Keine Demo-Clips gefunden.",
        text: h("span", {}, "Erzeugen mit: ", h("code", {}, "cd sign-language/backend && uv run sign-api demo-clips")),
        class: "scenarios__empty",
      }));
    }
  }

  deactivate() {
    window.removeEventListener("keydown", this.onKey);
    this.stopPractice();
    this.player.pause();
    this.stage.hidePlayer();
    this.stage.slot.replaceChildren();
  }

  private async open(s: ScenarioInfo, button: HTMLElement) {
    this.stopPractice();
    this.list.querySelectorAll(".scenario").forEach((b) => b.classList.toggle("selected", b === button));
    fill(this.result);
    setStatus(this.status, "Lade …", { busy: true });
    try {
      const clip = (await (await fetch(`/demo/${s.file}`)).json()) as ScenarioClip;
      this.current = clip;
      this.recognized = false;
      const segments = (clip.segments ?? []).map((seg, i) => ({ ...seg, url: s.signs[i]?.url ?? null }));
      this.player.load({ frames: clip.clip, aspect: clip.aspect, segments });
      this.stage.showPlayer(this.player.canvas);
      this.status.textContent = segments.length ? "" : "Clip ohne Gebärden-Grenzen: `sign-api demo-clips` neu ausführen.";
      this.renderPractice(segments);
      this.player.play();
    } catch (e) {
      this.status.textContent = `Fehler: ${errorText(e)}`;
    }
  }

  // --- recognise + answer ----------------------------------------------------------------------------------
  private async recognize() {
    const c = this.current;
    if (!c) return;
    this.recognized = true;
    setStatus(this.status, "Erkenne …", { busy: true });
    try {
      const r = await this.api.signIn(c.clip, { mode: "sentence", aspect: c.aspect });
      this.status.textContent = "";
      this.renderResult(c, r);
    } catch (e) {
      this.status.textContent = `Fehler: ${errorText(e)}`;
    }
  }

  private renderResult(s: ScenarioInfo, r: SignInResponse) {
    const chips = h("div", { class: "chips" },
      ...r.signs.map((x, i) => chip({
        label: x.gloss,
        tone: x.gloss === "?" ? "error" : x.gloss !== s.glosses[i] ? "warning" : "success",
        confidence: x.confidence,
        title: x.alternatives.map((a) => `${a.gloss} ${pct(a.confidence)}`).join(" · "),
        class: x.gloss === "?" ? "unknown" : x.gloss !== s.glosses[i] ? "unsure" : "",
      })));
    const right = r.glosses.length === s.glosses.length && r.glosses.every((g, i) => g === s.glosses[i]);
    const text = h("textarea", { rows: "2", "aria-label": "Erkannter Satz" }) as HTMLTextAreaElement;
    text.value = r.text_de;
    const useGerman = button({ label: `Vorschlag: „${s.german}“`, variant: "ghost", size: "sm" });
    useGerman.addEventListener("click", () => (text.value = s.german));
    const confirm = button({ label: "Stimmt so · Antwort holen", icon: "send", variant: "primary" });
    confirm.addEventListener("click", () => {
      const detail: SignConfirmedDetail = { text: text.value.trim(), glosses: r.glosses, locale: r.locale, edited: text.value.trim() !== r.text_de };
      if (detail.text) window.dispatchEvent(new CustomEvent("sign-confirmed", { detail }));
    });
    fill(
      this.result,
      section("Erkannt", chips),
      right ? alert(`Alle ${s.glosses.length} Gebärden erkannt.`, "success") : alert(`Erwartet: ${s.glosses.join(" ")}`, "warning"),
      h("div", { class: "confirm-box" },
        field("Satz (Apertus aus den Gebärden; korrigierbar)", text),
        h("div", { class: "row" }, confirm, useGerman)),
      ...r.warnings.map((w) => alert(w, "warning")),
    );
  }

  // --- practise ----------------------------------------------------------------------------------------------
  private renderPractice(segments: Segment[]) {
    this.practiceBox.hidden = !segments.length;
    const buttons = segments.map((seg, i) => {
      const b = button({ label: `Jetzt du: ${seg.gloss}`, icon: "hand", variant: "secondary", size: "sm" });
      b.addEventListener("click", () => void this.startPractice(i));
      return b;
    });
    const links = segments.filter((s) => s.url);
    fill(
      this.practiceBox,
      h("h3", {}, "Selbst gebärden"),
      h("p", { class: "muted small" }, "Die Gebärde läuft langsam oben rechts in Schleife. Hände heben, gebärden, Hände senken: die Erkennung sagt, ob es passt."),
      h("div", { class: "row" }, ...buttons),
      links.length
        ? h("p", { class: "learn" }, "Original-Videos: ", ...links.flatMap((x, i) => [i ? " · " : "", h("a", { href: x.url!, target: "_blank", rel: "noopener" }, x.gloss)]), h("small", {}, " (Signsuisse, SGB-FSS)"))
        : null,
      h("div", { class: "practice-out" }),
    );
  }

  private get practiceOut() {
    return this.practiceBox.querySelector(".practice-out") as HTMLElement;
  }

  private async startPractice(i: number) {
    const seg = this.segmentList()[i];
    if (!seg) return;
    this.practicing = i;
    try {
      await this.stage.start();
    } catch (e) {
      fill(this.practiceOut, alert(`Kamera: ${errorText(e)}`, "error"));
      return;
    }
    this.stage.showPlayer(this.player.canvas, true);
    this.player.playSign(i, true, 0.5);
    this.unsubscribe?.();
    this.unsubscribe = this.stage.subscribe((f, now) => this.recorder.push(f, now));
    const stop = button({ label: "Üben beenden", icon: "x", variant: "ghost", size: "sm" });
    stop.addEventListener("click", () => this.stopPractice());
    fill(this.practiceOut, h("p", { class: "verdict" }, `${seg.gloss}: Hände heben und los.`), stop);
    this.recorder.start();
  }

  private stopPractice() {
    if (this.practicing === null) return;
    this.practicing = null;
    this.recorder.cancel();
    this.unsubscribe?.();
    this.unsubscribe = undefined;
    if (this.current) this.stage.showPlayer(this.player.canvas, false);
    fill(this.practiceOut);
  }

  private segmentList(): Segment[] {
    return (this.current?.segments ?? []).map((s, i) => ({ ...s, url: this.current?.signs[i]?.url ?? null }));
  }

  private onRecorder(s: RecorderState) {
    this.stage.recording = s === "recording";
    if (this.practicing === null) return;
    this.stage.setBadge(s === "recording" ? "Aufnahme" : s === "armed" ? "Hände heben …" : "Bereit", s === "recording" ? "rec" : "armed");
  }

  private async checkAttempt(frames: Frame[]) {
    const i = this.practicing;
    if (i === null) return;
    const seg = this.segmentList()[i];
    try {
      const r = await this.api.signIn(frames, { mode: "single", aspect: this.stage.aspect, compose: false });
      const got = r.signs[0];
      const ok = got?.gloss === seg.gloss;
      const rank = got?.alternatives.findIndex((a) => a.gloss === seg.gloss) ?? -1;
      const stop = button({ label: "Üben beenden", icon: "x", variant: "ghost", size: "sm" });
      stop.addEventListener("click", () => this.stopPractice());
      fill(
        this.practiceOut,
        alert(
          ok ? "Noch einmal, oder nächste Gebärde wählen." : "Langsam ansehen (Handform oben rechts), dann nochmal. Tipp: grössere, deutliche Bewegung, Hände danach ganz senken.",
          ok ? "success" : "warning",
          {
            title: ok ? `${seg.gloss} erkannt (${pct(got.confidence)})` : `Erkannt: ${got?.gloss ?? "nichts"}${rank > 0 ? ` · ${seg.gloss} war Platz ${rank + 1}` : ""}`,
            class: `verdict ${ok ? "ok" : "no"}`,
          },
        ),
        ...r.warnings.map((w) => alert(w, "warning")),
        stop,
      );
    } catch (e) {
      fill(this.practiceOut, alert(`Fehler: ${errorText(e)}`, "error"));
    }
    if (this.practicing !== null) this.recorder.start(); // ready for the next attempt
  }
}
