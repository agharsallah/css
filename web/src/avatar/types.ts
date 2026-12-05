import type { ResponseStyle, TimedSpeech } from "../api/types";

export type AvatarMode = "idle" | "listen" | "think" | "speak";

/** What the app asks of an avatar, whichever is shown (3D or the voice orb). */
export interface AvatarView {
  readonly kind: "3d" | "orb";
  /** true: it speaks 16-bit PCM with word timings itself (lip sync); false: the app plays a stream */
  readonly lipSync: boolean;
  listen(level: () => number): void;
  think(): void;
  idle(): void;
  /** the app plays the audio; the avatar shows it is speaking (orb: pulses with `level`) */
  speaking(level: () => number, style: ResponseStyle): void;
  /** the avatar plays the audio itself, lip-synced; resolves when done or stopped */
  speakTimed(speech: TimedSpeech, opts: { style: ResponseStyle; text: string; lang: string }): Promise<void>;
  /** barge-in: stop at once */
  stop(): void;
}
