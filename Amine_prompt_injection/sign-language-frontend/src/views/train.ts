/** "Trainieren": the saved words (imported from Signsuisse or recorded here), each take replayable in the sign
 * player; record new takes, delete bad ones, check accuracy. */

import { SignApi } from "../api";
import { errorText, fill, h, pct } from "../dom";
import { SignPlayer } from "../player/player";
import { Recorder } from "../recorder";
import type { Stage } from "../stage";
import type { Frame, SampleInfo, VocabularyEntry } from "../types";
import { alert, badge, button, card, emptyState, field, icon, meter, segmented, selectField, setStatus, skeleton, toast } from "../ui";

const SIGNER_KEY = "sign-language.signer";
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

type Show = "saved" | "missing" | "all";

/** Where a take came from, in words. */
function origin(s: SampleInfo): { label: string; kind: "signsuisse" | "own" | "video" } {
  if (s.source?.startsWith("signsuisse:")) return { label: "Signsuisse", kind: "signsuisse" };
  if (s.source?.startsWith("video:")) return { label: `Video ${s.source.slice(6)}`, kind: "video" };
  return { label: s.signer ? `eigene · ${s.signer}` : "eigene", kind: "own" };
}

export class TrainView {
  readonly root: HTMLElement;
  private vocab: VocabularyEntry[] = [];
  private samples: SampleInfo[] = [];
  private selected?: VocabularyEntry;
  private topic = "";
  private show: Show = "saved";
  private busy = false;
  private player = new SignPlayer();
  private playingId: string | null = null;
  private recorder: Recorder;
  private pending?: (frames: Frame[]) => void;
  private unsubscribe?: () => void;
  private ui: {
    signer: HTMLInputElement;
    duration: HTMLSelectElement;
    topics: HTMLSelectElement;
    show: HTMLElement;
    list: HTMLElement;
    detail: HTMLElement;
    summary: HTMLElement;
    status: HTMLElement;
    evalOut: HTMLElement;
  };

  constructor(private stage: Stage, private api: SignApi) {
    const signer = h("input", { type: "text", placeholder: "z. B. s01 (kein Name)", maxlength: "32" }) as HTMLInputElement;
    signer.value = localStorage.getItem(SIGNER_KEY) ?? "";
    signer.addEventListener("change", () => localStorage.setItem(SIGNER_KEY, signer.value.trim()));
    const duration = h("select", {}) as HTMLSelectElement;
    for (const [v, l] of [["1500", "1,5 s"], ["2500", "2,5 s"], ["4000", "4 s"]]) duration.append(new Option(l, v, v === "2500", v === "2500"));
    const topics = h("select", { "aria-label": "Thema" }) as HTMLSelectElement;
    topics.addEventListener("change", () => {
      this.topic = topics.value;
      this.renderList();
    });
    const show = segmented<Show>({
      label: "Anzeigen",
      size: "sm",
      options: [{ value: "saved", label: "Gespeichert" }, { value: "missing", label: "Fehlt noch" }, { value: "all", label: "Alle" }],
      value: this.show,
      onChange: (value) => {
        this.show = value;
        this.renderList();
      },
    }).root;
    const evalBtn = button({ label: "Genauigkeit prüfen", icon: "chart", variant: "secondary" });
    evalBtn.addEventListener("click", () => void this.evaluate());

    this.ui = {
      signer,
      duration,
      topics,
      show,
      list: h("ul", { class: "vocab" }),
      detail: h("div", { class: "detail" }),
      summary: h("div", { class: "stats" }),
      status: h("p", { class: "status", "aria-live": "polite" }),
      evalOut: h("div", { class: "eval" }),
    };
    this.root = card(
      { title: "Gebärden trainieren", subtitle: "Gespeicherte Wörter ansehen, neue Aufnahmen machen, schlechte löschen.", icon: "target" },
      this.ui.summary,
      h("div", { class: "train-toolbar" }, show, field("Thema", selectField(topics), undefined, { inline: true })),
      h("div", { class: "train-grid" }, this.ui.list, this.ui.detail),
      this.ui.status,
      h("details", { class: "record-settings" },
        h("summary", {}, icon("sliders"), "Aufnahme-Einstellungen", icon("chevron-down")),
        h("p", { class: "hint small" }, "Pro Gebärde 5–10 Aufnahmen, wenn möglich von mehreren Personen. Gespeichert werden nur Körper- und Handpunkte, kein Video."),
        h("div", { class: "row" },
          field("Gebärdende Person (Kürzel)", signer),
          field("Dauer", selectField(duration)))),
      h("div", { class: "row" }, evalBtn),
      this.ui.evalOut,
    );
    fill(this.ui.summary, ...Array.from({ length: 3 }, () => h("div", { class: "stat" }, skeleton(2, { label: "Lädt …" }))));
    fill(this.ui.list, h("li", {}, skeleton(5, { label: "Wörter laden …" })));
    this.recorder = new Recorder({ auto: false, stopAfterMs: 0, maxMs: 2500, preRollFrames: 0 }, (frames) => {
      this.pending?.(frames);
      this.pending = undefined;
    }, (s) => {
      this.stage.recording = s === "recording";
    });
  }

  async activate() {
    this.unsubscribe = this.stage.subscribe((f, now) => this.recorder.push(f, now));
    this.stage.slot.replaceChildren();
    await this.refresh();
  }

  deactivate() {
    this.recorder.cancel();
    this.unsubscribe?.();
    this.closePlayer();
  }

  // --- data --------------------------------------------------------------------------------------------------
  private async refresh() {
    try {
      const [v, samples] = await Promise.all([this.api.vocabulary(), this.api.samples()]);
      this.vocab = v.signs;
      this.samples = samples;
      const imported = samples.filter((s) => origin(s).kind === "signsuisse").length;
      fill(
        this.ui.summary,
        h("div", { class: "stat" },
          h("span", { class: "stat__value" }, String(v.trained_glosses), h("small", {}, ` / ${v.signs.length}`)),
          h("span", { class: "stat__label" }, "Wörter gespeichert"),
          meter({ value: v.signs.length ? v.trained_glosses / v.signs.length : 0, label: "Anteil gespeicherter Wörter", tone: "brand", showValue: false })),
        h("div", { class: "stat" },
          h("span", { class: "stat__value" }, String(v.total_samples)),
          h("span", { class: "stat__label" }, `Aufnahmen · ${v.locale}`)),
        h("div", { class: "stat" },
          h("span", { class: "stat__value" }, String(imported), h("small", {}, ` + ${v.total_samples - imported}`)),
          h("span", { class: "stat__label" }, "Signsuisse + eigene")),
      );
      const topics = ["", ...new Set(v.signs.map((s) => s.topic ?? ""))].filter((t, i) => i === 0 || t);
      if (this.ui.topics.options.length !== topics.length) {
        this.ui.topics.replaceChildren(...topics.map((t) => new Option(t || "alle", t)));
        this.ui.topics.value = this.topic;
      }
      if (this.selected) this.selected = this.vocab.find((s) => s.gloss === this.selected!.gloss);
      if (!this.selected) this.selected = this.vocab.find((s) => s.samples > 0);
      this.renderList();
      this.renderDetail();
    } catch (e) {
      this.ui.status.textContent = `API nicht erreichbar: ${errorText(e)}`;
      fill(this.ui.summary);
      fill(this.ui.list, h("li", {}, emptyState({ icon: "alert", title: "Keine Verbindung", text: "sign-api starten: uv run sign-api serve", compact: true })));
    }
  }

  private samplesOf(gloss: string) {
    return this.samples.filter((s) => s.gloss === gloss);
  }

  // --- list of words -----------------------------------------------------------------------------------------
  private renderList() {
    const items = this.vocab.filter((s) =>
      (!this.topic || s.topic === this.topic) &&
      (this.show === "all" || (this.show === "saved" ? s.samples > 0 : s.samples === 0)));
    if (!items.length) {
      fill(this.ui.list, h("li", {}, emptyState({ icon: "words", title: this.show === "saved" ? "Noch keine gespeicherten Wörter." : "Nichts." })));
      return;
    }
    fill(
      this.ui.list,
      ...items.map((s) => {
        const own = this.samplesOf(s.gloss).filter((x) => origin(x).kind !== "signsuisse").length;
        const li = h("li", { class: s.gloss === this.selected?.gloss ? "selected" : "" },
          h("button", { type: "button", title: s.text },
            h("span", { class: "word" }, h("b", {}, s.gloss), h("small", {}, s.text)),
            h("span", { class: `count ${s.samples >= 5 ? "ok" : s.samples ? "some" : ""}` },
              String(s.samples), own ? h("small", { class: "own", title: "davon eigene" }, ` (${own})`) : null)));
        li.querySelector("button")!.addEventListener("click", () => {
          this.selected = s;
          this.renderList();
          this.renderDetail();
        });
        return li;
      }),
    );
  }

  // --- one word: its takes -----------------------------------------------------------------------------------
  private renderDetail() {
    const s = this.selected;
    if (!s) {
      fill(this.ui.detail, emptyState({ icon: "hand", title: "Wort auswählen", text: "Links ein Wort antippen, um seine Aufnahmen zu sehen." }));
      return;
    }
    const one = button({ label: "1 Aufnahme", icon: "record", variant: "primary" });
    const five = button({ label: "5 Aufnahmen", icon: "record", variant: "secondary" });
    one.addEventListener("click", () => void this.record(s, 1));
    five.addEventListener("click", () => void this.record(s, 5));
    const takes = this.samplesOf(s.gloss);
    const list = h("ul", { class: "samples" },
      ...takes.map((x, i) => {
        const o = origin(x);
        const view = button({ label: x.id === this.playingId ? "läuft" : "ansehen", icon: x.id === this.playingId ? "pause" : "play", variant: x.id === this.playingId ? "primary" : "ghost", size: "sm", class: `view ${x.id === this.playingId ? "on" : ""}` });
        view.addEventListener("click", () => void this.view(x));
        const del = button({ icon: "trash", variant: "ghost", size: "sm", ariaLabel: `Aufnahme ${i + 1} löschen`, title: "Löschen", class: "btn--icon danger" });
        del.addEventListener("click", async () => {
          if (o.kind === "signsuisse" && !confirm(`${s.gloss}: diese Signsuisse-Referenz löschen? Neu importieren mit sign-api import-signsuisse.`)) return;
          await this.api.deleteSample(x.id);
          if (this.playingId === x.id) this.closePlayer();
          toast(`${s.gloss}: Aufnahme gelöscht.`);
          await this.refresh();
        });
        return h("li", { class: x.id === this.playingId ? "playing" : "" },
          badge(o.label, o.kind === "signsuisse" ? "warning" : o.kind === "own" ? "success" : "neutral"),
          h("span", { class: "sample-meta" }, `${x.created.slice(0, 10)} · ${x.frames} Bilder`),
          view,
          x.reference_url ? h("a", { href: x.reference_url, target: "_blank", rel: "noopener", class: "small" }, "Original") : null,
          del);
      }));
    fill(
      this.ui.detail,
      h("div", { class: "detail__title" }, h("h3", {}, s.gloss), h("small", {}, `„${s.text}“ · ${s.kind}${s.topic ? ` · ${s.topic}` : ""}`)),
      takes.length ? list : emptyState({ icon: "record", title: "Noch keine Aufnahmen.", text: h("span", {}, "Aufnehmen, oder aus Signsuisse importieren (", h("code", {}, "sign-api import-signsuisse"), ")."), compact: true }),
      h("div", { class: "row" }, one, five),
    );
  }

  /** Replay a saved take in the sign player (slow motion, path, hand shape). */
  private async view(x: SampleInfo) {
    try {
      const d = await this.api.sample(x.id);
      this.playingId = x.id;
      this.player.load({
        frames: d.clip,
        aspect: d.aspect,
        segments: [{ gloss: d.gloss, text: d.text ?? d.gloss, start: d.start, end: d.end, url: d.reference_url }],
      });
      this.stage.showPlayer(this.player.canvas);
      this.stage.slot.replaceChildren(this.player.controls);
      this.player.playSign(0, true);
      this.renderDetail();
    } catch (e) {
      this.ui.status.textContent = `Fehler: ${errorText(e)}`;
    }
  }

  private closePlayer() {
    this.player.pause();
    this.playingId = null;
    this.stage.hidePlayer();
    this.stage.slot.replaceChildren();
  }

  // --- recording ---------------------------------------------------------------------------------------------
  private async record(sign: VocabularyEntry, times: number) {
    if (this.busy) return;
    this.busy = true;
    this.closePlayer();
    try {
      await this.stage.start();
      const ms = Number(this.ui.duration.value);
      this.recorder.configure({ maxMs: ms });
      for (let i = 1; i <= times; i++) {
        for (let c = 3; c > 0; c--) {
          this.stage.setBadge(`${sign.gloss} ${i}/${times} · ${c}`, "armed");
          await sleep(700);
        }
        this.stage.setBadge(`${sign.gloss} ${i}/${times} · los!`, "rec");
        const frames = await new Promise<Frame[]>((resolve) => {
          this.pending = resolve;
          this.recorder.start();
        });
        const handFrames = frames.filter((f) => f.left_hand || f.right_hand).length;
        if (handFrames < 5) {
          this.ui.status.textContent = "Keine Hände erkannt: näher zur Kamera, mehr Licht. Aufnahme verworfen.";
          continue;
        }
        await this.api.addSample(sign.gloss, frames, this.ui.signer.value.trim() || undefined, this.stage.aspect);
        this.ui.status.textContent = `Gespeichert: ${sign.gloss} (${frames.length} Bilder)`;
        toast(`${sign.gloss} ${i}/${times} gespeichert (${frames.length} Bilder)`, { tone: "success", duration: 2000 });
        await sleep(400);
      }
      this.stage.setBadge("Bereit");
      await this.refresh();
    } catch (e) {
      this.ui.status.textContent = `Fehler: ${errorText(e)}`;
      this.stage.setBadge("Fehler", "error");
    } finally {
      this.busy = false;
    }
  }

  private async evaluate() {
    setStatus(this.ui.evalOut, "Rechne …", { busy: true });
    try {
      const r = await this.api.evaluate();
      if (r.accuracy === null) {
        this.ui.evalOut.textContent = "Zu wenig Aufnahmen (mindestens 2 pro Gebärde).";
        return;
      }
      const weak = Object.entries(r.per_gloss).filter(([, a]) => a < 0.8).map(([g, a]) => `${g} ${pct(a)}`);
      fill(
        this.ui.evalOut,
        h("div", { class: "eval-meters" },
          meter({ value: r.accuracy, label: "Treffer", caption: "Treffer", size: "lg" }),
          meter({ value: r.top3_accuracy ?? 0, label: "Top-3", caption: "Top-3", size: "lg" })),
        h("p", { class: "meta-line" }, `${r.samples} Aufnahmen, ${r.glosses} Gebärden · ${r.method}`),
        weak.length ? alert(weak.join(", "), "warning", { title: "Schwach" }) : null,
        r.confusions.length ? h("p", { class: "muted small" }, `Verwechselt: ${r.confusions.map(([a, b, n]) => `${a}→${b} (${n})`).join(", ")}`) : null,
        h("p", { class: "muted small" }, "Signsuisse hat oft nur eine Aufnahme pro Variante: eigene Aufnahmen machen die Zahl aussagekräftig."),
      );
    } catch (e) {
      this.ui.evalOut.textContent = `Fehler: ${errorText(e)}`;
    }
  }
}
