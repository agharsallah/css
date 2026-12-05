/** Plays the answer's audio as it arrives (MediaSource, so speech starts at the first chunk), or after download
 * where the browser cannot stream mp3. One voice at a time: a new stream stops the last. stop() ends it at once
 * (barge-in, mute, "Stopp"). level() drives the voice orb; onStart tells the screen that the voice is audible. */

import { audioContext, levelMeter, type LevelMeter } from "./audio";

const MP3 = "audio/mpeg";

export class Player {
  private audio: HTMLAudioElement | null = null;
  private meter: LevelMeter | null = null;
  private finish: (() => void) | null = null;

  level = (): number => this.meter?.level() ?? 0;

  get playing(): boolean {
    return this.audio !== null;
  }

  /** Play an audio stream (the /v1/speech response) to the end. Resolves when done or stopped. */
  async playStream(res: Response, signal: AbortSignal, onStart: () => void = () => {}): Promise<void> {
    this.stop();
    const audio = new Audio();
    this.audio = audio;
    const ended = new Promise<void>((resolve, reject) => {
      this.finish = resolve;
      audio.addEventListener("ended", () => resolve(), { once: true });
      audio.addEventListener("error", () => reject(new Error("audio playback failed")), { once: true });
    });
    audio.addEventListener("playing", () => onStart(), { once: true });
    signal.addEventListener("abort", () => this.stop(), { once: true });
    const url = res.body && canStream() ? this.stream(audio, res.body, signal) : URL.createObjectURL(await res.blob());
    if (signal.aborted || this.audio !== audio) {
      URL.revokeObjectURL(url);
      return;
    }
    audio.src = url;
    this.connect(audio);
    try {
      await audio.play();
      await ended;
    } finally {
      URL.revokeObjectURL(url);
      if (this.audio === audio) this.release();
    }
  }

  stop(): void {
    if (!this.audio) return;
    this.audio.pause();
    this.audio.removeAttribute("src");
    this.release();
  }

  private release(): void {
    this.meter?.dispose();
    this.meter = null;
    this.audio = null;
    const finish = this.finish;
    this.finish = null;
    finish?.();
  }

  private connect(audio: HTMLAudioElement): void {
    try {
      const ctx = audioContext();
      const source = ctx.createMediaElementSource(audio);
      source.connect(ctx.destination);
      this.meter = levelMeter(source);
    } catch {
      this.meter = null;  // no Web Audio: it still plays, the orb just does not pulse
    }
  }

  /** A MediaSource URL fed chunk by chunk from the response body. */
  private stream(audio: HTMLAudioElement, body: ReadableStream<Uint8Array>, signal: AbortSignal): string {
    const source = new MediaSource();
    source.addEventListener("sourceopen", async () => {
      const buffer = source.addSourceBuffer(MP3);
      const reader = body.getReader();
      const appended = () => new Promise<void>((r) => buffer.addEventListener("updateend", () => r(), { once: true }));
      try {
        for (;;) {
          const { value, done } = await reader.read();
          if (done || signal.aborted || this.audio !== audio) break;
          buffer.appendBuffer(value as Uint8Array<ArrayBuffer>);
          await appended();
        }
        if (source.readyState === "open") source.endOfStream();
      } catch {
        if (source.readyState === "open") source.endOfStream("network");
      } finally {
        void reader.cancel().catch(() => {});
      }
    }, { once: true });
    return URL.createObjectURL(source);
  }
}

function canStream(): boolean {
  return typeof MediaSource !== "undefined" && MediaSource.isTypeSupported(MP3);
}
