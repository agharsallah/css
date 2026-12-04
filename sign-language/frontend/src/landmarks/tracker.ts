/** Anything that turns a video frame into landmarks. MediaPipe is one implementation (mediapipe.ts); a different
 * tracker (another model, a native app bridge) only has to return the same Frame shape. */

import type { Frame } from "../types";

export interface LandmarkTracker {
  readonly name: string;
  init(): Promise<void>;
  /** Landmarks of the current video frame. t = ms since the clip started (set by the caller). */
  detect(video: HTMLVideoElement, nowMs: number): Omit<Frame, "t">;
  close(): void;
}
