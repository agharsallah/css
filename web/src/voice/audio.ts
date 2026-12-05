/** One AudioContext for the page (created on the first user gesture: browsers block audio before one), and a
 * loudness meter used to animate the avatar while the user or the bot speaks. */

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
