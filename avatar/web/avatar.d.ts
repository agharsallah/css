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
  show(id: string): Promise<void>;
  listen(): void;
  think(opts?: { gesture?: string | null }): void;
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
  animations?: Partial<Record<"talking" | "thinking" | "greeting", string>>;
  talkingAnimFor?: (style: AvatarStyle) => boolean;
  fx?: boolean;
  hair?: boolean;
  lipsync?: "a2f" | "letters" | "old";
  emphasis?: number;
  onProgress?: (percent: number) => void;
  isBusy?: () => boolean;
}

export function createAvatar(el: HTMLElement, opts: AvatarOptions): Promise<Avatar>;
export function pcmToAudioBuffer(audioCtx: AudioContext, b64: string, sampleRate: number): AudioBuffer;
export function spreadWords(text: string, durationMs: number): { words: string[]; wtimes: number[]; wdurations: number[] };
