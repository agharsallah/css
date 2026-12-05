/** Speaks an answer: the text is already on screen, the audio is a second call (/v1/speech).
 * The 3D avatar gets PCM + word timings (lip sync); the voice orb gets the mp3 stream, which starts sooner. */

import type { OrchestratorClient } from "../api/client";
import type { ResponseStyle, TurnResult } from "../api/types";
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

export class Speaker {
  constructor(
    private readonly api: OrchestratorClient,
    private readonly player: Player,
    private readonly avatar: AvatarView,
  ) {}

  /** Resolves when the answer has been spoken (or stopped); throws ApiFailure(tts_unavailable) when tts-api fails. */
  async say(result: TurnResult, signal: AbortSignal): Promise<void> {
    const text = speechTextOf(result);
    if (!text) return;
    const style: ResponseStyle = result.style;
    const request = { text, locale: result.speech_locale_used, style, trace_id: result.trace_id,
                      session_id: result.session_id };
    if (this.avatar.lipSync) {
      const speech = await this.api.speechTimed(request, signal);
      if (signal.aborted) return;
      await this.avatar.speakTimed(speech, { style, text, lang: result.language, behaviour: result.label });
      return;
    }
    const res = await this.api.speechStream(request, signal);
    if (signal.aborted) return;
    this.avatar.speaking(this.player.level, style);
    try {
      await this.player.playStream(res, signal);
    } finally {
      if (!signal.aborted) this.avatar.idle();
    }
  }

  stop(): void {
    this.player.stop();
    this.avatar.stop();
  }
}
