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
  /** Space under the picture for the active view's controls (e.g. the player's). */
  readonly slot = document.createElement("div");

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

  /** Show a player canvas over the camera picture (demo). pip: shrink it into the corner so the live camera
   * is visible too (practice: watch the sign and copy it). */
  showPlayer(canvas: HTMLCanvasElement, pip = false) {
    if (canvas.parentElement !== this.root) this.root.append(canvas);
    this.root.classList.add("has-player");
    this.root.classList.toggle("pip", pip);
  }

  hidePlayer() {
    this.root.querySelector(".player-canvas")?.remove();
    this.root.classList.remove("has-player", "pip");
  }

  subscribe(fn: FrameListener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private loop = () => {
    if (!this.running) return;
    if (this.video.currentTime !== this.lastVideoTime && this.video.readyState >= 2) {
      this.lastVideoTime = this.video.currentTime;
      const now = performance.now();
      const f = this.tracker.detect(this.video, now);
      drawOverlay(this.canvas, f, this.recording);
      for (const fn of this.listeners) fn(f, now);
    }
    requestAnimationFrame(this.loop);
  };
}
