/** The avatar on Hören. By default the 2D avatar (avatar/2d: SVG drawn and animated in code, about 30 KB, no model
 * file, no WebGL): Lea, Chloé or Luca. The 3D avatar (three.js + TalkingHead + .glb files, several MB) is loaded
 * only when asked for (`?avatar=3d`), when a model file exists and WebGL works; if it fails, the voice orb stays. The app talks to `AvatarHost` and does not care which one is
 * shown. The answer's body language comes unchanged from `TurnResult.style` (config/responses.yaml) and its
 * label (`behaviour`): mood, gesture, beats and nod always agree with the sheet's tone. */

import { CHARACTERS2D, CHARACTER_IDS, createAvatar2d, pcmToAudioBuffer as pcm2d } from "css-avatar/2d/avatar2d.js";
import { animations, characters, findAnimations, findCharacters, webglAvailable } from "css-avatar/web/characters.js";

import type { ResponseStyle, TimedSpeech } from "../api/types";
import { audioContext } from "../voice/audio";
import { VoiceOrb } from "./orb";
import type { AvatarView, CharacterInfo, SpeakOptions } from "./types";

const serious = (style: ResponseStyle) => style.tts.tone === "serious";

class OrbView implements AvatarView {
  readonly kind = "orb" as const;
  readonly lipSync = false;
  readonly characters: readonly CharacterInfo[] = [];
  readonly character = null;
  constructor(readonly orb: VoiceOrb) {}
  greeting() { return null; }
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

/** The 2D characters as the app lists them. */
export const characters2d: readonly CharacterInfo[] = CHARACTER_IDS.map((id) => {
  const c = CHARACTERS2D[id]!;
  return { id, name: c.name, gender: c.gender };
});

/** The 2D avatar (avatar/2d/avatar2d.js): it plays timed speech itself, lip-synced. */
function make2d(el: HTMLElement, character: string | null): AvatarView {
  const avatar = createAvatar2d(el, {
    character: character && CHARACTER_IDS.includes(character) ? character : CHARACTER_IDS[0],
    audioCtx: audioContext(),
  });
  // the answer's tone and label set the face (avatar2d.js emotionFor): EMERGENCY concerned, SCOPE_HANDOVER apologetic, REFUSE serious, ...
  const style2d = ({ style, behaviour, later }: SpeakOptions) => ({
    mood: style.avatar.mood, gesture: style.avatar.gesture, tone: style.tts.tone, serious: serious(style), behaviour,
    ...(later ? { later } : {}),
  });
  return {
    kind: "2d",
    lipSync: true,
    characters: characters2d,
    get character() { return avatar.character; },
    greeting: (lang: string) => CHARACTERS2D[avatar.character]?.greetings[lang] ?? null,
    listen: (level) => avatar.listen(level),
    think: () => avatar.think(),
    idle: () => avatar.idle(),
    speaking: (level, style) => avatar.speaking(level, { mood: style.avatar.mood, gesture: style.avatar.gesture,
                                                         tone: style.tts.tone, serious: serious(style) }),
    speakTimed: (speech, opts) => avatar.speak({
      audio: pcm2d(audioContext(), speech.audio_b64, speech.sample_rate),
      words: speech.words, wtimes: speech.wtimes, wdurations: speech.wdurations, wchars: speech.wchars ?? null,
      text: opts.text, style: style2d(opts),
    }),
    stop: () => avatar.stop(),
    wave: () => avatar.wave(),
    sign: async () => { /* no hands for signing in 2D */ },
    show: (id: string) => avatar.show(id),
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
    characters: ids.map((id) => ({ id, name: chars[id]!.label, gender: chars[id]!.body === "M" ? "male" : "female" })),
    get character() { return avatar.character; },
    greeting: (lang: string) => (lang === "de" ? chars[avatar.character ?? ids[0]!]?.greeting ?? null : null),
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

export class AvatarHost implements AvatarView {
  readonly root: HTMLElement;
  private view: AvatarView;
  private readonly orb = new VoiceOrb();

  constructor(root: HTMLElement) {
    this.root = root;
    this.root.append(this.orb.root);
    this.view = new OrbView(this.orb);
  }

  /** Show the 2D avatar (at once: no file to fetch); it waves once. */
  use2d(character: string | null = null): "2d" {
    const box = document.createElement("div");
    box.className = "avatar-2d";
    this.root.prepend(box);
    const view = make2d(box, character);
    this.view.stop();
    this.view = view;
    this.orb.root.hidden = true;
    window.setTimeout(() => view.wave(), 400);
    return "2d";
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
      view.wave();
      return "3d";
    } catch (e) {
      console.warn("3D avatar not available, the voice orb stays", e);
      box.remove();
      return "orb";
    }
  }

  get kind() { return this.view.kind; }
  get lipSync() { return this.view.lipSync; }
  get characters() { return this.view.characters; }
  get character() { return this.view.character; }
  greeting(lang: string) { return this.view.greeting(lang); }
  listen(level: () => number) { this.view.listen(level); }
  think() { this.view.think(); }
  idle() { this.view.idle(); }
  speaking(level: () => number, style: ResponseStyle) { this.view.speaking(level, style); }
  speakTimed(speech: TimedSpeech, opts: SpeakOptions) {
    return this.view.speakTimed(speech, opts);
  }
  stop() { this.view.stop(); }
  wave() { this.view.wave(); }
  sign(text: string) { return this.view.sign(text); }
  show(id: string) { return this.view.show(id); }
}
