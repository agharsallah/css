/** Fixtures that follow the orchestrator's real contracts: `TurnResult` (orchestrator/src/orchestrator/models.py),
 * `TraceRecord` (trace.py: merged phases, child spans on answer-engine's clock) and the session list of
 * `GET /v1/traces?session_id=`. Reviewed texts and their styles come from config/responses.yaml, the locales from
 * config/locales.yaml, as the orchestrator builds them: no message is invented here. */

import { readFileSync } from "node:fs";

import { parse } from "yaml";

import type {
  Citation,
  ConfigInfo,
  ResponseStyle,
  SessionTraces,
  TraceRecord,
  TraceSpan,
  TranscribeResult,
  TurnRequest,
  TurnResult,
} from "../src/api/types";

// --- the shared configuration (config/) --------------------------------------------------------------------

interface CatalogueText {
  display: string;
  speech: string;
  next_step: { type: string; label: string };
}
interface CatalogueEntry {
  behaviour: string;
  tts: ResponseStyle["tts"];
  avatar: ResponseStyle["avatar"];
  [language: string]: unknown;
}
interface Catalogue {
  placeholders: Record<string, string>;
  behaviours: Record<string, { tts: ResponseStyle["tts"]; avatar: ResponseStyle["avatar"] }>;
  responses: Record<string, CatalogueEntry>;
}

const configFile = (name: string) => readFileSync(new URL(`../../config/${name}`, import.meta.url), "utf-8");
const catalogue = parse(configFile("responses.yaml")) as Catalogue;
const localeTable = (parse(configFile("locales.yaml")) as {
  locales: Record<string, { label: string; name: string; language: string; kind: string }>;
}).locales;

/** A reviewed message as css_config.responses.get(key, language, **fill) gives it. */
export function template(key: string, language: string, fill: Record<string, string> = {}) {
  const entry = catalogue.responses[key];
  if (!entry) throw new Error(`config/responses.yaml has no "${key}"`);
  const values = { ...catalogue.placeholders, ...fill };
  const sub = (s: string) => s.replace(/\{(\w+)\}/g, (all, name: string) => values[name] ?? all);
  const t = entry[language] as CatalogueText;
  return {
    behaviour: entry.behaviour,
    style: { tts: entry.tts, avatar: entry.avatar } satisfies ResponseStyle,
    display: sub(t.display),
    speech: sub(t.speech),
    next_step: { type: t.next_step.type, label: sub(t.next_step.label) },
  };
}

const behaviourStyle = (behaviour: string): ResponseStyle => catalogue.behaviours[behaviour]!;

export const DEFAULT_LOCALE = "de-CH";  // the orchestrator's default (settings.default_locale)

/** GET /v1/config as the orchestrator builds it from css_config.locales, every service up. */
export function configInfo(): ConfigInfo {
  return {
    locales: Object.entries(localeTable).map(([code, l]) => ({
      code, id: `${l.label}-${code}`, label: l.label, name: l.name, language: l.language, kind: l.kind })),
    default_locale: DEFAULT_LOCALE,
    features: { text: true, voice: true, speech_out: true, sign: true },
    services: { privacy: "ok", guardrails: "ok", answer: "ok", speech_in: "ok", tts: "ok", sign: "ok" },
  };
}

// --- TurnResult ---------------------------------------------------------------------------------------------

/** What the orchestrator adds to answer-engine's citations (models.py `Citation`: extra fields are sent too). */
type WireCitation = Citation & { publisher: string; section: string; id: string; content_id: string };
export type WireTurnResult = Omit<TurnResult, "citations"> & { citations: WireCitation[] };

/** The ids come from the request, as on the real orchestrator (it echoes trace_id and session_id). */
function base(req: TurnRequest): Pick<WireTurnResult, "trace_id" | "session_id" | "language" | "locale"
  | "speech_locale_used" | "pii_found" | "timings_ms" | "follow_up_question" | "uncertainty" | "failures"> {
  return {
    trace_id: req.trace_id ?? "missing-trace-id", session_id: req.session_id, language: "de", locale: DEFAULT_LOCALE,
    speech_locale_used: DEFAULT_LOCALE, pii_found: false, follow_up_question: null, uncertainty: null, failures: [],
    timings_ms: { privacy: 140, guardrails: 760, answer: 9_800, total: 10_700 },
  };
}

/** A calculated answer with two numbered sources. Typed turns come back without speech_text (channel text). */
export function calculatedAnswer(req: TurnRequest): WireTurnResult {
  return {
    ...base(req),
    display_text: "Bei einer Rechnung von CHF 1000 und einer Franchise von CHF 300 zahlen Sie CHF 370 [1]. "
      + "Davon sind CHF 300 Franchise und CHF 70 Selbstbehalt (10 % der restlichen CHF 700) [2].\n\n"
      + "Der Selbstbehalt ist pro Jahr auf CHF 700 begrenzt [2].",
    speech_text: "",
    citations: [
      { n: 1, title: "Franchise und Selbstbehalt", url: "https://www.bag.admin.ch/franchise", publisher: "BAG",
        section: "Kostenbeteiligung", id: "bag:de/franchise#2", content_id: "bag:de/franchise" },
      { n: 2, title: "Selbstbehalt: wie viel zahle ich?", url: "https://www.css.ch/selbstbehalt", publisher: "CSS",
        section: "", id: "css_page:de/selbstbehalt#1", content_id: "css_page:de/selbstbehalt" },
    ],
    behaviour: "CALCULATE", label: "CALCULATE", next_step: { type: "mycss", label: "Rechnung in myCSS ansehen" },
    fallback: false, guard: { verdict: "PASS", emergency_number: null }, style: behaviourStyle("CALCULATE"),
  };
}

/** A calculation that answer-engine planned a donut for (TurnResult.visual): the card is asked for after it. */
export function calculatedWithVisual(req: TurnRequest): WireTurnResult {
  return { ...calculatedAnswer(req), visual: { form: "donut", rule: "calculation" } };
}

/** extra_generation's own reference donut (extra_generation/examples), as POST /v1/visual returns it. */
export const billSplitVisual: unknown = JSON.parse(readFileSync(
  new URL("../../extra_generation/examples/bill-split.chart.json", import.meta.url), "utf-8"));

/** A short follow-up answer (one source). */
export function followUpAnswer(req: TurnRequest): WireTurnResult {
  return {
    ...base(req),
    display_text: "Mit einer Franchise von CHF 500 zahlen Sie CHF 550 [1].",
    speech_text: "",
    citations: [{ n: 1, title: "Franchise und Selbstbehalt", url: "https://www.bag.admin.ch/franchise",
                  publisher: "BAG", section: "Kostenbeteiligung", id: "bag:de/franchise#2",
                  content_id: "bag:de/franchise" }],
    behaviour: "CALCULATE", label: "CALCULATE", next_step: { type: "none", label: "" }, fallback: false,
    guard: { verdict: "PASS", emergency_number: null }, style: behaviourStyle("CALCULATE"),
  };
}

/** EMERGENCY: the guardrails' verdict, answered with the reviewed template (answer-engine's, same catalogue). */
export function emergencyAnswer(req: TurnRequest): WireTurnResult {
  const t = template("EMERGENCY", "de", { emergency_number: "144" });
  return {
    ...base(req),
    display_text: t.display, speech_text: t.speech, citations: [], behaviour: t.behaviour, label: "EMERGENCY",
    next_step: t.next_step, fallback: true, guard: { verdict: "EMERGENCY", emergency_number: "144" }, style: t.style,
  };
}

/** answer-engine timed out on a PASS turn: policy.answer_failed -> `service_unavailable`, label HANDOVER, HTTP 200,
 * `fallback: true`, and `failures` names the step. */
export function answerTimedOut(req: TurnRequest): WireTurnResult {
  const t = template("service_unavailable", "de");
  return {
    ...base(req),
    display_text: t.display, speech_text: t.speech, citations: [], behaviour: t.behaviour, label: "HANDOVER",
    next_step: t.next_step, fallback: true, guard: { verdict: "PASS", emergency_number: null }, style: t.style,
    failures: [{ step: "answer", kind: "timeout" }],
    timings_ms: { privacy: 150, guardrails: 700, answer: 120_000, total: 120_900 },
  };
}

/** A spoken Basel German question whose dialect rendering failed its checks: the answer-engine reports
 * `speech_locale_used: de-CH` for a `gsw-BS` turn (the voice then speaks Hochdeutsch). */
export function spokenAnswer(req: TurnRequest): WireTurnResult {
  return {
    ...calculatedAnswer(req),
    locale: "gsw-BS",
    speech_locale_used: "de-CH",
    speech_text: "Bei einer Rechnung von 1000 Franken und einer Franchise von 300 Franken zahlen Sie 370 Franken.",
  };
}

/** A grounded explanation with an uncertainty note, personal data removed on the way, two sources from two
 * publishers (BAG cited first). */
export function explainedAnswer(req: TurnRequest): WireTurnResult {
  return {
    ...base(req),
    pii_found: true,
    display_text: "Die Franchise ist der feste Betrag, den Sie pro Kalenderjahr an Ihre Arztkosten selbst zahlen [1]. "
      + "Danach zahlen Sie 10 % Selbstbehalt, höchstens CHF 700 im Jahr [1].\n\n"
      + "Bei der CSS können Sie die Franchise jedes Jahr auf den 1. Januar wechseln [2].",
    speech_text: "",
    uncertainty: "Ob für Ihre Kinder eine andere Franchise gilt, weiss ich nicht sicher.",
    citations: [
      { n: 1, title: "Krankenversicherung: Prämien und Kostenbeteiligung", url: "https://www.bag.admin.ch/kostenbeteiligung",
        publisher: "BAG", section: "Kostenbeteiligung", id: "bag:de/kostenbeteiligung#1",
        content_id: "bag:de/kostenbeteiligung" },
      { n: 2, title: "Franchise wechseln", url: "https://www.css.ch/franchise-wechseln", publisher: "CSS",
        section: "Franchise", id: "css_page:de/franchise-wechseln#1", content_id: "css_page:de/franchise-wechseln" },
    ],
    behaviour: "ANSWER", label: "ANSWER", next_step: { type: "priminfo", label: "Prämien vergleichen auf priminfo" },
    fallback: false, guard: { verdict: "PASS", emergency_number: null }, style: behaviourStyle("ANSWER"),
  };
}

/** A normal answer that cites nothing: the absence is said, not hidden. */
export function uncitedAnswer(req: TurnRequest): WireTurnResult {
  return {
    ...base(req),
    display_text: "Gerne helfe ich Ihnen bei Fragen zu Franchise, Selbstbehalt und Prämien.",
    speech_text: "", citations: [], behaviour: "ANSWER", label: "ANSWER", next_step: { type: "none", label: "" },
    fallback: false, guard: { verdict: "PASS", emergency_number: null }, style: behaviourStyle("ANSWER"),
  };
}

/** CLARIFY: the bot asks back (reviewed template, behaviour CLARIFY, not a fallback). */
export function clarifyAnswer(req: TurnRequest): WireTurnResult {
  const t = template("CLARIFY", "de");
  return {
    ...base(req),
    display_text: t.display, speech_text: "", citations: [], behaviour: "CLARIFY", label: "CLARIFY",
    next_step: t.next_step, fallback: false, guard: { verdict: "PASS", emergency_number: null }, style: t.style,
  };
}

/** A blocked turn: MEDICAL_REFER, the reviewed template with its next step. */
export function medicalAnswer(req: TurnRequest): WireTurnResult {
  const t = template("MEDICAL_REFER", "de");
  return {
    ...base(req),
    display_text: t.display, speech_text: "", citations: [], behaviour: t.behaviour, label: "MEDICAL_REFER",
    next_step: t.next_step, fallback: true, guard: { verdict: "MEDICAL_REFER", emergency_number: null }, style: t.style,
  };
}

// --- voice in -----------------------------------------------------------------------------------------------

/** Speech-in's answer for a Basel German question with an amount to read back (the picker chose Basel). */
export function baselTranscript(): TranscribeResult {
  return {
    text: "Meine Franchise ist 300 Franken und die Rechnung vom Arzt 1000 Franken, was zahle ich?",
    language: "de", locale: "gsw-BS",
    dialect: { locale: "gsw-BS", label: "Basel", id: "Basel-gsw-BS", confidence: 1, source: "picker", use_for_voice: true },
    needs_confirmation: false,
    words: [
      { word: "Meine", p: 0.95 }, { word: "Franchise", p: 0.93 }, { word: "ist", p: 0.6, flag: "check" },
      { word: "300", p: 0.9 }, { word: "Franken", p: 0.92 }, { word: "und", p: 0.97 }, { word: "die", p: 0.97 },
      { word: "Rechnung", p: 0.4, flag: "low" }, { word: "vom", p: 0.9 }, { word: "Arzt", p: 0.9 },
      { word: "1000", p: 0.45 }, { word: "Franken,", p: 0.9 }, { word: "was", p: 0.96 }, { word: "zahle", p: 0.95 },
      { word: "ich?", p: 0.96 },
    ],
    read_back: {
      prompt: "Zur Kontrolle: 300 Franken, 1000 Franken. Stimmt das so?",
      items: [
        { type: "amount", text: "300 Franken", label: "Franchise", value: 300, unit: "CHF", confidence: 0.9 },
        { type: "amount", text: "1000 Franken", label: "Rechnung", value: 1000, unit: "CHF", confidence: 0.45 },
      ],
      uncertain: true,
    },
    trace_id: "7a1ce0000000000000000000000000aa",
    session_id: null,
  };
}

/** A Bernese question with no hint: Speech-in's text dialect ID read the region in the words (source `text`). */
export function bernTranscript(): TranscribeResult {
  return {
    text: "Muess i d Rächnig zersch süber zahle u när der Krankekasse schicke?",
    language: "de", locale: "gsw-BE",
    dialect: { locale: "gsw-BE", label: "Bern", id: "Bern-gsw-BE", confidence: 0.88, source: "text",
               use_for_voice: true, confirm: true, classifier: null,
               text: { locale: "gsw-BE", confidence: 0.88, region_validated: true, standard: 0.02 }, suggested: null },
    needs_confirmation: false, words: [], read_back: null,
    trace_id: "7a1ce0000000000000000000000000be", session_id: null,
  };
}

/** Swiss German, region unknown (`gsw`): the region was not validated, so it is only `suggested` (Bern, 0.42). */
export function unsureTranscript(): TranscribeResult {
  return {
    text: "Wie vill muess i sälber zahle, wenn d Franchise 300 Franke isch?",
    language: "de", locale: "gsw",
    dialect: { locale: "gsw", label: "Swiss German", id: "Swiss German-gsw", confidence: 0, source: "none",
               use_for_voice: false, confirm: false, classifier: null,
               text: { locale: "gsw-BE", confidence: 0.42, region_validated: false, standard: 0.31 },
               suggested: { locale: "gsw-BE", label: "Bern", id: "Bern-gsw-BE", confidence: 0.42, source: "text" } },
    needs_confirmation: false, words: [], read_back: null,
    trace_id: "7a1ce0000000000000000000000000c1", session_id: null,
  };
}

/** A spoken answer rendered in the turn's dialect (or Standard German for `gsw`), with its Standard German speech
 * for /v1/respeak and the voice choice the orchestrator adds to voice turns. */
export function voiceAnswer(req: TurnRequest): WireTurnResult {
  const dialect = req.locale?.startsWith("gsw-") ? req.locale : null;
  const standard = "Bei einer Rechnung von 1000 Franken und einer Franchise von 300 Franken zahlen Sie 370 Franken.";
  const hint = req.dialect?.source;
  return {
    ...calculatedAnswer(req),
    locale: req.locale ?? DEFAULT_LOCALE,
    speech_locale_used: dialect ?? DEFAULT_LOCALE,
    speech_text: dialect ? "Bi re Rächnig vo 1000 Franke u re Franchise vo 300 Franke zahlet Dir 370 Franke." : standard,
    speech_text_standard: standard,
    voice: dialect
      ? { locale: dialect, speech_locale: dialect, dialect: true,
          source: hint === "picker" || hint === "user" ? "picked" : "detected",
          reason: hint === "text" ? `detected (text, 0.88): ${dialect}` : `picked by you: ${dialect} chosen in the UI`,
          confidence: req.dialect?.confidence ?? null, method: hint === "text" ? "text" : null }
      : { locale: "gsw", speech_locale: DEFAULT_LOCALE, dialect: false, source: "fallback",
          reason: "Swiss German, region unknown: Standard German", confidence: null, method: null },
  };
}

// --- sign language ------------------------------------------------------------------------------------------

/** GET /v1/sign/vocabulary (sign-api's shape): a few signs of each kind, one without samples. */
export const signVocabulary = {
  locale: "sgg-CH",
  signs: [
    { gloss: "WAS", text: "was", kind: "sign", topic: "question", samples: 4 },
    { gloss: "FRANCHISE", text: "Franchise", kind: "sign", topic: "insurance", samples: 3 },
    { gloss: "PRAEMIE", text: "Prämie", kind: "sign", topic: "insurance", samples: 0 },
    { gloss: "HALLO", text: "hallo", kind: "sign", topic: "conversation", samples: 5 },
    { gloss: "A", text: "A", kind: "letter", topic: "alphabet", samples: 2 },
    { gloss: "3", text: "3", kind: "number", topic: "numbers", samples: 2 },
  ],
  trained_glosses: 5,
  total_samples: 16,
};

// --- traces -------------------------------------------------------------------------------------------------

export const SESSION_ID = "5e55100000000000000000000000c0de";
export const VOICE_TRACE = "7a1ce000000000000000000000000001";
export const BLOCKED_TRACE = "7a1ce000000000000000000000000002";
export const TYPED_TRACE = "7a1ce000000000000000000000000003";

const span = (s: Partial<TraceSpan> & Pick<TraceSpan, "name" | "start_ms" | "ms">): TraceSpan =>
  ({ parent: null, ok: true, error: null, model: null, detail: {}, ...s });

/** A spoken turn whose speech output failed (tts-api down: its span is an error, the turn is ok), as GET
 * /v1/traces/{id} merges its three phases: speech_in's record, the turn's (answer-engine's steps as children,
 * sorted by their start, tool calls under compose), then tts's. The masked text holds markup on purpose: it must be
 * shown as text. */
export const MASKED_TEXT = "Rechnung 1000, Franchise 300 <img src=x onerror=\"window.__pwned=1\"> von [NAME]";

export const voiceTrace: TraceRecord = {
  trace_id: VOICE_TRACE, session_id: SESSION_ID, started_at: "2026-12-05T13:02:11.120+00:00", total_ms: 14_200,
  ok: true, phase: "speech_in+turn+tts", apertus_calls: 6,
  input: { input_mode: "voice", locale: "gsw-BS", locale_defaulted: false, chars: 62,
           dialect: { locale: "gsw-BS", confidence: 0.91 }, speech_in: { bytes: 48_000, content_type: "audio/webm" } },
  spans: [
    span({ name: "speech_in", start_ms: 0, ms: 1_850,
           detail: { language: "de", locale: "gsw-BS", dialect_confidence: 0.91, dialect_source: "classifier",
                     use_for_voice: true, stt_confidence: 0.88, language_confidence: 0.97, duration_s: 4.2,
                     model: "faster-whisper-large-v3", needs_confirmation: false, words: 11, low_words: 0,
                     chars: 62 } }),
    span({ name: "privacy", start_ms: 1_900, ms: 140,
           detail: { pii_found: true, categories: ["NAME"], llm_checked: true, chars: 64, text: MASKED_TEXT } }),
    span({ name: "guardrails", start_ms: 2_040, ms: 760,
           detail: { history: 1, verdict: "PASS", rule: "apertus", llm_checked: true, injection_suspected: false,
                     emergency_kind: null } }),
    span({ name: "answer", start_ms: 2_800, ms: 9_800,
           detail: { channel: "voice", behaviour: "CALCULATE", label: "CALCULATE", fallback: false, fail_reason: null,
                     citations: 2, tool_calls: ["search_knowledge", "calculate_cost_share"],
                     speech_locale_used: "gsw-BS", failed_checks: [], service_ms: 9_760,
                     usage: { prompt_tokens: 9_120, completion_tokens: 610, total_tokens: 9_730 } } }),
    span({ name: "answer.understand", parent: "answer", start_ms: 5, ms: 510, model: "apertus-v1-5-8b",
           detail: { behaviour: "CALCULATE", slots: ["bill_amount", "franchise"], queries: 1, additional_bill: false,
                     pending_question: false, usage: { prompt_tokens: 1_900, completion_tokens: 90, total_tokens: 1_990 } } }),
    span({ name: "answer.calculator", parent: "answer", start_ms: 520, ms: 2,
           detail: { inputs: ["bill_amount", "franchise"] } }),
    span({ name: "answer.retrieve", parent: "answer", start_ms: 525, ms: 950,
           detail: { queries: 1, backend: "knowledge-api", found: 8, kept: 4,
                     pages: ["bag:de/franchise", "css_page:de/selbstbehalt"] } }),
    span({ name: "answer.compose", parent: "answer", start_ms: 1_480, ms: 6_900, model: "apertus-v1-5-70b",
           detail: { tools: ["search_knowledge", "read_document", "calculate_cost_share"],
                     tool_calls: ["search_knowledge", "calculate_cost_share"],
                     usage: { prompt_tokens: 6_400, completion_tokens: 420, total_tokens: 6_820 } } }),
    span({ name: "answer.tool.search_knowledge", parent: "answer.compose", start_ms: 3_100, ms: 640,
           detail: { result_chars: 5_120, passages: 6, pages: ["bag:de/franchise", "css_page:de/franchise-wahl"],
                     sources_added: 1 } }),
    span({ name: "answer.tool.calculate_cost_share", parent: "answer.compose", start_ms: 4_200, ms: 3,
           detail: { result_chars: 310, calculations: 1 } }),
    span({ name: "answer.dialect", parent: "answer", start_ms: 8_400, ms: 1_350, model: "apertus-v1-5-70b",
           detail: { locale: "gsw-BS", retry: false,
                     usage: { prompt_tokens: 820, completion_tokens: 100, total_tokens: 920 } } }),
    span({ name: "tts", start_ms: 12_700, ms: 1_500, ok: false, error: "unreachable",
           detail: { locale_requested: "gsw-BS", locale: "gsw-BS", input_variety: "dialect", dialect_rendered: true,
                     tone: "neutral", professionalism: "standard", safe_mode: false, format: "mp3", chars: 118 } }),
  ],
  result: { behaviour: "CALCULATE", label: "CALCULATE", fallback: false, verdict: "PASS", pii_found: true,
            citations: 2, speech_locale_used: "gsw-BS", style: behaviourStyle("CALCULATE"), failures: [],
            speech_in: {}, tts: { error: { step: "tts", kind: "unreachable" } },
            voice: { locale: "gsw-BS", speech_locale: "gsw-BS", dialect: true, source: "detected",
                     reason: "detected (classifier, 0.91): Speech-in's dialect classifier heard gsw-BS, a validated region",
                     confidence: 0.91, method: "classifier" } },
};

/** The spans in reading order (top level by start, children under their parent) and their depth. */
export const voiceTraceOrder: [string, number][] = [
  ["speech_in", 0], ["privacy", 0], ["guardrails", 0], ["answer", 0],
  ["answer.understand", 1], ["answer.calculator", 1], ["answer.retrieve", 1], ["answer.compose", 1],
  ["answer.tool.search_knowledge", 2], ["answer.tool.calculate_cost_share", 2], ["answer.dialect", 1], ["tts", 0],
];

/** A blocked turn: the guardrails said MEDICAL_REFER, answer-engine answered with its template. */
export const blockedTrace: TraceRecord = {
  trace_id: BLOCKED_TRACE, session_id: SESSION_ID, started_at: "2026-12-05T13:03:40.500+00:00", total_ms: 1_420,
  ok: true, phase: "turn", apertus_calls: 2,
  input: { input_mode: "text", locale: "de-CH", locale_defaulted: false, chars: 41, dialect: null },
  spans: [
    span({ name: "privacy", start_ms: 0, ms: 120,
           detail: { pii_found: false, categories: [], llm_checked: true, chars: 41,
                     text: "Soll ich wegen meiner Rückenschmerzen operieren?" } }),
    span({ name: "guardrails", start_ms: 120, ms: 980,
           detail: { history: 2, verdict: "MEDICAL_REFER", rule: "apertus", llm_checked: true,
                     injection_suspected: false, emergency_kind: null } }),
    span({ name: "answer", start_ms: 1_100, ms: 310,
           detail: { channel: "text", behaviour: "HANDOVER", label: "MEDICAL_REFER", fallback: true, fail_reason: null,
                     citations: 0, tool_calls: [], speech_locale_used: "de-CH", failed_checks: [], service_ms: 290,
                     usage: {} } }),
    span({ name: "answer.template", parent: "answer", start_ms: 4, ms: 0, detail: { key: "MEDICAL_REFER" } }),
  ],
  result: { behaviour: "HANDOVER", label: "MEDICAL_REFER", fallback: true, verdict: "MEDICAL_REFER", pii_found: false,
            citations: 0, speech_locale_used: "de-CH", style: template("MEDICAL_REFER", "de").style, failures: [] },
};

/** GET /v1/traces?session_id= : newest first. */
export const sessionTraces: SessionTraces = {
  session_id: SESSION_ID,
  traces: [
    { trace_id: TYPED_TRACE, started_at: "2026-12-05T13:05:02.010+00:00", phase: "turn", ok: false, total_ms: 120_900,
      input_mode: "text", verdict: "PASS", label: "HANDOVER", template: "service_unavailable" },
    { trace_id: BLOCKED_TRACE, started_at: blockedTrace.started_at, phase: "turn", ok: true, total_ms: 1_420,
      input_mode: "text", verdict: "MEDICAL_REFER", label: "MEDICAL_REFER", template: "MEDICAL_REFER" },
    { trace_id: VOICE_TRACE, started_at: voiceTrace.started_at, phase: "speech_in+turn+tts", ok: true,
      total_ms: 14_200, input_mode: "voice", verdict: "PASS", label: "CALCULATE", template: null },
  ],
};
