/** Wire format shared with sign-api (backend/src/sign_api/models.py). */

export type Point = number[]; // [x, y, z] or [x, y, z, visibility], x/y in 0..1 of the image

export interface Frame {
  t: number; // ms since the clip started
  pose?: Point[] | null; // 33 points
  left_hand?: Point[] | null; // 21 points, the SIGNER's left hand
  right_hand?: Point[] | null; // 21 points, the signer's right hand
  face?: Point[] | null;
}

export type Mode = "sentence" | "single" | "spell";

export interface Candidate {
  gloss: string;
  confidence: number;
}

export interface RecognizedSign {
  gloss: string;
  text: string | null;
  kind: string | null;
  confidence: number;
  start_ms: number;
  end_ms: number;
  alternatives: Candidate[];
}

export interface SignInResponse {
  locale: string;
  glosses: string[];
  signs: RecognizedSign[];
  text_de: string;
  confidence: number;
  needs_confirmation: boolean;
  recognizer: string;
  composer: string;
  warnings: string[];
}

export interface ComposeResponse {
  locale: string;
  glosses: string[];
  text_de: string;
  composer: string;
  warnings: string[];
}

export interface VocabularyEntry {
  gloss: string;
  text: string;
  kind: string;
  topic: string | null;
  samples: number;
}

export interface VocabularyResponse {
  locale: string;
  signs: VocabularyEntry[];
  trained_glosses: number;
  total_samples: number;
}

export interface SampleInfo {
  id: string;
  gloss: string;
  frames: number;
  signer: string | null;
  created: string;
  source: string | null;
  reference_url: string | null;
}

export interface SampleDetail extends SampleInfo {
  text: string | null;
  aspect: number;
  start: number;
  end: number;
  clip: Frame[];
}

export interface EvalResponse {
  samples: number;
  glosses: number;
  accuracy: number | null;
  top3_accuracy: number | null;
  per_gloss: Record<string, number>;
  confusions: [string, string, number][];
  method: string;
}
