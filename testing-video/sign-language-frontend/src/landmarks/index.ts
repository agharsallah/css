import { MediaPipeTracker } from "./mediapipe";
import type { LandmarkTracker } from "./tracker";

export type { LandmarkTracker } from "./tracker";

/** The tracker the app uses. Swap the implementation here. */
export function createTracker(): LandmarkTracker {
  return new MediaPipeTracker();
}
