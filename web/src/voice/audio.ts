/** One AudioContext for the page (created on the first user gesture: browsers block audio before one), a
 * loudness meter used to animate the avatar while the user or the bot speaks, and the two short tones that mark
 * the start and the end of a recording (UI only: no asset, no service). */

let ctx: AudioContext | null = null;

export function audioContext(): AudioContext {
  ctx ??= new AudioContext();
  return ctx;
}

/** Call from a click or key handler: lets later playback start without another gesture. */
export function unlockAudio(): void {
  void audioContext().resume().catch(() => {});
}

export interface LevelMeter {
  /** loudness now, about 0..1 */
  level(): number;
  dispose(): void;
}

export function levelMeter(source: AudioNode): LevelMeter {
  const analyser = source.context.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);
  const data = new Float32Array(analyser.fftSize);
  return {
    level() {
      analyser.getFloatTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += v * v;
      return Math.min(1, Math.sqrt(sum / data.length) * 4);
    },
    dispose() {
      try {
        source.disconnect(analyser);
      } catch {
        /* already disconnected */
      }
    },
  };
}

export const silent: () => number = () => 0;

/** A short, soft tone: "start" rises (the microphone is open), "end" falls (it is closed). A customer who is not
 * looking at the screen knows when the mic listens. The caller leaves it out when the sound is off. */
export function tone(kind: "start" | "end"): void {
  try {
    const ac = audioContext();
    const now = ac.currentTime;
    const osc = ac.createOscillator();
    const gain = ac.createGain();
    const [from, to] = kind === "start" ? [660, 880] : [880, 520];
    osc.type = "sine";
    osc.frequency.setValueAtTime(from, now);
    osc.frequency.linearRampToValueAtTime(to, now + 0.09);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(0.12, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
    osc.connect(gain).connect(ac.destination);
    osc.start(now);
    osc.stop(now + 0.13);
  } catch {
    /* no Web Audio: no tone, the screen still says it */
  }
}
