/** The voice orb: the avatar's light fallback (no .glb file, no WebGL, or while the 3D avatar loads).
 * Same four states as the 3D avatar; it pulses with the voice (the user's while listening, the bot's while
 * speaking). Pure CSS + one custom property; with prefers-reduced-motion it changes colour only. */

import "./orb.css";

import { h } from "../ui/dom";
import type { AvatarMode } from "./types";

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export class VoiceOrb {
  readonly root: HTMLElement;
  private level: (() => number) | null = null;
  private frame = 0;

  constructor() {
    this.root = h("div", { class: "orb", "data-mode": "idle", "aria-hidden": "true" },
      h("div", { class: "orb__halo" }), h("div", { class: "orb__core" }), h("div", { class: "orb__shine" }));
  }

  set(mode: AvatarMode, opts: { level?: () => number; serious?: boolean } = {}): void {
    this.root.dataset.mode = mode;
    this.root.dataset.tone = opts.serious ? "serious" : "normal";
    this.level = opts.level ?? null;
    cancelAnimationFrame(this.frame);
    this.root.style.setProperty("--orb-level", "0");
    if (this.level && !reducedMotion()) this.frame = requestAnimationFrame(this.tick);
  }

  private tick = () => {
    if (!this.level) return;
    this.root.style.setProperty("--orb-level", this.level().toFixed(3));
    this.frame = requestAnimationFrame(this.tick);
  };
}
