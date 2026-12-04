/** The camera stage: front camera + landmark tracker + overlay, running every animation frame.
 * Views subscribe to landmark frames (e.g. a Recorder) without knowing about the camera. */

import { closeCamera, openFrontCamera } from "./camera";
import { createTracker, type LandmarkTracker } from "./landmarks";
import { drawOverlay } from "./overlay";
import type { Frame } from "./types";

export type FrameListener = (f: Omit<Frame, "t">, now: number) => void;

export class Stage {
  readonly root: HTMLElement;
  private video: HTMLVideoElement;
  private canvas: HTMLCanvasElement;
  private badge: HTMLElement;
  private tracker: LandmarkTracker = createTracker();
  private stream: MediaStream | null = null;
  private listeners = new Set<FrameListener>();
  private running = false;
  private lastVideoTime = -1;
  recording = false;
  private playing = false;

  constructor() {
    this.root = document.createElement("div");
    this.root.className = "stage";
    this.root.innerHTML = `
      <video class="stage-video" playsinline muted></video>
      <canvas class="stage-overlay"></canvas>
      <div class="stage-badge">Kamera aus</div>`;
    this.video = this.root.querySelector("video")!;
    this.canvas = this.root.querySelector("canvas")!;
    this.badge = this.root.querySelector(".stage-badge")!;
  }

  setBadge(text: string, tone: "idle" | "armed" | "rec" | "error" = "idle") {
    this.badge.textContent = text;
    this.badge.dataset.tone = tone;
  }

  async start(): Promise<void> {
    if (this.running) return;
    this.setBadge("Modelle laden …");
    await this.tracker.init();
    this.setBadge("Kamera starten …");
    this.stream = await openFrontCamera(this.video);
    this.canvas.width = this.video.videoWidth;
    this.canvas.height = this.video.videoHeight;
    this.running = true;
    this.setBadge("Bereit");
    requestAnimationFrame(this.loop);
  }

  stop() {
    this.running = false;
    closeCamera(this.stream);
    this.stream = null;
    this.setBadge("Kamera aus");
  }

  get isRunning() {
    return this.running;
  }

  /** Width / height of the camera image (sent with clips so the API does not stretch shapes). */
  get aspect(): number | undefined {
    return this.video.videoWidth && this.video.videoHeight ? this.video.videoWidth / this.video.videoHeight : undefined;
  }

  /** Replay a recorded clip as a skeleton on the stage (demo). Resolves when done. Live tracking pauses. */
  async play(frames: Frame[], aspect = 4 / 3, label = "Demo"): Promise<void> {
    this.playing = true;
    this.root.classList.add("replay");
    this.canvas.width = 960;
    this.canvas.height = Math.round(960 / aspect);
    const t0 = performance.now();
    try {
      for (const f of frames) {
        const wait = f.t - (performance.now() - t0);
        if (wait > 0) await new Promise((r) => setTimeout(r, wait));
        drawOverlay(this.canvas, f, Boolean(f.left_hand || f.right_hand));
        this.setBadge(`${label} · ${(f.t / 1000).toFixed(1)} s`, "rec");
      }
    } finally {
      this.playing = false;
      this.root.classList.remove("replay");
      if (this.running) {
        this.canvas.width = this.video.videoWidth;
        this.canvas.height = this.video.videoHeight;
      }
      this.setBadge(this.running ? "Bereit" : "Kamera aus");
    }
  }

  subscribe(fn: FrameListener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private loop = () => {
    if (!this.running) return;
    if (!this.playing && this.video.currentTime !== this.lastVideoTime && this.video.readyState >= 2) {
      this.lastVideoTime = this.video.currentTime;
      const now = performance.now();
      const f = this.tracker.detect(this.video, now);
      drawOverlay(this.canvas, f, this.recording);
      for (const fn of this.listeners) fn(f, now);
    }
    requestAnimationFrame(this.loop);
  };
}
