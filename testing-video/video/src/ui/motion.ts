import { Easing, interpolate, spring } from "remotion";
import { FPS } from "../timeline";

// The token easing curve "standard" (0.4, 0, 0.2, 1) as a Remotion easing.
export const standard = Easing.bezier(0.4, 0, 0.2, 1);
export const decelerate = Easing.bezier(0, 0, 0.2, 1);

/** 0 → 1 spring starting at `delay` frames. Soft, no overshoot by default. */
export const enter = (frame: number, delay = 0, damping = 18, mass = 0.8) =>
  spring({ frame: frame - delay, fps: FPS, config: { damping, mass, stiffness: 120 } });

/** Linear-in-time 0 → 1 with the standard curve, clamped. */
export const ramp = (frame: number, from: number, to: number, easing = standard) =>
  interpolate(frame, [from, to], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing });

/** Fade in over `inF` frames at the start and out over `outF` frames before `dur`. */
export const fadeInOut = (frame: number, dur: number, inF = 12, outF = 12) =>
  Math.min(ramp(frame, 0, inF), 1 - ramp(frame, dur - outF, dur));

/** Rise: translateY from `dist` px to 0 with opacity, driven by a 0..1 progress. */
export const rise = (p: number, dist = 24) => ({
  opacity: p,
  transform: `translateY(${(1 - p) * dist}px)`,
});
