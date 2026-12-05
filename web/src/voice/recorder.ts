/** The microphone: MediaRecorder in the browser's own format (webm/opus in Chrome and Firefox, mp4/aac in
 * Safari; the orchestrator relays it as it is). The microphone is open only while recording. Speech-in accepts
 * 0.3 to 60 s: the limits are in the controller (MIN_RECORDING_MS, MAX_RECORDING_MS). */

import { audioContext, levelMeter, type LevelMeter } from "./audio";

const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

export interface Recording {
  blob: Blob;
  durationMs: number;
}

export class MicError extends Error {
  constructor(readonly reason: "denied" | "unavailable") {
    super(reason);
  }
}

export class MicRecorder {
  private rec: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private meter: LevelMeter | null = null;
  private chunks: Blob[] = [];
  private startedAt = 0;
  private starting: Promise<void> | null = null;
  private cancelled = false;

  get active(): boolean {
    return this.starting !== null || this.rec !== null;
  }

  /** Loudness of the microphone now (0..1), for the avatar and the dock's level bar while it listens. */
  level = (): number => this.meter?.level() ?? 0;

  /** How long the recording has run (ms; 0 before the microphone is open). The dock shows it, the controller
   * stops at Speech-in's 60 s limit. */
  elapsedMs = (): number => (this.rec ? performance.now() - this.startedAt : 0);

  start(): Promise<void> {
    this.cancelled = false;
    this.starting = this.open().finally(() => (this.starting = null));
    return this.starting;
  }

  private async open(): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") throw new MicError("unavailable");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      throw new MicError(e instanceof DOMException && e.name === "NotAllowedError" ? "denied" : "unavailable");
    }
    if (this.cancelled) {  // released before the microphone was ready
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t));
    this.stream = stream;
    this.chunks = [];
    this.rec = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    this.rec.addEventListener("dataavailable", (e) => e.data.size && this.chunks.push(e.data));
    this.rec.start(250);
    this.startedAt = performance.now();
    this.meter = levelMeter(audioContext().createMediaStreamSource(stream));
  }

  /** Stop and return the recording (null if nothing was recorded). */
  async stop(): Promise<Recording | null> {
    if (this.starting) await this.starting.catch(() => {});
    const rec = this.rec;
    if (!rec) return null;
    const durationMs = performance.now() - this.startedAt;
    const done = new Promise<void>((resolve) => rec.addEventListener("stop", () => resolve(), { once: true }));
    rec.stop();
    await done;
    const blob = new Blob(this.chunks, { type: rec.mimeType || "audio/webm" });
    this.release();
    return blob.size ? { blob, durationMs } : null;
  }

  cancel(): void {
    this.cancelled = true;
    if (this.rec && this.rec.state !== "inactive") this.rec.stop();
    this.release();
  }

  private release(): void {
    this.meter?.dispose();
    this.meter = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.rec = null;
    this.chunks = [];
  }
}
