/** The photoreal person ("Darstellung: Video", the default): filmed by a video model in advance
 * (LongCat-Video-Avatar, research/longcat-avatar) and seen only while an answer is spoken: it fades in over the 3D
 * avatar, talks, and fades out again (between answers the 3D avatar listens). The talking loop
 * (avatar/make_video_loops.py: forward, then backward) plays under the voice of ANY answer, so it costs no render and
 * adds no wait; the mouth moves with speech, not word by word. The still (the loop's first frame) lies under it, so
 * the fade never shows an empty frame.
 *
 * The voice is the same 16-bit PCM the 3D avatar gets (/v1/speech, timed), played here with WebAudio. */

import { exists } from "css-avatar/web/characters.js";

import { h } from "../ui/dom";

export interface VideoFiles {
  still: string;
  talk: string;
}

/** { figure id: its still and loop } for the figures whose two files exist (HEAD requests). */
export async function findVideos(ids: readonly string[], base = "/videos/"): Promise<Record<string, VideoFiles>> {
  const found: Record<string, VideoFiles> = {};
  await Promise.all(ids.map(async (id) => {
    const files = { still: `${base}still_${id}.jpg`, talk: `${base}talk_${id}.mp4` };
    if ((await Promise.all([exists(files.still), exists(files.talk)])).every(Boolean)) found[id] = files;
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

export class VideoFigure {
  readonly root: HTMLElement;
  private readonly still = h("img", { class: "avatar-video__still", alt: "", draggable: "false" });
  private readonly loop = h("video", { class: "avatar-video__loop", muted: true, playsinline: true, loop: true,
                                       preload: "auto", "aria-hidden": "true" });
  private id: string | null = null;
  private source: AudioBufferSourceNode | null = null;
  private done: (() => void) | null = null;

  constructor(readonly files: Record<string, VideoFiles>) {
    this.loop.muted = true;  // the attribute alone does not mute in every browser: autoplay needs it muted
    this.root = h("div", { class: "avatar-video", "data-talking": "false", "aria-hidden": "true" },
                  this.still, this.loop);
  }

  has(id: string | null): boolean {
    return !!id && id in this.files;
  }

  /** Load this figure's still and loop (nothing if it has no files). */
  setFigure(id: string | null): void {
    if (!id || !this.has(id) || id === this.id) return;
    this.stop();
    this.id = id;
    this.still.src = this.files[id]!.still;
    this.loop.src = this.files[id]!.talk;
    this.loop.load();
  }

  /** Not talking: the person fades out (the 3D avatar is seen again), then the loop rewinds. */
  rest(): void {
    this.root.dataset.talking = "false";
    window.setTimeout(() => {
      if (this.root.dataset.talking === "true") return;
      this.loop.pause();
      this.loop.currentTime = 0;
    }, 300);
  }

  /** Speak `audio` with the talking loop under it; resolves when it has been played or stop() ended it. */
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
      void this.loop.play().catch(() => { /* no video: the voice still plays over the still */ });
      void ctx.resume().then(() => source.start());
    });
  }

  /** Barge-in: the voice and the loop stop at once. */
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
