/** Collects landmark frames into a clip. With auto: starts when hands appear, stops when they have been down
 * (out of view) for stopAfterMs. Without auto: the caller starts and stops it. */

import type { Frame } from "./types";

export interface RecorderOptions {
  auto: boolean;
  stopAfterMs: number; // auto: hands down this long ends the clip
  maxMs: number; // hard limit for one clip
  preRollFrames: number; // auto: frames kept from before the hands appeared
}

export type RecorderState = "idle" | "armed" | "recording";

const hasHands = (f: Omit<Frame, "t">) => Boolean(f.left_hand || f.right_hand);

export class Recorder {
  state: RecorderState = "idle";
  private frames: Frame[] = [];
  private preRoll: { at: number; f: Omit<Frame, "t"> }[] = [];
  private startedAt = 0;
  private lastHandsAt = 0;

  constructor(
    private opts: RecorderOptions,
    private onDone: (frames: Frame[]) => void,
    private onState: (s: RecorderState) => void = () => {},
  ) {}

  configure(opts: Partial<RecorderOptions>) {
    this.opts = { ...this.opts, ...opts };
  }

  /** Manual mode: start now. Auto mode: wait for hands. */
  start() {
    this.frames = [];
    this.preRoll = [];
    if (this.opts.auto) this.set("armed");
    else this.begin(performance.now());
  }

  /** Stop and deliver the clip (if anything was recorded). */
  stop() {
    const frames = this.frames;
    const wasRecording = this.state === "recording";
    this.frames = [];
    this.set("idle");
    if (wasRecording && frames.length) this.onDone(frames);
  }

  cancel() {
    this.frames = [];
    this.set("idle");
  }

  push(f: Omit<Frame, "t">, now: number) {
    if (this.state === "idle") return;
    if (this.state === "armed") {
      this.preRoll.push({ at: now, f });
      if (this.preRoll.length > this.opts.preRollFrames) this.preRoll.shift();
      if (!hasHands(f)) return;
      const first = this.preRoll[0]?.at ?? now;
      this.begin(first);
      for (const p of this.preRoll) this.frames.push({ t: Math.round(p.at - first), ...p.f });
      this.preRoll = [];
      this.lastHandsAt = now;
      return;
    }
    this.frames.push({ t: Math.round(now - this.startedAt), ...f });
    if (hasHands(f)) this.lastHandsAt = now;
    const tooLong = now - this.startedAt > this.opts.maxMs;
    const handsDown = this.opts.auto && now - this.lastHandsAt > this.opts.stopAfterMs;
    if (tooLong || handsDown) this.stop();
  }

  private begin(at: number) {
    this.startedAt = at;
    this.lastHandsAt = at;
    this.set("recording");
  }

  private set(s: RecorderState) {
    this.state = s;
    this.onState(s);
  }
}
