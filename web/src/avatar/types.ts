import type { ResponseStyle, TimedSpeech } from "../api/types";

export type AvatarMode = "idle" | "listen" | "think" | "speak";

/** What the app asks of an avatar, whichever is shown (3D or the voice orb). */
export interface AvatarView {
  readonly kind: "3d" | "orb";
  /** true: it speaks 16-bit PCM with word timings itself (lip sync); false: the app plays a stream */
  readonly lipSync: boolean;
  /** the character ids whose model files exist ("f", "m"); empty for the orb */
  readonly characters: readonly string[];
  /** the character shown, or null (the orb) */
  readonly character: string | null;
  listen(level: () => number): void;
  think(): void;
  idle(): void;
  /** the app plays the audio; the avatar shows it is speaking (orb: pulses with `level`) */
  speaking(level: () => number, style: ResponseStyle): void;
  /** the avatar plays the audio itself, lip-synced; resolves when done or stopped */
  speakTimed(speech: TimedSpeech, opts: SpeakOptions): Promise<void>;
  /** barge-in: stop at once */
  stop(): void;
  /** the greeting wave (once, when the 3D avatar takes over) */
  wave(): void;
  /** the answer to a signed question, "signed" by the 3D avatar (a demo: standard hand shapes); resolves when
   * done or stopped, at once for the orb */
  sign(text: string): Promise<void>;
  /** show another character (the voice panel's "Figur") */
  show(id: string): Promise<void>;
}

/** What the avatar needs besides the audio. `behaviour`: the answer's label (ANSWER, EMERGENCY, ...); the 3D
 * avatar picks its hand beats and the nod afterwards from it. `later`: a second gesture in the middle of a long
 * answer. */
export interface SpeakOptions {
  style: ResponseStyle;
  text: string;
  lang: string;
  behaviour?: string;
  later?: string;
}
