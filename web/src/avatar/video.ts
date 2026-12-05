/** The photoreal person ("Darstellung: Video", the default): filmed by a video model in advance
 * (LongCat-Video-Avatar, research/longcat-avatar). Two states, both moving:
 *   waiting   (listening, thinking, idle): its waiting loop `idle_<id>.mp4` (standing, breathing, blinking), when it
 *             exists; else its still, breathing gently (a slow CSS scale, no render needed)
 *   speaking  the talking loop `talk_<id>.mp4` (avatar/make_video_loops.py: forward, then backward), faded in over
 *             the waiting state under the voice of ANY answer: no render, no wait; the mouth is not word-accurate.
 * The voice is the same 16-bit PCM the 3D avatar gets (/v1/speech, timed), played here with WebAudio. */

import { exists } from "css-avatar/web/characters.js";

import { h } from "../ui/dom";

export interface VideoFiles {
  still: string;
  talk: string;
  /** the waiting loop, when it has been rendered (research/longcat-avatar, `idle`) */
  idle?: string;
}

/** { figure id: its files } for the figures whose still and talking loop exist (HEAD requests). */
export async function findVideos(ids: readonly string[], base = "/videos/"): Promise<Record<string, VideoFiles>> {
  const found: Record<string, VideoFiles> = {};
  await Promise.all(ids.map(async (id) => {
    const files: VideoFiles = { still: `${base}still_${id}.jpg`, talk: `${base}talk_${id}.mp4` };
    const idle = `${base}idle_${id}.mp4`;
    const [still, talk, hasIdle] = await Promise.all([exists(files.still), exists(files.talk), exists(idle)]);
    if (still && talk) found[id] = hasIdle ? { ...files, idle } : files;
  }));
  return found;
}

/** 16-bit little-endian mono PCM (base64) -> AudioBuffer */
export function pcmToAudioBuffer(ctx: AudioContext, b64: string, sampleRate: number): AudioBuffer {
  const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
  const pcm = new Int16Array(bytes.buffer, 0, bytes.length >> 1);
  const buf = ctx.createBuffer(1, Math.max(1, pcm.length), sampleRate);
  const out = buf.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) out[i] = pcm[i]! / 32768;
  return buf;
}

const mutedLoop = (cls: string): HTMLVideoElement => {
  const v = h("video", { class: cls, muted: true, playsinline: true, loop: true, preload: "auto", "aria-hidden": "true" });
  v.muted = true;  // the attribute alone does not mute in every browser: autoplay needs it muted
  return v;
};

export class VideoFigure {
  readonly root: HTMLElement;
  private readonly still = h("img", { class: "avatar-video__still", alt: "", draggable: "false" });
  private readonly idle = mutedLoop("avatar-video__idle");
  private readonly loop = mutedLoop("avatar-video__loop");
  private id: string | null = null;
  private source: AudioBufferSourceNode | null = null;
  private done: (() => void) | null = null;

  constructor(readonly files: Record<string, VideoFiles>) {
    this.root = h("div", { class: "avatar-video", hidden: true, "data-talking": "false", "data-waiting": "still",
                           "aria-hidden": "true" }, this.still, this.idle, this.loop);
  }

  has(id: string | null): boolean {
    return !!id && id in this.files;
  }

  /** Load this figure's still and loops (nothing if it has no files). */
  setFigure(id: string | null): void {
    if (!id || !this.has(id) || id === this.id) return;
    this.stop();
    this.id = id;
    const f = this.files[id]!;
    this.still.src = f.still;
    this.loop.src = f.talk;
    this.loop.load();
    this.root.dataset.waiting = f.idle ? "video" : "still";
    if (f.idle) {
      this.idle.src = f.idle;
      this.idle.load();
    } else {
      this.idle.removeAttribute("src");
    }
    this.syncIdle();
  }

  /** Shown or not ("Darstellung"); the waiting loop runs only while it is seen. */
  setVisible(on: boolean): void {
    this.root.hidden = !on;
    if (!on) this.stop();
    this.syncIdle();
  }

  private syncIdle(): void {
    const play = !this.root.hidden && this.root.dataset.waiting === "video";
    if (play) void this.idle.play().catch(() => { /* the still stays under it */ });
    else this.idle.pause();
  }

  /** Waiting: the talking loop fades out over the waiting loop (or the breathing still), then rewinds. */
  rest(): void {
    this.root.dataset.talking = "false";
    window.setTimeout(() => {
      if (this.root.dataset.talking === "true") return;
      this.loop.pause();
      this.loop.currentTime = 0;
    }, 300);
  }

  /** Speak `audio` with the talking loop over the waiting state; resolves when played or when stop() ended it. */
  speak(ctx: AudioContext, audio: AudioBuffer): Promise<void> {
    this.stop();
    return new Promise((resolve) => {
      const source = ctx.createBufferSource();
      source.buffer = audio;
      source.connect(ctx.destination);
      this.source = source;
      this.done = resolve;
      source.onended = () => { if (this.source === source) this.finish(); };
      this.loop.currentTime = 0;
      this.root.dataset.talking = "true";
      void this.loop.play().catch(() => { /* no video: the voice still plays over the waiting state */ });
      void ctx.resume().then(() => source.start());
    });
  }

  /** Barge-in: the voice and the talking loop stop at once. */
  stop(): void {
    const source = this.source;
    if (source) {
      this.source = null;
      try { source.stop(); } catch { /* not started yet */ }
      source.disconnect();
    }
    this.finish();
  }

  private finish(): void {
    this.source = null;
    this.rest();
    const done = this.done;
    this.done = null;
    done?.();
  }
}
