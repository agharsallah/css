/** "Trainieren": record samples per sign, see coverage, delete bad takes, check accuracy. */

import { SignApi } from "../api";
import { errorText, h, pct } from "../dom";
import { Recorder } from "../recorder";
import type { Stage } from "../stage";
import type { Frame, VocabularyEntry } from "../types";

const SIGNER_KEY = "sign-language.signer";
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export class TrainView {
  readonly root: HTMLElement;
  private vocab: VocabularyEntry[] = [];
  private selected?: VocabularyEntry;
  private topic = "";
  private busy = false;
  private recorder: Recorder;
  private pending?: (frames: Frame[]) => void;
  private unsubscribe?: () => void;
  private ui: {
    signer: HTMLInputElement;
    duration: HTMLSelectElement;
    topics: HTMLSelectElement;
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
    const evalBtn = h("button", { type: "button" }, "Genauigkeit prüfen");
    evalBtn.addEventListener("click", () => void this.evaluate());

    this.ui = {
      signer,
      duration,
      topics,
      list: h("ul", { class: "vocab" }),
      detail: h("div", { class: "detail" }),
      summary: h("p", { class: "muted" }),
      status: h("p", { class: "status", "aria-live": "polite" }),
      evalOut: h("div", { class: "eval" }),
    };
    this.root = h(
      "section",
      { class: "panel" },
      h("h2", {}, "Gebärden trainieren"),
      h("p", { class: "hint" }, "Pro Gebärde 5–10 Aufnahmen, wenn möglich von mehreren Personen. Aufnahmen bleiben auf dem Server dieses Projekts; nur Körper- und Handpunkte, kein Video."),
      h("div", { class: "row" },
        h("label", { class: "field" }, "Gebärdende Person (Kürzel)", signer),
        h("label", { class: "field" }, "Dauer", duration),
        h("label", { class: "field" }, "Thema", topics)),
      this.ui.summary,
      h("div", { class: "train-grid" }, this.ui.list, this.ui.detail),
      this.ui.status,
      evalBtn,
      this.ui.evalOut,
    );
    this.recorder = new Recorder({ auto: false, stopAfterMs: 0, maxMs: 2500, preRollFrames: 0 }, (frames) => {
      this.pending?.(frames);
      this.pending = undefined;
    }, (s) => {
      this.stage.recording = s === "recording";
    });
  }

  async activate() {
    this.unsubscribe = this.stage.subscribe((f, now) => this.recorder.push(f, now));
    await this.refresh();
  }

  deactivate() {
    this.recorder.cancel();
    this.unsubscribe?.();
  }

  private async refresh() {
    try {
      const v = await this.api.vocabulary();
      this.vocab = v.signs;
      this.ui.summary.textContent = `${v.locale}: ${v.trained_glosses} von ${v.signs.length} Gebärden trainiert, ${v.total_samples} Aufnahmen`;
      const topics = ["", ...new Set(v.signs.map((s) => s.topic ?? ""))].filter((t, i) => i === 0 || t);
      if (this.ui.topics.options.length !== topics.length) {
        this.ui.topics.replaceChildren(...topics.map((t) => new Option(t || "alle", t)));
        this.ui.topics.value = this.topic;
      }
      if (this.selected) this.selected = this.vocab.find((s) => s.gloss === this.selected!.gloss);
      this.renderList();
      await this.renderDetail();
    } catch (e) {
      this.ui.status.textContent = `API nicht erreichbar: ${errorText(e)}`;
    }
  }

  private renderList() {
    const items = this.vocab.filter((s) => !this.topic || s.topic === this.topic);
    this.ui.list.replaceChildren(
      ...items.map((s) => {
        const li = h("li", { class: s.gloss === this.selected?.gloss ? "selected" : "" },
          h("button", { type: "button" }, h("b", {}, s.gloss), h("span", { class: `count ${s.samples >= 5 ? "ok" : s.samples ? "some" : ""}` }, String(s.samples))));
        li.querySelector("button")!.addEventListener("click", () => {
          this.selected = s;
          this.renderList();
          void this.renderDetail();
        });
        return li;
      }),
    );
  }

  private async renderDetail() {
    const s = this.selected;
    if (!s) {
      this.ui.detail.replaceChildren(h("p", { class: "muted" }, "Gebärde links auswählen."));
      return;
    }
    const one = h("button", { type: "button", class: "primary" }, "1 Aufnahme");
    const five = h("button", { type: "button" }, "5 Aufnahmen");
    one.addEventListener("click", () => void this.record(s, 1));
    five.addEventListener("click", () => void this.record(s, 5));
    const samples = await this.api.samples(s.gloss).catch(() => []);
    const list = h("ul", { class: "samples" },
      ...samples.map((x) => {
        const del = h("button", { type: "button", class: "link", "aria-label": `Aufnahme ${x.id} löschen` }, "löschen");
        del.addEventListener("click", async () => {
          await this.api.deleteSample(x.id);
          await this.refresh();
        });
        return h("li", {}, `${x.created.replace("T", " ").slice(0, 16)} · ${x.signer ?? "—"} · ${x.frames} Bilder `, del);
      }));
    this.ui.detail.replaceChildren(
      h("h3", {}, s.gloss, h("small", {}, ` „${s.text}“ · ${s.kind}`)),
      h("div", { class: "row" }, one, five),
      samples.length ? list : h("p", { class: "muted" }, "Noch keine Aufnahmen."),
    );
  }

  private async record(sign: VocabularyEntry, times: number) {
    if (this.busy) return;
    this.busy = true;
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
    this.ui.evalOut.textContent = "Rechne …";
    try {
      const r = await this.api.evaluate();
      if (r.accuracy === null) {
        this.ui.evalOut.textContent = "Zu wenig Aufnahmen (mindestens 2 pro Gebärde).";
        return;
      }
      const weak = Object.entries(r.per_gloss).filter(([, a]) => a < 0.8).map(([g, a]) => `${g} ${pct(a)}`);
      const lines = [
        h("p", {}, h("b", {}, `Treffer ${pct(r.accuracy)}`), ` · Top-3 ${pct(r.top3_accuracy ?? 0)} · ${r.samples} Aufnahmen, ${r.glosses} Gebärden · ${r.method}`),
      ];
      if (weak.length) lines.push(h("p", { class: "warning" }, `Schwach: ${weak.join(", ")}`));
      if (r.confusions.length) {
        lines.push(h("p", { class: "muted small" }, `Verwechselt: ${r.confusions.map(([a, b, n]) => `${a}→${b} (${n})`).join(", ")}`));
      }
      this.ui.evalOut.replaceChildren(...lines);
    } catch (e) {
      this.ui.evalOut.textContent = `Fehler: ${errorText(e)}`;
    }
  }
}
