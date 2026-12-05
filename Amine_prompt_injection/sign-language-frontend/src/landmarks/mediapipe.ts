/** MediaPipe Pose + Hand landmarkers, running in the browser (WebAssembly, GPU when available). */

import { FilesetResolver, HandLandmarker, PoseLandmarker, type NormalizedLandmark } from "@mediapipe/tasks-vision";

import type { Frame, Point } from "../types";
import type { LandmarkTracker } from "./tracker";

const HAND_MODEL =
  import.meta.env.VITE_HAND_MODEL_URL ||
  "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task";
const POSE_MODEL =
  import.meta.env.VITE_POSE_MODEL_URL ||
  "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task";
const WASM =
  import.meta.env.VITE_MEDIAPIPE_WASM_URL ||
  `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${__MEDIAPIPE_VERSION__}/wasm`;

const L_WRIST = 15;
const R_WRIST = 16;

const round = (v: number) => Math.round(v * 10000) / 10000;
const toPoints = (lms: NormalizedLandmark[], withVisibility = false): Point[] =>
  lms.map((p) => (withVisibility ? [round(p.x), round(p.y), round(p.z), round(p.visibility ?? 0)] : [round(p.x), round(p.y), round(p.z)]));

const dist2 = (a: NormalizedLandmark, b: NormalizedLandmark) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2;

export class MediaPipeTracker implements LandmarkTracker {
  readonly name = "mediapipe";
  private hands?: HandLandmarker;
  private pose?: PoseLandmarker;
  private lastTs = -1;

  async init(): Promise<void> {
    const fileset = await FilesetResolver.forVisionTasks(WASM);
    const make = async <T>(create: (delegate: "GPU" | "CPU") => Promise<T>): Promise<T> => {
      try {
        return await create("GPU");
      } catch {
        return await create("CPU");
      }
    };
    [this.hands, this.pose] = await Promise.all([
      make((delegate) =>
        HandLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: HAND_MODEL, delegate },
          runningMode: "VIDEO",
          numHands: 2,
          minHandDetectionConfidence: 0.5,
          minTrackingConfidence: 0.5,
        }),
      ),
      make((delegate) =>
        PoseLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: POSE_MODEL, delegate },
          runningMode: "VIDEO",
          numPoses: 1,
        }),
      ),
    ]);
  }

  detect(video: HTMLVideoElement, nowMs: number): Omit<Frame, "t"> {
    if (!this.hands || !this.pose) throw new Error("tracker not initialised");
    const ts = nowMs <= this.lastTs ? this.lastTs + 1 : nowMs; // MediaPipe needs increasing timestamps
    this.lastTs = ts;
    const poseRes = this.pose.detectForVideo(video, ts);
    const handRes = this.hands.detectForVideo(video, ts);
    const pose = poseRes.landmarks[0];

    const out: Omit<Frame, "t"> = { pose: pose ? toPoints(pose, true) : null, left_hand: null, right_hand: null };
    const hands = handRes.landmarks;
    if (!hands.length) return out;

    // Assign each hand to the signer's side. Best: nearest pose wrist. Fallback: MediaPipe's handedness label
    // (it names the subject's hand when the image is not mirrored; we send the camera image unmirrored).
    if (pose) {
      const sides: ("left_hand" | "right_hand")[] = [];
      const cost = hands.map((h) => [dist2(h[0], pose[L_WRIST]), dist2(h[0], pose[R_WRIST])]);
      if (hands.length === 1) {
        sides.push(cost[0][0] < cost[0][1] ? "left_hand" : "right_hand");
      } else {
        const keep = cost[0][0] + cost[1][1] <= cost[0][1] + cost[1][0];
        sides.push(keep ? "left_hand" : "right_hand", keep ? "right_hand" : "left_hand");
      }
      hands.slice(0, 2).forEach((h, i) => (out[sides[i]] = toPoints(h)));
    } else {
      hands.forEach((h, i) => {
        const label = handRes.handedness[i]?.[0]?.categoryName;
        const side = label === "Left" ? "left_hand" : "right_hand";
        if (!out[side]) out[side] = toPoints(h);
      });
    }
    return out;
  }

  close(): void {
    this.hands?.close();
    this.pose?.close();
  }
}
