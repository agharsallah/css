/** The avatar on Hören. The voice orb shows at once (first paint stays fast); the 3D avatar (three.js +
 * TalkingHead, a big chunk) is loaded only when a model file exists and WebGL works, then takes over with one
 * greeting wave. If it fails to load, the orb stays. The app talks to `AvatarHost` and does not care which one is
 * shown. The answer's body language comes unchanged from `TurnResult.style` (config/responses.yaml) and its
 * label (`behaviour`): mood, gesture, beats and nod always agree with the sheet's tone. */

import { animations, characters, findAnimations, findCharacters, webglAvailable } from "css-avatar/web/characters.js";

import "./video.css";

import type { ResponseStyle, TimedSpeech } from "../api/types";
import type { Display } from "../ui/settings";
import { audioContext } from "../voice/audio";
import { VoiceOrb } from "./orb";
import type { AvatarView, SpeakOptions } from "./types";
import { findVideos, pcmToAudioBuffer, VideoFigure } from "./video";

const serious = (style: ResponseStyle) => style.tts.tone === "serious";

class OrbView implements AvatarView {
  readonly kind = "orb" as const;
  readonly lipSync = false;
  readonly characters: readonly string[] = [];
  readonly character = null;
  constructor(readonly orb: VoiceOrb) {}
  listen(level: () => number) { this.orb.set("listen", { level }); }
  think() { this.orb.set("think"); }
  idle() { this.orb.set("idle"); }
  speaking(level: () => number, style: ResponseStyle) { this.orb.set("speak", { level, serious: serious(style) }); }
  async speakTimed(): Promise<void> { /* the orb never asks for timed speech (lipSync is false) */ }
  stop() { this.orb.set("idle"); }
  wave() { /* the orb has no arms */ }
  async sign(): Promise<void> { /* nor hands */ }
  async show(): Promise<void> { /* one orb */ }
}

/** The avatar style TalkingHead gets for one answer (avatar/web/avatar.d.ts `AvatarStyle`). The closing face of a
 * serious answer (EMERGENCY, REFUSE) is neutral, never a smile. */
export function avatarStyle({ style, behaviour, later }: SpeakOptions): Record<string, unknown> {
  return {
    mood: style.avatar.mood, gesture: style.avatar.gesture, serious: serious(style),
    after: serious(style) ? "😐" : "🙂", behaviour, ...(later ? { later } : {}),
  };
}

/** The 3D avatar (avatar/web/avatar.js), loaded on demand. */
async function load3d(el: HTMLElement, character: string | null, onProgress: (p: number) => void): Promise<AvatarView | null> {
  if (!webglAvailable()) return null;
  const chars = characters("/avatars/");
  // the model files and the breathing idle of the body language (motion.js), checked together (HEAD requests)
  const [found, anims] = await Promise.all([findCharacters(chars), findAnimations(animations("/animations/"))]);
  const ids = Object.keys(chars).filter((id) => id in found);
  if (!ids.length) return null;
  const mod = await import("css-avatar/web/avatar.js");
  const avatar = await mod.createAvatar(el, {
    audioCtx: audioContext(),
    characters: found,
    bodies: Object.fromEntries(Object.entries(chars).map(([id, c]) => [id, c.body])),
    character: character && ids.includes(character) ? character : ids[0],
    animations: anims,
    fx: true,           // its own studio lights and film rendering, on the flat dark ground
    lipsync: "letters",  // Audio2Face is baked offline: too slow for a live answer
    onProgress,
  });
  return {
    kind: "3d",
    lipSync: true,
    characters: ids,
    get character() { return avatar.character; },
    listen: () => avatar.listen(),
    think: () => avatar.think(),
    idle: () => {},
    speaking: () => {},
    stop: () => avatar.stop(),
    wave: () => avatar.wave(),
    // an avatar module without sign() (an older one, a test stand-in) just stays idle
    sign: (text: string) => (typeof avatar.sign === "function" ? avatar.sign({ text }) : Promise.resolve()),
    show: (id: string) => avatar.show(id),
    speakTimed: (speech: TimedSpeech, opts: SpeakOptions) => avatar.speak({
      audio: mod.pcmToAudioBuffer(audioContext(), speech.audio_b64, speech.sample_rate),
      words: speech.words, wtimes: speech.wtimes, wdurations: speech.wdurations, wchars: speech.wchars ?? null,
      text: opts.text, lang: opts.lang,
      style: avatarStyle(opts),
    }),
  };
}

/** The figure on Hören: the orb, then the 3D avatar. With "Darstellung: Video" (the default, for the characters
 * that have its files) the photoreal person (video.ts) is seen instead: waiting (its waiting loop, or its breathing
 * still) and speaking every answer (a talking loop under the voice). The 3D avatar stays loaded under it: it signs the
 * answers to signed questions (shown for that, then the person is back), and it is the fallback. */
export class AvatarHost implements AvatarView {
  readonly root: HTMLElement;
  private view: AvatarView;
  private readonly orb = new VoiceOrb();
  private video: VideoFigure | null = null;
  private display: Display = "3d";

  constructor(root: HTMLElement) {
    this.root = root;
    this.root.append(this.orb.root);
    this.view = new OrbView(this.orb);
  }

  /** Try the 3D avatar in the background; the orb stays if there is no model, no WebGL, or it fails. When it takes
   * over it waves once. */
  async upgrade(character: string | null = null, onProgress: (percent: number) => void = () => {}): Promise<"3d" | "orb"> {
    // laid out under the orb while it loads (TalkingHead measures its element), shown when ready
    const box = document.createElement("div");
    box.className = "avatar-3d";
    this.root.prepend(box);
    try {
      const view = await load3d(box, character, onProgress);
      if (!view) {
        box.remove();
        return "orb";
      }
      this.view.stop();
      this.view = view;
      this.orb.root.hidden = true;
      await this.findVideo(view);
      view.wave();
      return "3d";
    } catch (e) {
      console.warn("3D avatar not available, the voice orb stays", e);
      box.remove();
      return "orb";
    }
  }

  /** The photoreal figures' files, if any exist (only with the 3D avatar: the pane is laid out for a figure). */
  private async findVideo(view: AvatarView): Promise<void> {
    try {
      const files = await findVideos(view.characters);
      if (!Object.keys(files).length) return;
      this.video = new VideoFigure(files);
      this.root.append(this.video.root);
      this.video.setFigure(view.character);
      this.applyDisplay();
    } catch (e) {
      console.warn("photoreal figure not available", e);
    }
  }

  /** The characters that have a photoreal figure ("Darstellung" is offered for them). */
  get videoFigures(): readonly string[] {
    return this.video ? Object.keys(this.video.files) : [];
  }

  /** "Darstellung": the 3D avatar or the photoreal video (when the shown character has one). */
  setDisplay(display: Display): void {
    this.display = display;
    this.applyDisplay();
  }

  private get videoOn(): boolean {
    return this.display === "video" && !!this.video?.has(this.view.character);
  }

  private applyDisplay(): void {
    const on = this.videoOn;
    this.root.dataset.display = on ? "video" : "3d";
    this.video?.setVisible(on);
  }

  get kind() { return this.view.kind; }
  get lipSync() { return this.view.lipSync; }
  get characters() { return this.view.characters; }
  get character() { return this.view.character; }
  listen(level: () => number) { this.video?.rest(); this.view.listen(level); }
  think() { this.video?.rest(); this.view.think(); }
  idle() { this.video?.rest(); this.view.idle(); }
  speaking(level: () => number, style: ResponseStyle) { this.view.speaking(level, style); }
  speakTimed(speech: TimedSpeech, opts: SpeakOptions) {
    if (this.video && this.videoOn) {
      this.view.stop();
      const ctx = audioContext();
      return this.video.speak(ctx, pcmToAudioBuffer(ctx, speech.audio_b64, speech.sample_rate));
    }
    return this.view.speakTimed(speech, opts);
  }
  stop() { this.video?.stop(); this.view.stop(); }
  wave() { this.view.wave(); }
  /** The photoreal person has no signing: the 3D avatar signs the answer, then the person is back. */
  sign(text: string) {
    if (!this.videoOn) return this.view.sign(text);
    this.root.dataset.display = "3d";
    this.video?.setVisible(false);
    return this.view.sign(text).finally(() => this.applyDisplay());
  }
  async show(id: string) {
    this.video?.stop();
    await this.view.show(id);
    this.video?.setFigure(id);
    this.applyDisplay();
  }
}
