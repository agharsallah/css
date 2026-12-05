/** The localized text of a failure code, from config/responses.yaml (built in: see plugins/responses.ts). */

import { defaultLanguage, messages, placeholders, type Message } from "virtual:responses";

import type { FailureCode } from "./errors";

const fill = (text: string) => text.replace(/\{(\w+)\}/g, (all, name: string) => placeholders[name] ?? all);

export function failureMessage(code: FailureCode, language: string): Message {
  const entry = messages[code] ?? {};
  const m = entry[language] ?? entry[defaultLanguage];
  if (!m) return { display: code, next_step: { type: "none", label: "" } };  // never happens: checked at build time
  return { display: fill(m.display), next_step: { ...m.next_step, label: fill(m.next_step.label) } };
}
