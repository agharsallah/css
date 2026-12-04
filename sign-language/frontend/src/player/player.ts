/** A sign player for learning and showing signs: smooth slow motion (frames are interpolated, so 0.25× is still
 * fluid), frame stepping, scrubbing, sign-by-sign navigation and looping one sign, mirror view, movement paths
 * and a zoomed hand shape. Renders landmark clips; no video involved. */

import { h } from "../dom";
import type { Frame, Point } from "../types";
import { describeSign, FINGER_NAMES, phaseAt, shapeName, type GuideStep } from "./describe";
import { drawScene, FINGER_COLORS, type SceneOptions } from "./render";

export interface Segment {
  gloss: string;
  text: string;
  start: number; // frame index
  end: number; // frame index, exclusive
  url?: string | null;
}

export interface PlayerClip {
  frames: Frame[];
  aspect: number;
  segments: Segment[];
}

type Part = "pose" | "left_hand" | "right_hand";
const PARTS: Part[] = ["pose", "left_hand", "right_hand"];
const SPEEDS = [0.25, 0.5, 0.75, 1];
const TRAIL_FRAMES = 14;
const SMOOTH_RADIUS = 2; // frames on each side

const MIN_HAND_RUN = 4; // a hand seen for fewer frames in a row is a tracking glitch, not a hand

/** Remove flickers: a hand that appears for only a few frames (often the other hand detected twice). */
export function dropFlicker(frames: Frame[], minRun = MIN_HAND_RUN): Frame[] {
  const out = frames.map((f) => ({ ...f }));
  for (const side of ["left_hand", "right_hand"] as const) {
    let i = 0;
    while (i < out.length) {
      if (!out[i][side]) {
        i++;
        continue;
      }
      let j = i;
      while (j < out.length && out[j][side]) j++;
      if (j - i < minRun) for (let k = i; k < j; k++) out[k][side] = null;
      i = j;
    }
  }
  return out;
}

/** Centered moving average per landmark, only over frames where that part was tracked (removes jitter). */
export function smooth(input: Frame[], radius = SMOOTH_RADIUS): Frame[] {
  const frames = dropFlicker(input);
  return frames.map((f, i) => {
    const out: Frame = { t: f.t };
    for (const part of PARTS) {
      const pts = f[part];
      if (!pts) continue;
      const window = frames.slice(Math.max(0, i - radius), i + radius + 1).map((g) => g[part]).filter(Boolean) as Point[][];
      out[part] = pts.map((p, k) => {
        const avg = [0, 1].map((d) => window.reduce((s, w) => s + w[k][d], 0) / window.length);
        return [avg[0], avg[1], ...p.slice(2)];
      });
    }
    return out;
  });
}

function lerpPoints(a: Point[] | null | undefined, b: Point[] | null | undefined, w: number): Point[] | null {
  if (a && b) return a.map((p, k) => p.map((v, d) => (d < 2 ? v * (1 - w) + b[k][d] * w : v)));
  return (w < 0.5 ? a : b) ?? a ?? b ?? null;
}

export interface PlayerToggles {
  mirror: boolean;
  trail: boolean;
  handZoom: boolean;
  smooth: boolean;
  loopSign: boolean;
}

export class SignPlayer {
  readonly canvas = h("canvas", { class: "player-canvas", "aria-label": "Gebärden-Animation" }) as HTMLCanvasElement;
  readonly controls: HTMLElement;
  onEnded: () => void = () => {};

  private raw: Frame[] = [];
  private smoothed: Frame[] = [];
  private segments: Segment[] = [];
  private aspect = 4 / 3;
  private shapes: { right: (string | undefined)[]; left: (string | undefined)[] } = { right: [], left: [] };
  private guideFor = -2; // sign index the guide shows
  private steps: GuideStep[] = [];
  /** Step-by-step description of the current sign, with key frames (part of `controls`). */
  readonly guide = h("div", { class: "sign-guide" });
  private t = 0; // clip time, ms
  private playing = false;
  private last = 0;
  private speed = 1;
  private loopRange: [number, number] | null = null; // ms
  private toggles: PlayerToggles = { mirror: true, trail: true, handZoom: true, smooth: true, loopSign: false };
  private ui!: { play: HTMLButtonElement; slider: HTMLInputElement; speeds: HTMLElement; signs: HTMLElement; time: HTMLElement };

  constructor() {
    this.controls = this.buildControls();
  }

  // --- public API ------------------------------------------------------------------------------------------
  load(clip: PlayerClip) {
    this.pause();
    this.raw = clip.frames;
    this.smoothed = smooth(clip.frames);
    this.segments = clip.segments;
    this.aspect = clip.aspect || 4 / 3;
    this.shapes = { right: shapeTrack(this.smoothed, "right_hand", this.aspect), left: shapeTrack(this.smoothed, "left_hand", this.aspect) };
    this.guideFor = -2;
    this.canvas.width = 1280;
    this.canvas.height = Math.round(1280 / (clip.aspect || 4 / 3));
    this.ui.slider.max = String(this.duration);
    this.loopRange = null;
    this.t = 0;
    this.renderSigns();
    this.draw();
  }

  get duration() {
    return this.raw.length ? this.raw[this.raw.length - 1].t : 0;
  }

  play() {
    if (!this.raw.length) return;
    if (this.t >= this.end()) this.t = this.start();
    this.playing = true;
    this.last = performance.now();
    this.ui.play.textContent = "⏸";
    this.ui.play.setAttribute("aria-label", "Pause");
    requestAnimationFrame(this.tick);
  }

  pause() {
    this.playing = false;
    if (this.ui) {
      this.ui.play.textContent = "▶";
      this.ui.play.setAttribute("aria-label", "Abspielen");
    }
  }

  setSpeed(s: number) {
    this.speed = s;
    this.ui.speeds.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(Number(b.dataset.speed) === s)));
    this.draw();
  }

  /** Jump to sign i (0-based). loop: repeat only this sign. */
  playSign(i: number, loop = this.toggles.loopSign, speed?: number) {
    const s = this.segments[i];
    if (!s) return;
    if (speed) this.setSpeed(speed);
    const pad = 6; // frames of lead-in / lead-out
    const a = this.raw[Math.max(0, s.start - pad)].t;
    const b = this.raw[Math.min(this.raw.length - 1, s.end + pad)].t;
    this.loopRange = loop ? [a, b] : null;
    this.t = a;
    this.play();
  }

  /** Handle a key press (call from the view's keydown handler). Returns true if handled. */
  key(e: KeyboardEvent): boolean {
    const k = e.key;
    if (k === " ") this.playing ? this.pause() : this.play();
    else if (k === "ArrowRight") this.step(1);
    else if (k === "ArrowLeft") this.step(-1);
    else if (k === "ArrowUp") this.setSpeed(SPEEDS[Math.min(SPEEDS.length - 1, SPEEDS.indexOf(this.speed) + 1)]);
    else if (k === "ArrowDown") this.setSpeed(SPEEDS[Math.max(0, SPEEDS.indexOf(this.speed) - 1)]);
    else if (k === "]") this.jumpSign(1);
    else if (k === "[") this.jumpSign(-1);
    else return false;
    return true;
  }

  // --- playback ----------------------------------------------------------------------------------------------
  private start() {
    return this.loopRange ? this.loopRange[0] : 0;
  }

  private end() {
    return this.loopRange ? this.loopRange[1] : this.duration;
  }

  private tick = (now: number) => {
    if (!this.playing) return;
    this.t += (now - this.last) * this.speed;
    this.last = now;
    if (this.t >= this.end()) {
      if (this.loopRange) {
        this.t = this.start();
      } else {
        this.t = this.duration;
        this.draw();
        this.pause();
        this.onEnded();
        return;
      }
    }
    this.draw();
    requestAnimationFrame(this.tick);
  };

  private step(dir: 1 | -1) {
    this.pause();
    const i = this.indexAt(this.t);
    const j = Math.max(0, Math.min(this.raw.length - 1, i + dir));
    this.t = this.raw[j].t;
    this.draw();
  }

  private jumpSign(dir: 1 | -1) {
    const cur = this.currentSign();
    let next: number;
    if (cur.index >= 0) next = cur.index + dir;
    else next = dir > 0 ? this.segments.findIndex((s) => this.raw[s.start].t > this.t) : this.segments.length - 1;
    if (next >= 0 && next < this.segments.length) this.playSign(next);
  }

  private indexAt(t: number) {
    let lo = 0, hi = this.raw.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (this.raw[mid].t <= t) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  /** The frame at time t, interpolated between the two nearest frames (smooth slow motion). */
  private frameAt(t: number): Omit<Frame, "t"> {
    const frames = this.toggles.smooth ? this.smoothed : this.raw;
    const i = this.indexAt(t);
    const a = frames[i], b = frames[Math.min(i + 1, frames.length - 1)];
    const span = b.t - a.t || 1;
    const w = Math.max(0, Math.min(1, (t - a.t) / span));
    return {
      pose: lerpPoints(a.pose, b.pose, w),
      left_hand: lerpPoints(a.left_hand, b.left_hand, w),
      right_hand: lerpPoints(a.right_hand, b.right_hand, w),
    };
  }

  private currentSign(): { index: number; resting: boolean } {
    const i = this.indexAt(this.t);
    const inside = this.segments.findIndex((s) => i >= s.start && i < s.end);
    if (inside >= 0) return { index: inside, resting: false };
    // between signs: show the next sign as "coming up", or the last one at the end
    const next = this.segments.findIndex((s) => i < s.start);
    return { index: next >= 0 ? next : this.segments.length - 1, resting: true };
  }

  private wristPath(from: number, to: number, side: "left_hand" | "right_hand"): [number, number][] {
    const frames = this.toggles.smooth ? this.smoothed : this.raw;
    const out: [number, number][] = [];
    for (let i = Math.max(0, from); i < Math.min(frames.length, to); i++) {
      const hand = frames[i][side];
      if (hand) out.push([hand[0][0], hand[0][1]]);
    }
    return out;
  }

  private draw() {
    const ctx = this.canvas.getContext("2d");
    if (!ctx || !this.raw.length) return;
    const i = this.indexAt(this.t);
    const cur = this.currentSign();
    const seg = this.segments[cur.index];
    const trailFrom = i - Math.round(TRAIL_FRAMES / Math.max(this.speed, 0.5));
    const opts: SceneOptions = {
      mirror: this.toggles.mirror,
      trails: this.toggles.trail
        ? { right: this.wristPath(trailFrom, i + 1, "right_hand"), left: this.wristPath(trailFrom, i + 1, "left_hand") }
        : { right: [], left: [] },
      paths: this.toggles.trail && seg && !cur.resting
        ? { right: this.wristPath(seg.start, seg.end, "right_hand"), left: this.wristPath(seg.start, seg.end, "left_hand") }
        : { right: [], left: [] },
      handZoom: this.toggles.handZoom,
      caption: seg ? { gloss: seg.gloss, text: seg.text, index: cur.index + 1, count: this.segments.length } : null,
      progress: {
        segments: this.segments.map((s, k) => ({ start: this.raw[s.start].t, end: this.raw[Math.min(s.end, this.raw.length - 1)].t, active: k === cur.index && !cur.resting })),
        at: this.t,
        total: this.duration || 1,
      },
      speed: this.speed,
      resting: cur.resting,
      ghosts: this.toggles.trail && seg && !cur.resting ? this.ghosts(seg) : [],
      shapes: { right: this.shapes.right[i], left: this.shapes.left[i] },
    };
    drawScene(ctx, this.frameAt(this.t), opts);
    this.ui.slider.value = String(Math.round(this.t));
    this.ui.time.textContent = `${(this.t / 1000).toFixed(2)} s`;
    this.ui.signs.querySelectorAll("button").forEach((b, k) => b.classList.toggle("active", k === cur.index && !cur.resting));
    if (cur.index !== this.guideFor) this.renderGuide(cur.index);
    if (seg) {
      const phase = cur.resting ? (i < seg.start ? "start" : "end") : phaseAt(i, seg.start, seg.end);
      this.guide.querySelectorAll<HTMLElement>("li[data-phase]").forEach((li) => li.classList.toggle("now", li.dataset.phase === phase));
    }
  }

  /** First and last frame of the sign that show a hand: drawn faintly so start and end positions stay visible. */
  private ghosts(seg: Segment): Omit<Frame, "t">[] {
    const frames = this.toggles.smooth ? this.smoothed : this.raw;
    const has = (f: Frame) => f.right_hand || f.left_hand;
    const inside = frames.slice(seg.start, seg.end);
    const a = inside.find(has), b = [...inside].reverse().find(has);
    return [a, b].filter((x): x is Frame => !!x).map((f) => ({ right_hand: f.right_hand, left_hand: f.left_hand }));
  }

  private seekFrame(i: number) {
    this.pause();
    this.t = this.raw[Math.max(0, Math.min(this.raw.length - 1, i))].t;
    this.draw();
  }

  // --- guide: what to do, step by step ------------------------------------------------------------------------
  private renderGuide(index: number) {
    this.guideFor = index;
    const seg = this.segments[index];
    if (!seg) {
      this.guide.replaceChildren();
      return;
    }
    this.steps = describeSign(this.toggles.smooth ? this.smoothed : this.raw, seg.start, seg.end, this.aspect);
    const keyframes = h("div", { class: "keyframes" });
    const mid = Math.round((seg.start + seg.end) / 2);
    for (const [label, i] of [["Start", seg.start + 1], ["Mitte", mid], ["Ende", seg.end - 2]] as [string, number][]) {
      const c = h("canvas", { width: "320", height: String(Math.round(320 / this.aspect)) }) as HTMLCanvasElement;
      this.drawThumb(c, i, seg);
      const b = h("button", { type: "button", class: "keyframe", title: `${label} ansehen` }, c, h("span", {}, label));
      b.addEventListener("click", () => this.seekFrame(i));
      keyframes.append(b);
    }
    const list = h("ol", { class: "guide-steps" },
      ...this.steps.map((st) => {
        const li = h("li", { "data-phase": st.phase, title: "Zu dieser Stelle springen" }, h("b", {}, st.title), h("span", {}, st.text));
        li.addEventListener("click", () => this.seekFrame(st.frame));
        return li;
      }));
    const replay = h("button", { type: "button" }, "▶ Langsam ansehen (0.25×)");
    replay.addEventListener("click", () => this.playSign(index, true, 0.25));
    const legend = h("p", { class: "finger-legend" },
      ...FINGER_NAMES.map((n, k) => h("span", {}, h("i", { style: `background:${FINGER_COLORS[k]}` }), n)));
    this.guide.replaceChildren(
      h("h3", {}, `So geht „${seg.text}“ (${seg.gloss})`),
      this.steps.length ? list : h("p", { class: "muted small" }, "Keine Hände in dieser Aufnahme erkannt."),
      keyframes,
      h("div", { class: "row" }, replay),
      legend,
      h("p", { class: "muted small" },
        "Spiegelbild an: einfach wie in einem Spiegel nachmachen (deine rechte Hand ist rechts im Bild). ",
        "Gestrichelte Linie = Weg der Hand, Ring = Start, Pfeil = Ende, blasse Hand = Start- und Endstellung. ",
        "Die Beschreibung ist automatisch erzeugt; im Zweifel gilt die Animation",
        ...(seg.url ? [" oder das ", h("a", { href: seg.url, target: "_blank", rel: "noopener" }, "Original-Video"), "."] : ["."])),
    );
  }

  private drawThumb(c: HTMLCanvasElement, i: number, seg: Segment) {
    const ctx = c.getContext("2d");
    const frames = this.toggles.smooth ? this.smoothed : this.raw;
    const f = frames[Math.max(0, Math.min(frames.length - 1, i))];
    if (!ctx || !f) return;
    drawScene(ctx, f, {
      mirror: this.toggles.mirror,
      trails: { right: [], left: [] },
      paths: { right: this.wristPath(seg.start, seg.end, "right_hand"), left: this.wristPath(seg.start, seg.end, "left_hand") },
      handZoom: false, caption: null, progress: null, speed: 1, resting: false,
    });
  }

  // --- controls ---------------------------------------------------------------------------------------------
  private buildControls(): HTMLElement {
    const btn = (label: string, aria: string, fn: () => void) => {
      const b = h("button", { type: "button", class: "icon", "aria-label": aria, title: aria }, label) as HTMLButtonElement;
      b.addEventListener("click", fn);
      return b;
    };
    const play = btn("▶", "Abspielen (Leertaste)", () => (this.playing ? this.pause() : this.play()));
    const speeds = h("div", { class: "segmented small", role: "radiogroup", "aria-label": "Geschwindigkeit" });
    for (const s of SPEEDS) {
      const b = h("button", { type: "button", role: "radio", "data-speed": String(s), "aria-checked": String(s === 1) }, `${s}×`);
      b.addEventListener("click", () => this.setSpeed(s));
      speeds.append(b);
    }
    const slider = h("input", { type: "range", min: "0", max: "1", step: "1", value: "0", "aria-label": "Position" }) as HTMLInputElement;
    slider.addEventListener("input", () => {
      this.pause();
      this.t = Number(slider.value);
      this.draw();
    });
    const toggle = (key: keyof PlayerToggles, label: string, hint: string) => {
      const input = h("input", { type: "checkbox" }) as HTMLInputElement;
      input.checked = this.toggles[key];
      input.addEventListener("change", () => {
        this.toggles[key] = input.checked;
        if (key === "loopSign") {
          const cur = this.currentSign();
          if (input.checked && cur.index >= 0) this.playSign(cur.index, true);
          else this.loopRange = null;
        }
        if (key === "mirror" || key === "smooth") this.guideFor = -2;
        this.draw();
      });
      return h("label", { class: "check", title: hint }, input, ` ${label}`);
    };
    const signs = h("div", { class: "sign-steps", "aria-label": "Gebärden" });
    const time = h("span", { class: "muted small time" }, "0.00 s");
    this.ui = { play, slider, speeds, signs, time };
    return h(
      "div",
      { class: "player-controls" },
      h("div", { class: "row" },
        btn("⏮", "Vorherige Gebärde ([)", () => this.jumpSign(-1)),
        btn("◀|", "Ein Bild zurück (←)", () => this.step(-1)),
        play,
        btn("|▶", "Ein Bild vor (→)", () => this.step(1)),
        btn("⏭", "Nächste Gebärde (])", () => this.jumpSign(1)),
        speeds,
        time),
      slider,
      signs,
      this.guide,
      h("div", { class: "row toggles" },
        toggle("mirror", "Spiegelbild", "Wie im Spiegel: Ihre rechte Hand ist rechts im Bild. Zum Nachmachen."),
        toggle("trail", "Bewegungsspur", "Weg der Hand: Ring = Start, Pfeil = Ende"),
        toggle("handZoom", "Handform gross", "Handformen vergrössert oben rechts"),
        toggle("smooth", "Glätten", "Zittern der Erkennung herausfiltern"),
        toggle("loopSign", "Gebärde wiederholen", "Nur die aktuelle Gebärde in Schleife")),
    );
  }

  private renderSigns() {
    this.ui.signs.replaceChildren(
      ...this.segments.map((s, i) => {
        const b = h("button", { type: "button", class: "step", title: `${s.gloss} langsam wiederholen` }, h("b", {}, s.gloss), h("small", {}, s.text));
        b.addEventListener("click", () => {
          this.toggles.loopSign = true;
          (this.controls.querySelectorAll(".toggles input")[4] as HTMLInputElement).checked = true;
          this.playSign(i, true, this.speed === 1 ? 0.5 : this.speed);
        });
        return b;
      }),
    );
  }
}

/** Hand-shape name per frame, steadied by a majority over +-3 frames (single-frame tracking flips). */
function shapeTrack(frames: Frame[], side: "left_hand" | "right_hand", aspect: number): (string | undefined)[] {
  const raw = frames.map((f) => (f[side] ? shapeName(f[side]!, aspect) : undefined));
  return raw.map((x, i) => {
    if (!x) return undefined;
    const counts = new Map<string, number>();
    for (let k = Math.max(0, i - 3); k <= Math.min(raw.length - 1, i + 3); k++) {
      const y = raw[k];
      if (y) counts.set(y, (counts.get(y) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1])[0][0];
  });
}
