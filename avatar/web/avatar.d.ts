// Types of avatar.js (the module itself is plain JS so the demo page runs without a build step).

import type { AvatarFile } from "./characters.js";

export * from "./characters.js";

/** How the avatar looks while it speaks: TalkingHead mood and gestures (config/responses.yaml `avatar`). */
export interface AvatarStyle {
  mood?: string;
  gesture?: string | null;
  /** a second gesture in the middle of a long answer */
  later?: string;
  /** the face (emoji gesture) when the answer is done */
  after?: string;
  serious?: boolean;
  anim?: boolean;
  /** the bot's behaviour label (ANSWER, CALCULATE, EMERGENCY, ...): picks the hand beats and the nod */
  behaviour?: string;
  [key: string]: unknown;
}

export interface AvatarSpeech {
  audio: AudioBuffer;
  /** null: the words of `text` are spread over the audio (voices without timings) */
  words?: string[] | null;
  wtimes?: number[] | null;
  wdurations?: number[] | null;
  wchars?: number[][] | null;
  text?: string;
  style?: AvatarStyle;
  lang?: string;
}

export interface Avatar {
  readonly head: unknown;
  readonly audioCtx: AudioContext;
  readonly character: string | null;
  readonly extras: { hair?: unknown; skin?: unknown };
  /** body language (motion.js); `pose` is tunable live */
  readonly motion: unknown;
  show(id: string): Promise<void>;
  listen(): void;
  think(opts?: { gesture?: string | null }): void;
  /** the greeting wave */
  wave(): void;
  /** "sign" an answer (a demo: standard two-handed hand shapes, not DSGS) for about as long as `text` would take,
   * or `ms`; resolves when done, or when stop() ended it */
  sign(opts?: { text?: string; ms?: number }): Promise<void>;
  /** dance until stop() (the hidden fun page); `clock`: ms since a beat of the music */
  dance(opts?: { bpm?: number; clock?: () => number }): void;
  /** resolves when the answer has been spoken, or when stop() ended it */
  speak(speech: AvatarSpeech): Promise<void>;
  stop(): void;
  dispose(): void;
}

export interface AvatarOptions {
  audioCtx?: AudioContext;
  characters: Record<string, AvatarFile>;
  bodies?: Record<string, "F" | "M">;
  character?: string;
  /** { idle } when the breathing-idle file exists (findAnimations(animations())) */
  animations?: Partial<Record<"idle", string>>;
  /** hand beats for this answer (default: friendly behaviours, BEAT_BEHAVIOURS) */
  talkingAnimFor?: (style: AvatarStyle) => boolean;
  /** a nod when this answer is done (default: informative behaviours, NOD_BEHAVIOURS) */
  nodAfter?: (style: AvatarStyle) => boolean;
  fx?: boolean;
  hair?: boolean;
  lipsync?: "a2f" | "letters" | "old";
  emphasis?: number;
  onProgress?: (percent: number) => void;
  isBusy?: () => boolean;
}

export const BEAT_BEHAVIOURS: Set<string>;
export const NOD_BEHAVIOURS: Set<string>;
export function createAvatar(el: HTMLElement, opts: AvatarOptions): Promise<Avatar>;
export function pcmToAudioBuffer(audioCtx: AudioContext, b64: string, sampleRate: number): AudioBuffer;
export function spreadWords(text: string, durationMs: number): { words: string[]; wtimes: number[]; wdurations: number[] };
