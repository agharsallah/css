/** The audit page's own words. It is a page for the team (who answered what, how, how fast), in German like the
 * app's default; the failure texts come from config/responses.yaml (api/messages.ts), never written here. */

import type { FactKey } from "./model";

export const text = {
  title: "Ablauf eines Turns",
  back: "Zur App",
  session: "Gespräch",
  turns: "Turns dieses Gesprächs",
  turnsEmpty: "Zu diesem Gespräch sind keine Turns gespeichert.",
  turnsLoading: "Turns werden geladen …",
  pick: "Einen Turn wählen, um seinen Ablauf zu sehen.",
  noParams: "Kein Turn gewählt: die Seite wird mit ?trace_id= oder ?session_id= geöffnet (Link «Details» in der App).",
  loading: "Ablauf wird geladen …",
  notFound: "Diesen Turn gibt es nicht (mehr): die Trace-ID ist unbekannt.",
  listUnavailable: "Die Liste der Turns ist nicht verfügbar.",
  waterfall: "Zeitachse der Schritte",
  step: "Schritt",
  time: "Zeit",
  duration: "Dauer",
  status: "Status",
  ok: "ok",
  failed: "Fehler",
  turnOk: "Turn ok",
  turnFailed: "Turn mit Fehlern",
  started: "Start",
  total: "Gesamt",
  phase: "Phasen",
  inputMode: "Eingabe",
  locale: "Locale",
  voice: "Stimme",
  verdict: "Verdict",
  label: "Label",
  behaviour: "Verhalten",
  template: "Vorlage",
  noTemplate: "keine (generierte Antwort)",
  checks: "Checks",
  checksOk: "alle bestanden",
  checksNotRun: "nicht gelaufen",
  tokens: "Tokens",
  modelCalls: "Modellaufrufe",
  apertusCalls: "Apertus-Aufrufe",
  failures: "Fehlgeschlagene Schritte",
  fallback: "Vorlage statt Antwort",
  yes: "ja",
  no: "nein",
  ms: "ms",
  spanDetails: "Details",
  traceId: "Trace-ID",
} as const;

/** The label of a fact about a span. */
export const factLabel: Record<Exclude<FactKey, "other">, string> = {
  error: "Fehler",
  model: "Modell",
  tokens: "Tokens (Prompt → Antwort)",
  tool_calls: "Tool-Aufrufe",
  tools: "Verfügbare Tools",
  verdict: "Verdict",
  rule: "Regel",
  checks: "Checks",
  template: "Vorlage",
  fail_reason: "Grund",
  pages: "Seiten",
  text: "Maskierter Text",
};

const number = new Intl.NumberFormat("de-CH");

export const ms = (n: number | null | undefined): string => (n === null || n === undefined ? "–" : `${number.format(n)} ms`);

export const count = (n: number): string => number.format(n);

/** "14:03:27" in the reader's time zone; the full ISO time as the title. */
export function clock(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString("de-CH", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function dateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("de-CH", { dateStyle: "medium", timeStyle: "medium" });
}
