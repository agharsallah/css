/** The orchestrator's contract as the browser sees it (orchestrator/README.md, src/orchestrator/models.py,
 * voice/models.py). Only the fields the UI reads are typed; the server may send more. */

export type InputMode = "voice" | "text" | "sign";
export type Stage = "privacy" | "guard" | "answer";

export interface LocaleInfo {
  code: string;
  /** what people see, e.g. "Basel-gsw-BS" */
  id: string;
  label: string;
  language: string;
  /** "sign" locales are input only */
  kind: string;
  /** the long name, e.g. "Bärndütsch (Bern)" (older orchestrators: missing) */
  name?: string;
}

export interface ConfigInfo {
  locales: LocaleInfo[];
  default_locale: string;
  features: { text: boolean; voice: boolean; speech_out: boolean; sign: boolean; visual?: boolean };
  services: Record<string, string>;
}

/** Who chose the region: the caller (picker = the voice panel, user = the dialect widget) or Speech-in (classifier =
 * the audio, text = the transcript's words). */
export type DialectSource = "picker" | "user" | "classifier" | "text" | "language" | "none";

export interface DialectHint {
  locale: string;
  confidence: number | null;
  source?: DialectSource | null;
}

export interface TurnRequest {
  text: string;
  locale?: string;
  session_id: string;
  trace_id?: string;
  input_mode: InputMode;
  dialect?: DialectHint | null;
}

export interface Citation {
  n: number;
  title: string;
  url: string;
  publisher?: string;
  section?: string;
}

export interface NextStep {
  /** advisor | mycss | priminfo | doctor | emergency | none */
  type: string;
  label: string;
}

export interface TtsStyle {
  tone: string;
  professionalism: string;
  safe_mode: boolean;
}

export interface ResponseStyle {
  tts: TtsStyle;
  avatar: { mood: string; gesture: string };
}

/** Which voice speaks a voice turn's answer, and why (orchestrator `VoiceChoice`). */
export interface VoiceChoice {
  locale: string;
  speech_locale: string;
  dialect: boolean;
  /** detected (Speech-in found the region), picked (the caller), fallback (region unknown or not rendered), standard */
  source: "detected" | "picked" | "fallback" | "standard";
  reason: string;
  confidence?: number | null;
  method?: "classifier" | "text" | null;
}

export interface StepFailure {
  step: string;
  kind: string;
}

export interface TurnResult {
  display_text: string;
  speech_text: string;
  citations: Citation[];
  behaviour: string;
  label: string;
  next_step: NextStep;
  follow_up_question: string | null;
  uncertainty: string | null;
  language: string;
  locale: string;
  speech_locale_used: string;
  fallback: boolean;
  trace_id: string;
  session_id: string;
  guard: { verdict: string; emergency_number: string | null };
  pii_found: boolean;
  timings_ms: Record<string, number>;
  style: ResponseStyle;
  failures: StepFailure[];
  /** voice turns: which voice speaks and why (typed turns: null) */
  voice?: VoiceChoice | null;
  /** voice turns: the Standard German speech before any dialect rendering (what /v1/respeak takes) */
  speech_text_standard?: string | null;
  /** A chart or slides is worth drawing next to this answer (answer-engine planned it): POST /v1/visual makes it
   * while the answer is shown and spoken. Null for most answers and every template. */
  visual?: VisualOffer | null;
}

export interface VisualOffer {
  /** bar | line | donut | slides | auto */
  form: string;
  /** calculation | model | asked */
  rule: string;
}

/** POST /v1/visual: the Visual JSON (validated again before drawing), or why there is none (nothing to show). */
export interface VisualReply {
  ok: boolean;
  visual: unknown;
  form: string | null;
  reason: string | null;
  trace_id: string;
  session_id: string;
}

/** One word of Speech-in's transcript: whisper's probability `p`, and `flag` when it should be checked. */
export interface TranscriptWord {
  word: string;
  p: number;
  flag?: "low" | "check" | null;
}

export interface ReadBackItem {
  type: "amount" | "negation";
  text: string;
  label?: string | null;
  value?: number | null;
  unit?: string;
  confidence: number;
}

/** The facts that change the answer (amounts, negations), to confirm before sending. */
export interface ReadBack {
  prompt: string;
  items: ReadBackItem[];
  uncertain: boolean;
}

/** One detector's raw guess (Speech-in `dialect.classifier` / `dialect.text`), even when it was not used. */
export interface DialectGuess {
  locale: string;
  confidence: number;
  region_validated?: boolean;
  /** text dialect ID: the probability that the words are Standard German (its de-CH class) */
  standard?: number | null;
}

/** Speech-in's region decision. `source`: picker | classifier | text | language | none (`locale: gsw`, region unknown;
 * then `suggested` is the best guess to preselect, never the voice). */
export interface HeardDialect {
  locale: string;
  label: string;
  id: string;
  confidence: number;
  source?: DialectSource | string;
  use_for_voice?: boolean;
  confirm?: boolean;
  classifier?: DialectGuess | null;
  text?: DialectGuess | null;
  suggested?: { locale: string; label?: string; id?: string; confidence: number; source?: string } | null;
}

export interface TranscribeResult {
  text: string;
  language: string;
  locale: string;
  dialect: HeardDialect;
  needs_confirmation: boolean;
  words: TranscriptWord[];
  read_back: ReadBack | null;
  trace_id: string;
  session_id?: string | null;
}

export interface TranscribeHints {
  /** de | fr | it | en, or a locale */
  lang?: string;
  /** the picker's dialect: wins over Speech-in's classifier */
  dialect?: string;
  trace_id?: string;
  session_id?: string;
}

/** POST /v1/respeak: the last answer's speech again in a dialect the caller chose after the answer. */
export interface RespeakRequest {
  text: string;
  locale: string;
  session_id: string;
  trace_id?: string;
}

export interface RespeakResult {
  speech_text: string;
  locale: string;
  speech_locale_used: string;
  voice: VoiceChoice;
  trace_id: string;
  session_id: string | null;
}

export interface SpeechRequest {
  text: string;
  locale: string;
  style: ResponseStyle;
  trace_id: string;
  session_id: string;
  gender?: "female" | "male" | "any";
}

/** `/v1/speech` with `timed: true`: 16-bit PCM and word timings for the 3D avatar's lip sync. */
export interface TimedSpeech {
  audio_b64: string;
  sample_rate: number;
  duration_ms: number;
  words: string[] | null;
  wtimes: number[] | null;
  wdurations: number[] | null;
  wchars?: number[][] | null;
  locale: string;
}

// --- the audit view: GET /v1/traces/{id} and GET /v1/traces?session_id= (orchestrator/src/orchestrator/trace.py) ---

/** Token counts of one model call (answer-engine's child spans), or of the whole answer (the `answer` span). */
export interface TokenUsage {
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
}

/** One step of a turn. Top-level spans (`parent: null`) start `start_ms` after the start of the trace; answer-engine's
 * steps (`answer.*`, and tool calls `answer.tool.*` under `answer.compose`) `start_ms` after the start of their
 * top-level ancestor (answer-engine's own clock). `detail` holds names, counts, verdicts and page ids, and the masked
 * user text only when privacy-filter fully ran. */
export interface TraceSpan {
  name: string;
  parent: string | null;
  start_ms: number;
  ms: number;
  ok: boolean;
  /** a step error kind (unreachable, timeout, http_4xx, http_5xx, bad_response), "cancelled", or an exception type */
  error: string | null;
  model: string | null;
  detail: Record<string, unknown>;
}

/** One turn, its phases merged (`phase`: e.g. "speech_in+turn+tts"): every span on one time line. */
export interface TraceRecord {
  trace_id: string;
  session_id: string | null;
  /** ISO 8601, UTC */
  started_at: string;
  total_ms: number;
  ok: boolean;
  input: Record<string, unknown>;
  spans: TraceSpan[];
  result: Record<string, unknown>;
  apertus_calls: number;
  phase: string;
}

/** One turn of a session, as GET /v1/traces?session_id= lists it (newest first). */
export interface TraceSummary {
  trace_id: string;
  /** ISO 8601 */
  started_at: string;
  phase: string;
  ok: boolean;
  total_ms: number | null;
  input_mode: string | null;
  verdict: string | null;
  label: string | null;
  template: string | null;
}

export interface SessionTraces {
  session_id: string;
  traces: TraceSummary[];
}
