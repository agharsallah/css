// The voicebot contract as the widget uses it. Source of truth: openapi/*.json (exported from the services).

export type Behaviour = 'ANSWER' | 'CALCULATE' | 'CLARIFY' | 'GUIDE' | 'HANDOVER';
export type SupportStatus = 'sourced' | 'calculated' | 'general';

export interface Citation {
  n: number;
  title: string;
  url: string;
  publisher: string;
  section: string;
}

export interface SentenceSupport {
  text: string;
  status: SupportStatus;
  sources: number[];
  passage: string | null;
  overlap: number;
}

export interface AnswerRequest {
  text: string;
  locale: string;
  session_id?: string;
  channel: 'voice' | 'text';
}

export interface AnswerResult {
  behaviour: Behaviour;
  label: string;
  speech_text: string;
  display_text: string;
  citations: Citation[];
  numbers: { amounts?: number[]; calculator?: Record<string, unknown> | null };
  follow_up_question: string | null;
  next_step: { type: string; label: string };
  uncertainty: string | null;
  locale: string;
  speech_locale_used: string;
  sentences: SentenceSupport[];
  session_id: string | null;
  fallback: boolean;
}

export interface TimelineBill {
  amount: number;
  date?: string | null;
  label?: string | null;
  hospital_days?: number;
}

export interface TimelineRequest {
  bills: TimelineBill[];
  franchise: number;
  age_group: 'adult' | 'child';
  multimed: boolean;
}

export type Phase = 'franchise' | 'co_payment' | 'cap_reached';

export interface TimelineRow {
  index: number;
  date: string | null;
  label: string | null;
  bill: number;
  franchise_part: number;
  co_payment: number;
  hospital_contribution: number;
  customer: number;
  insurer: number;
  franchise_used: number;
  co_payment_used: number;
  customer_total: number;
  insurer_total: number;
  phase_after: Phase;
}

export interface Timeline {
  year: number;
  franchise: number;
  co_payment_cap: number;
  co_payment_rate: number;
  rows: TimelineRow[];
  max_out_of_pocket: number;
  totals: { bills: number; customer: number; insurer: number; franchise_used: number; co_payment_used: number };
  sources: string[];
}

export interface LocaleOption {
  code: string;
  label: string;
  kind: string;
}

export interface SpeechJob {
  id: string;
  status: 'queued' | 'running' | 'done' | 'error';
  cached: boolean;
  audio_url: string | null;
  error: string | null;
}

/** A result plus where it came from: the live services, or the built-in demo data when they are not reachable. */
export interface Sourced<T> {
  data: T;
  demo: boolean;
}
