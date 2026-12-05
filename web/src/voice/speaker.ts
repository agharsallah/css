/** Speaks an answer: the text is already on screen, the audio is a second call (/v1/speech).
 * The 3D avatar gets PCM + word timings (lip sync); the voice orb gets the mp3 stream, which starts sooner.
 * One voice at a time: a new call stops the last. The answer's `style` goes to /v1/speech unchanged (also on a
 * replay), so the voice follows the answer: an emergency is spoken seriously, an explanation warmly. */

import type { OrchestratorClient } from "../api/client";
import type { ResponseStyle, SpeechRequest, TurnResult } from "../api/types";
import type { AvatarView } from "../avatar/types";
import type { Player } from "./playback";

/** What to say. Typed and signed turns come back without `speech_text` (answer-engine skips the spoken
 * rendering for them): then the screen text is read, without its citation markers and links. */
export function speechTextOf(result: TurnResult): string {
  if (result.speech_text.trim()) return result.speech_text;
  return result.display_text
    .replace(/\s*\[\d+(?:\s*,\s*\d+)*\]/g, "")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[*_#`>]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Above this many spoken words the avatar gets a second gesture halfway through (`style.later`). */
export const LONG_ANSWER_WORDS = 40;
export const LATER_GESTURE = "side";

export const wordCount = (text: string): number => text.split(/\s+/).filter(Boolean).length;

/** The moment the voice is audible: which locale really speaks, and the word timings when the voice has them. */
export interface SpeechStart {
  /** X-TTS-Locale-Spoken (stream) or `locale` (timed): catches a tts-api fallback */
  locale: string;
  text: string;
  words: string[] | null;
  wtimes: number[] | null;
  wdurations: number[] | null;
}

export interface SayOptions {
  /** the figure's voice ("Figur": Frau / Mann); left out with one character or the orb (= any) */
  gender?: "female" | "male";
  onStart?: (start: SpeechStart) => void;
}

export class Speaker {
  constructor(
    private readonly api: OrchestratorClient,
    private readonly player: Player,
    private readonly avatar: AvatarView,
  ) {}

  /** Resolves with the locale that spoke when the answer has been spoken (or stopped); throws
   * ApiFailure(tts_unavailable) when tts-api fails. */
  async say(result: TurnResult, signal: AbortSignal, opts: SayOptions = {}): Promise<string | null> {
    const text = speechTextOf(result);
    if (!text) return null;
    const style: ResponseStyle = result.style;
    const request: SpeechRequest = { text, locale: result.speech_locale_used, style, trace_id: result.trace_id,
                                     session_id: result.session_id, ...(opts.gender ? { gender: opts.gender } : {}) };
    this.stop();  // one voice at a time
    if (this.avatar.lipSync) {
      const speech = await this.api.speechTimed(request, signal);
      if (signal.aborted) return null;
      opts.onStart?.({ locale: speech.locale || result.speech_locale_used, text, words: speech.words,
                       wtimes: speech.wtimes, wdurations: speech.wdurations });
      // behaviour = the label (DISCLOSE, REDIRECT, ...): the avatar's beats and nod are keyed on labels
      await this.avatar.speakTimed(speech, {
        style, text, lang: result.language, behaviour: result.label,
        later: wordCount(text) > LONG_ANSWER_WORDS ? LATER_GESTURE : undefined,
      });
      return speech.locale || result.speech_locale_used;
    }
    const res = await this.api.speechStream(request, signal);
    if (signal.aborted) return null;
    const locale = res.headers.get("X-TTS-Locale-Spoken") || result.speech_locale_used;
    this.avatar.speaking(this.player.level, style);
    try {
      await this.player.playStream(res, signal, () =>
        opts.onStart?.({ locale, text, words: null, wtimes: null, wdurations: null }));
    } finally {
      if (!signal.aborted) this.avatar.idle();
    }
    return locale;
  }

  stop(): void {
    this.player.stop();
    this.avatar.stop();
  }
}
