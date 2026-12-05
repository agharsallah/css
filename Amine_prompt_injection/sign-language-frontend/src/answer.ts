/** Sends a confirmed sentence to answer-engine (the voicebot's Brain) and shows the grounded answer.
 * Listens to the `sign-confirmed` window event, so every view that confirms a sentence gets an answer. */

import { errorText, fill, h } from "./dom";
import { alert, badge, cardHeader, icon, skeleton } from "./ui";
import type { SignConfirmedDetail } from "./views/translate";

interface Citation {
  n: number;
  title: string;
  url: string;
  publisher: string;
}
interface AnswerResult {
  display_text: string;
  citations: Citation[];
  uncertainty: string | null;
  next_step: { type: string; label: string };
  fallback: boolean;
}

const BASE = import.meta.env.VITE_ANSWER_ENGINE_URL ?? "/answer-engine";
const session = `sign-${Math.random().toString(36).slice(2, 10)}`;

export class AnswerPanel {
  readonly root = h("section", { class: "card card--ai answer", "aria-live": "polite" });

  constructor() {
    this.root.hidden = true;
    window.addEventListener("sign-confirmed", (e) => void this.ask((e as CustomEvent<SignConfirmedDetail>).detail));
  }

  private header() {
    return cardHeader({ title: "Antwort", subtitle: "CSS Voicebot · answer-engine", icon: "sparkles", actions: [badge("Text, keine Sprache", "ai")] });
  }

  private async ask(d: SignConfirmedDetail) {
    this.root.hidden = false;
    const question = h("p", { class: "question" }, `„${d.text}“`);
    this.root.replaceChildren(this.header(), question, skeleton(3, { label: "Frage an answer-engine …" }));
    try {
      const res = await fetch(`${BASE}/v1/answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // written German from sign language: de-CH, shown as text (no speech for this user)
        body: JSON.stringify({ text: d.text, locale: "de-CH", channel: "text", session_id: session }),
      });
      if (!res.ok) throw new Error(`answer-engine ${res.status}`);
      const a = (await res.json()) as AnswerResult;
      fill(
        this.root,
        this.header(),
        question,
        h("p", { class: "answer-text" }, a.display_text),
        a.uncertainty ? alert(a.uncertainty, "warning") : null,
        a.citations.length
          ? h("ol", { class: "citations", "aria-label": "Quellen" }, ...a.citations.map((c) => h("li", {}, h("span", {}, h("a", { href: c.url, target: "_blank", rel: "noopener" }, c.title, icon("external")), c.publisher ? ` · ${c.publisher}` : ""))))
          : null,
      );
    } catch (e) {
      this.root.replaceChildren(
        this.header(),
        question,
        alert(`answer-engine nicht erreichbar (${errorText(e)}). Starten: cd answer-engine && uv run answer-engine serve`, "warning"),
      );
    }
  }
}
