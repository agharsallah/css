import type { ResponseStyle, TimedSpeech } from "../api/types";

export type AvatarMode = "idle" | "listen" | "think" | "speak";

/** A character as the voice panel and the TTS voice need it. */
export interface CharacterInfo {
  id: string;
  name: string;
  gender: "female" | "male";
}

/** What the app asks of an avatar, whichever is shown (2D, 3D or the voice orb). */
export interface AvatarView {
  readonly kind: "2d" | "3d" | "orb";
  /** true: it speaks 16-bit PCM with word timings itself (lip sync); false: the app plays a stream */
  readonly lipSync: boolean;
  /** the characters that can be shown (2D: lea, chloe, luca; 3D: those whose model files exist); empty for the orb */
  readonly characters: readonly CharacterInfo[];
  /** the character shown, or null (the orb) */
  readonly character: string | null;
  /** the shown character's greeting in this UI language, or null (then the app's `welcome`) */
  greeting(lang: string): string | null;
  listen(level: () => number): void;
  think(): void;
  idle(): void;
  /** the app plays the audio; the avatar shows it is speaking (orb: pulses with `level`) */
  speaking(level: () => number, style: ResponseStyle): void;
  /** the avatar plays the audio itself, lip-synced; resolves when done or stopped */
  speakTimed(speech: TimedSpeech, opts: SpeakOptions): Promise<void>;
  /** barge-in: stop at once */
  stop(): void;
  /** the greeting wave (once, when the avatar appears) */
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
