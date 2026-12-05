// Types of avatar2d.js (plain JS, no build step).

export interface Character2D {
  id: string;
  name: string;
  gender: "female" | "male";
  region: string;
  /** the language region the character is from */
  lang: string;
  /** the greeting before the first question, per UI language (de, fr, it, en) */
  greetings: Record<string, string>;
  [key: string]: unknown;
}

export declare const CHARACTERS2D: Record<string, Character2D>;
export declare const CHARACTER_IDS: string[];
export declare const EMOTIONS: Record<string, Record<string, number>>;

/** config/responses.yaml `avatar` plus the TTS tone and the bot's label (ANSWER, EMERGENCY, ...). */
export interface Style2D {
  mood?: string;
  gesture?: string | null;
  /** a second gesture in the middle of a long answer */
  later?: string;
  tone?: string;
  serious?: boolean;
  behaviour?: string;
}

export interface Speech2D {
  audio: AudioBuffer;
  words?: string[] | null;
  wtimes?: number[] | null;
  wdurations?: number[] | null;
  wchars?: number[][] | null;
  text?: string;
  style?: Style2D;
}

export interface Avatar2D {
  readonly character: string;
  readonly characters: string[];
  readonly audioCtx: AudioContext;
  readonly pose: Record<string, number>;
  readonly mode: "idle" | "listen" | "think" | "speak";
  /** the customer speaks; `level` (0..1) drives the back-channel nods */
  listen(level?: (() => number) | null): void;
  think(): void;
  idle(): void;
  feel(emotion: string): void;
  react(kind: "nod" | "doubleNod" | "smile" | "surprised" | "glance" | "tilt" | "browFlash" | "slowNod" | "breathDeep"): void;
  /** config/responses.yaml `gesture`: a bust has no hands, so the head, brows and shoulders carry it */
  gesture(name: "index" | "handup" | "side" | "shrug" | "chin"): void;
  /** the camera: the whole bust or closer, head and shoulders (the modes set it on their own) */
  frame(kind: "full" | "close"): void;
  wave(): void;
  /** the app plays a stream; the mouth follows `level` */
  speaking(level: () => number, style?: Style2D): void;
  /** plays `audio` lip-synced; resolves when done or stopped */
  speak(speech: Speech2D): Promise<void>;
  stop(): void;
  show(id: string): Promise<void>;
  dispose(): void;
}

export declare function createAvatar2d(el: HTMLElement, opts?: { character?: string; audioCtx?: AudioContext }): Avatar2D;
export declare function emotionFor(style?: Style2D): string;
export declare function spreadWords(text: string, ms: number): { words: string[]; wtimes: number[]; wdurations: number[] };
export declare function pcmToAudioBuffer(audioCtx: AudioContext, b64: string, sampleRate: number): AudioBuffer;
