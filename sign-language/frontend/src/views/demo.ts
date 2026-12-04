/** "Demo": insurance scenarios replayed from landmark clips (built by `sign-api demo-clips`), recognised by the
 * API, confirmed, and answered by answer-engine. Works without a live signer or a camera. */

import { SignApi } from "../api";
import { errorText, h, pct } from "../dom";
import type { Stage } from "../stage";
import type { Frame, SignInResponse } from "../types";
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
}

export class DemoView {
  readonly root: HTMLElement;
  private list = h("div", { class: "scenarios" });
  private result = h("div", { class: "result" });
  private status = h("p", { class: "status", "aria-live": "polite" });
  private busy = false;

  constructor(private stage: Stage, private api: SignApi) {
    this.root = h(
      "section",
      { class: "panel" },
      h("h2", {}, "Demo: Fragen an die Krankenkasse"),
      h("p", { class: "hint" }, "Gespeicherte Gebärden-Sätze (Referenzgebärden aus Signsuisse/SGB-FSS) werden abgespielt, erkannt und beantwortet. Zeigt die ganze Kette, ist aber kein Genauigkeitstest: live gebärden im Tab „Übersetzen“."),
      this.list,
      this.status,
      this.result,
    );
  }

  async activate() {
    try {
      const res = await fetch("/demo/index.json");
      if (!res.ok) throw new Error("keine Demo-Clips");
      const index = (await res.json()) as ScenarioInfo[];
      this.list.replaceChildren(
        ...index.map((s) => {
          const ok = !s.missing.length && s.frames > 0;
          const b = h("button", { type: "button", class: `scenario ${s.level === "easy" ? "easy" : ""}` },
            s.level === "easy" ? h("span", { class: "badge" }, "einfach · live nachmachen") : null,
            h("b", {}, s.title), h("small", {}, s.glosses.join(" ")));
          if (!ok) {
            b.setAttribute("disabled", "");
            b.title = `Fehlende Gebärden: ${s.missing.join(", ")}`;
          }
          b.addEventListener("click", () => void this.run(s));
          return b;
        }),
      );
    } catch {
      this.list.replaceChildren(h("p", { class: "warning" }, "Keine Demo-Clips gefunden. Erzeugen mit: cd sign-language/backend && uv run sign-api demo-clips"));
    }
  }

  deactivate() {}

  private async run(s: ScenarioInfo) {
    if (this.busy) return;
    this.busy = true;
    this.result.replaceChildren();
    try {
      const clip = (await (await fetch(`/demo/${s.file}`)).json()) as ScenarioClip;
      this.status.textContent = `Gebärden: ${s.glosses.join(" · ")}`;
      await this.stage.play(clip.clip, clip.aspect, s.title);
      this.status.textContent = "Erkenne …";
      const r = await this.api.signIn(clip.clip, { mode: "sentence", aspect: clip.aspect });
      this.status.textContent = "";
      this.render(s, r);
    } catch (e) {
      this.status.textContent = `Fehler: ${errorText(e)}`;
    } finally {
      this.busy = false;
    }
  }

  private render(s: ScenarioInfo, r: SignInResponse) {
    const chips = h("div", { class: "chips" },
      ...r.signs.map((x, i) => h("span", { class: `chip ${x.gloss === "?" ? "unknown" : x.gloss !== s.glosses[i] ? "unsure" : ""}`, title: x.alternatives.map((a) => `${a.gloss} ${pct(a.confidence)}`).join(" · ") },
        h("b", {}, x.gloss), h("small", {}, pct(x.confidence)))));
    const right = r.glosses.length === s.glosses.length && r.glosses.every((g, i) => g === s.glosses[i]);
    const text = h("textarea", { rows: "2", "aria-label": "Erkannter Satz" }) as HTMLTextAreaElement;
    text.value = r.text_de;
    const useGerman = h("button", { type: "button" }, `Vorschlag: „${s.german}“`);
    useGerman.addEventListener("click", () => (text.value = s.german));
    const confirm = h("button", { type: "button", class: "primary" }, "Stimmt so · Antwort holen");
    confirm.addEventListener("click", () => {
      const detail: SignConfirmedDetail = { text: text.value.trim(), glosses: r.glosses, locale: r.locale, edited: text.value.trim() !== r.text_de };
      if (detail.text) window.dispatchEvent(new CustomEvent("sign-confirmed", { detail }));
    });
    this.result.replaceChildren(
      chips,
      h("p", { class: right ? "muted small" : "warning" }, right ? `Alle ${s.glosses.length} Gebärden erkannt.` : `Erwartet: ${s.glosses.join(" ")}`),
      h("label", { class: "field" }, "Erkannter Satz (wörtlich; mit composer=apertus als fertiger Satz)", text),
      h("div", { class: "row" }, confirm, useGerman),
      ...r.warnings.map((w) => h("p", { class: "warning" }, w)),
      this.learn(s),
    );
  }

  /** Links to the reference video of each sign, so the presenter can sign the same variant live. */
  private learn(s: ScenarioInfo): HTMLElement {
    const links = s.signs.filter((x) => x.url);
    if (!links.length) return h("span");
    return h("p", { class: "learn" }, "Selbst gebärden (gleiche Variante, Hände dazwischen senken): ",
      ...links.flatMap((x, i) => [i ? " · " : "", h("a", { href: x.url!, target: "_blank", rel: "noopener" }, x.gloss)]),
      h("small", {}, " — Videos: Signsuisse, SGB-FSS"));
  }
}
