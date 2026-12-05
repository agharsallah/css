/** Describes a sign in words, from its landmarks: which hand, hand shape, palm direction, where it starts, how
 * it moves, where it ends. Heuristic and approximate (no learned model): enough to tell a learner what to look
 * for, while the player shows the exact movement.
 *
 * Directions are from the signer's point of view ("nach rechts" = to the signer's right), which matches the
 * player's mirror view. */

import type { Frame, Point } from "../types";

type Side = "right" | "left";
type V2 = [number, number];
type V3 = [number, number, number];

export interface GuideStep {
  title: string; // "Ausgangsstellung", "Bewegung", "Ende"
  text: string;
  frame: number; // frame index to show for this step (click = jump there)
  phase: Phase; // highlighted while the player is in this phase of the sign
}

export type Phase = "start" | "move" | "end";

/** Which phase of the sign [start, end) frame i is in: the first and last fifth are start and end. */
export function phaseAt(i: number, start: number, end: number): Phase {
  const edge = Math.max(2, Math.round((end - start) * 0.2));
  return i < start + edge ? "start" : i >= end - edge ? "end" : "move";
}

export const FINGER_NAMES = ["Daumen", "Zeigefinger", "Mittelfinger", "Ringfinger", "kleiner Finger"];

const NOSE = 0, MOUTH_L = 9, MOUTH_R = 10, L_SH = 11, R_SH = 12;
const TIPS = [4, 8, 12, 16, 20], PIPS = [3, 6, 10, 14, 18], MCPS = [2, 5, 9, 13, 17];

/** Body frame of one clip: shoulder centre, shoulder width; maps image points to signer coordinates
 * (s: to the signer's right, u: up, both in shoulder widths). */
interface Body {
  cx: number;
  cy: number;
  sw: number;
  aspect: number;
  noseU: number;
  mouthU: number;
}

function bodyOf(frames: Frame[], aspect: number): Body | null {
  const poses = frames.map((f) => f.pose).filter((p): p is Point[] => !!p && p.length >= 13);
  if (!poses.length) return null;
  const avg = (fn: (p: Point[]) => number) => poses.reduce((a, p) => a + fn(p), 0) / poses.length;
  const cx = avg((p) => (p[L_SH][0] + p[R_SH][0]) / 2);
  const cy = avg((p) => (p[L_SH][1] + p[R_SH][1]) / 2);
  const sw = avg((p) => Math.hypot((p[L_SH][0] - p[R_SH][0]) * aspect, p[L_SH][1] - p[R_SH][1])) || 0.3;
  const noseU = (cy - avg((p) => p[NOSE][1])) / sw;
  const mouthU = (cy - avg((p) => (p[MOUTH_L][1] + p[MOUTH_R][1]) / 2)) / sw;
  return { cx, cy, sw, aspect, noseU, mouthU };
}

/** Image point -> signer coordinates. In the camera image the signer's right is on the left (smaller x). */
function toBody(b: Body, p: Point): V2 {
  return [(b.cx - p[0]) * b.aspect / b.sw, (b.cy - p[1]) / b.sw];
}

const v3 = (p: Point, aspect: number): V3 => [p[0] * aspect, p[1], (p[2] ?? 0) * aspect];
const sub3 = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const len3 = (a: V3) => Math.hypot(a[0], a[1], a[2]);
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

// --- hand shape --------------------------------------------------------------------------------------------
type FingerState = "gestreckt" | "gebeugt" | "eingerollt";

export function fingerStates(hand: Point[], aspect: number): FingerState[] {
  const p = hand.map((x) => v3(x, aspect));
  const palm = len3(sub3(p[9], p[0])) || 1e-6;
  return TIPS.map((tip, i) => {
    if (i === 0) {
      // thumb: away from the index knuckle and the palm = out
      const out = len3(sub3(p[4], p[5])) / palm;
      const reach = len3(sub3(p[4], p[17])) / palm;
      return out > 0.75 && reach > 1.1 ? "gestreckt" : out > 0.5 ? "gebeugt" : "eingerollt";
    }
    const r = len3(sub3(p[tip], p[0])) / len3(sub3(p[MCPS[i]], p[0]));
    const straight = len3(sub3(p[tip], p[PIPS[i]])) + len3(sub3(p[PIPS[i]], p[MCPS[i]]));
    const direct = len3(sub3(p[tip], p[MCPS[i]])) / (straight || 1e-6);
    if (r > 1.65 && direct > 0.85) return "gestreckt";
    if (r < 1.25) return "eingerollt";
    return "gebeugt";
  });
}

/** A short name for a hand shape, e.g. "Faust", "flache Hand", "Zeigefinger gestreckt". */
export function shapeName(hand: Point[], aspect: number): string {
  const st = fingerStates(hand, aspect);
  const p = hand.map((x) => v3(x, aspect));
  const palm = len3(sub3(p[9], p[0])) || 1e-6;
  const ext = st.map((s) => s === "gestreckt");
  const key = ext.map((e) => (e ? "1" : "0")).join("");
  const touch = len3(sub3(p[4], p[8])) / palm < 0.3;
  const fingers = st.slice(1);
  if (fingers.every((s) => s !== "eingerollt") && fingers.some((s) => s === "gebeugt") && touch) return "O-Hand (Fingerspitzen am Daumen)";
  if (fingers.every((s) => s === "gebeugt")) return "gebogene Hand (Finger gekrümmt)";
  const names: Record<string, string> = {
    "00000": "Faust",
    "10000": "Faust, Daumen gestreckt",
    "01000": "Zeigefinger gestreckt",
    "11000": "Daumen und Zeigefinger gestreckt (L)",
    "01100": "Zeige- und Mittelfinger gestreckt (V)",
    "11100": "Daumen, Zeige- und Mittelfinger gestreckt",
    "01110": "drei Finger gestreckt (ohne Daumen und kleinen Finger)",
    "01111": "flache Hand, Daumen angelegt",
    "11111": "flache Hand, Finger gestreckt",
    "10001": "Daumen und kleiner Finger gestreckt",
    "00001": "kleiner Finger gestreckt",
    "01001": "Zeige- und kleiner Finger gestreckt",
  };
  if (names[key]) return names[key];
  const up = FINGER_NAMES.filter((_, i) => ext[i]);
  return up.length ? `gestreckt: ${up.join(", ")}` : "Finger gebeugt";
}

/** Where the palm faces, for the signer's right or left hand; null when unclear. */
export function palmFacing(hand: Point[], aspect: number, side: Side): string | null {
  const p = hand.map((x) => v3(x, aspect));
  let n = cross(sub3(p[5], p[0]), sub3(p[17], p[0]));
  if (side === "left") n = [-n[0], -n[1], -n[2]];
  const l = len3(n) || 1e-6;
  const [x, y, z] = [n[0] / l, n[1] / l, n[2] / l];
  // image axes: x right, y down, z away from the camera. Signer's right = image left.
  const best = [
    [-z, "Handfläche zeigt nach vorne (zum Gegenüber)"],
    [z, "Handfläche zeigt zu dir"],
    [-y, "Handfläche zeigt nach oben"],
    [y, "Handfläche zeigt nach unten"],
    [-x, "Handfläche zeigt nach rechts"],
    [x, "Handfläche zeigt nach links"],
  ].sort((a, b) => (b[0] as number) - (a[0] as number))[0];
  return (best[0] as number) > 0.6 ? (best[1] as string) : null;
}

// --- place and movement ------------------------------------------------------------------------------------
function placeName(b: Body, at: V2): string {
  const [s, u] = at;
  let where: string;
  if (u > b.noseU + 0.3) where = "auf Stirnhöhe";
  else if (u > (b.noseU + b.mouthU) / 2) where = "vor dem Gesicht";
  else if (u > b.mouthU - 0.3) where = "auf Höhe von Mund und Kinn";
  else if (u > 0.15) where = "auf Halshöhe";
  else if (u > -0.9) where = "vor der Brust";
  else where = "vor dem Bauch";
  if (s > 0.75) where += ", rechts neben dem Körper";
  else if (s < -0.75) where += ", links neben dem Körper";
  else if (s > 0.35) where += ", eher rechts";
  else if (s < -0.35) where += ", eher links";
  return where;
}

function handCentre(hand: Point[]): Point {
  const ids = [0, 5, 9, 13, 17];
  return [0, 1, 2].map((k) => ids.reduce((a, i) => a + (hand[i][k] ?? 0), 0) / ids.length);
}

function palmSize(hand: Point[], aspect: number) {
  return len3(sub3(v3(hand[9], aspect), v3(hand[0], aspect)));
}

/** Points at least `step` apart: removes tracking jitter before counting turns. */
function thin(pts: V2[], step: number): V2[] {
  const out: V2[] = [];
  for (const p of pts) if (!out.length || Math.hypot(p[0] - out[out.length - 1][0], p[1] - out[out.length - 1][1]) >= step) out.push(p);
  return out;
}

function directionWords(d: V2, depth: number): string {
  const parts: string[] = [];
  const [s, u] = d;
  const big = Math.max(Math.abs(s), Math.abs(u));
  if (Math.abs(u) > 0.15 && Math.abs(u) > big * 0.45) parts.push(u > 0 ? "nach oben" : "nach unten");
  if (Math.abs(s) > 0.15 && Math.abs(s) > big * 0.45) parts.push(s > 0 ? "nach rechts" : "nach links");
  if (depth > 1.2) parts.push("nach vorne (vom Körper weg)");
  else if (depth < 0.83) parts.push("zum Körper hin");
  return parts.join(" und ");
}

function movement(pts: V2[], sizes: number[]): { text: string; still: boolean } {
  if (pts.length < 2) return { text: "Hand kurz ruhig halten.", still: true };
  let length = 0;
  for (let i = 1; i < pts.length; i++) length += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  const d: V2 = [pts[pts.length - 1][0] - pts[0][0], pts[pts.length - 1][1] - pts[0][1]];
  const k = Math.max(1, Math.round(sizes.length / 4));
  const mean = (a: number[]) => a.reduce((x, y) => x + y, 0) / (a.length || 1);
  const depth = mean(sizes.slice(-k)) / (mean(sizes.slice(0, k)) || 1);
  if (length < 0.2 && depth < 1.2 && depth > 0.83) return { text: "Die Hand bleibt fast an der Stelle.", still: true };

  // circle: the direction keeps turning the same way
  const t = thin(pts, 0.04);
  let turn = 0;
  for (let i = 2; i < t.length; i++) {
    const a = Math.atan2(t[i - 1][1] - t[i - 2][1], t[i - 1][0] - t[i - 2][0]);
    const c = Math.atan2(t[i][1] - t[i - 1][1], t[i][0] - t[i - 1][0]);
    let da = c - a;
    while (da > Math.PI) da -= 2 * Math.PI;
    while (da < -Math.PI) da += 2 * Math.PI;
    turn += da;
  }
  if (Math.abs(turn) > 1.6 * Math.PI && length > 0.5) {
    const rounds = Math.max(1, Math.round(Math.abs(turn) / (2 * Math.PI)));
    // u is up, s is to the signer's right: positive turn = counter-clockwise as the signer sees it
    const dir = turn > 0 ? "gegen den Uhrzeigersinn" : "im Uhrzeigersinn";
    return { text: `Hand ${rounds > 1 ? `${rounds}× ` : ""}im Kreis bewegen (${dir}, aus deiner Sicht).`, still: false };
  }

  // back and forth: reversals along the main axis
  const sx = t.map((p) => p[0]), su = t.map((p) => p[1]);
  const span = (a: number[]) => (a.length ? Math.max(...a) - Math.min(...a) : 0);
  const axis = span(sx) >= span(su) ? 0 : 1;
  const along = t.map((p) => p[axis]);
  let reversals = 0, dir = 0, extreme = along[0] ?? 0;
  for (const v of along) {
    if (dir >= 0 && v < extreme - 0.1) { if (dir > 0) reversals++; dir = -1; extreme = v; }
    else if (dir <= 0 && v > extreme + 0.1) { if (dir < 0) reversals++; dir = 1; extreme = v; }
    else if ((dir > 0 && v > extreme) || (dir < 0 && v < extreme)) extreme = v;
  }
  if (reversals >= 2) {
    const how = axis === 0 ? "seitlich hin und her" : "auf und ab";
    return { text: `Hand ${how} bewegen, ${Math.round(reversals / 2) + 1}× (kurz und deutlich).`, still: false };
  }
  if (reversals === 1) {
    const how = axis === 0 ? (d[0] >= 0 ? "nach links und zurück" : "nach rechts und zurück") : "hin und zurück";
    return { text: `Hand ${how} bewegen.`, still: false };
  }
  const words = directionWords(d, depth);
  const size = Math.hypot(d[0], d[1]);
  const amount = size > 0.8 ? "weit " : size < 0.35 ? "ein kleines Stück " : "";
  return { text: words ? `Hand ${amount}${words} bewegen.` : "Kleine Bewegung an der Stelle, dann kurz halten.", still: false };
}

function majority<T>(xs: T[]): T | undefined {
  const c = new Map<T, number>();
  for (const x of xs) c.set(x, (c.get(x) ?? 0) + 1);
  return [...c.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];
}

/** The sign without the way there and back: drops leading frames where the hand is still rising quickly, and
 * trailing frames where it is already dropping (at most 40% on each side). Returns [from, to) into pts. */
function core(pts: V2[]): [number, number] {
  const SPEED = 0.04; // shoulder widths per frame
  const n = pts.length, cap = Math.floor(n * 0.4);
  // lower than anything in the middle of the sign = still on the way up or already on the way down
  const middle = pts.slice(Math.floor(n * 0.3), Math.ceil(n * 0.7)).map((p) => p[1]);
  const floor = (middle.length ? Math.min(...middle) : -Infinity) - 0.3;
  let a = 0, z = n;
  while (a < cap && (pts[a][1] < floor || (pts[Math.min(n - 1, a + 2)][1] - pts[a][1]) / 2 > SPEED)) a++;
  while (n - z < cap && z > a + 4 && (pts[z - 1][1] < floor || (pts[Math.max(0, z - 3)][1] - pts[z - 1][1]) / 2 > SPEED)) z--;
  return [a, z];
}

// --- the description ---------------------------------------------------------------------------------------
export function describeSign(frames: Frame[], start: number, end: number, aspect: number): GuideStep[] {
  const seg = frames.slice(Math.max(0, start), Math.min(frames.length, end));
  const b = bodyOf(seg.length ? seg : frames, aspect);
  if (!seg.length || !b) return [];
  const key = (side: Side): "right_hand" | "left_hand" => (side === "right" ? "right_hand" : "left_hand");
  const seen = (side: Side) => seg.filter((f) => f[key(side)]).length / seg.length;
  const sides: Side[] = (["right", "left"] as Side[]).filter((s) => seen(s) > 0.4);
  if (!sides.length) return [];
  const label = (s: Side) => (s === "right" ? "Rechte Hand" : "Linke Hand");

  const info = sides.map((side) => {
    const all = seg.map((f, i) => (f[key(side)] ? i : -1)).filter((i) => i >= 0);
    const [a, z] = core(all.map((i) => toBody(b, handCentre(seg[i][key(side)]!))));
    const idx = all.slice(a, z);
    const hands = idx.map((i) => seg[i][key(side)]!);
    const q = Math.max(1, Math.round(hands.length / 4));
    const startShape = majority(hands.slice(0, q).map((x) => shapeName(x, aspect)))!;
    // only a clear change counts: at least two fingers (not the thumb) open <-> closed
    const open = (xs: Point[][]) => [1, 2, 3, 4].map((f) => xs.filter((x) => fingerStates(x, aspect)[f] === "gestreckt").length > xs.length / 2);
    const o1 = open(hands.slice(0, q)), o2 = open(hands.slice(-q));
    const changed = o1.filter((v, f) => v !== o2[f]).length >= 2;
    const endShape = changed ? majority(hands.slice(-q).map((x) => shapeName(x, aspect)))! : startShape;
    const facing = majority(hands.slice(0, q).map((x) => palmFacing(x, aspect, side) ?? "")) || null;
    const pts = hands.map((x) => toBody(b, handCentre(x)));
    const sizes = hands.map((x) => palmSize(x, aspect));
    return {
      side, idx, startShape, endShape, facing,
      from: placeName(b, pts[0]), to: placeName(b, pts[pts.length - 1]),
      move: movement(pts, sizes),
    };
  });
  const main = info[0];
  const both = info.length === 2;
  const steps: GuideStep[] = [];
  const at = (i: number) => start + i;

  steps.push({
    title: "Ausgangsstellung",
    text: both ? "Beide Hände." : `Nur die ${main.side === "right" ? "rechte" : "linke"} Hand; die andere bleibt unten.`,
    frame: at(main.idx[0]), phase: "start",
  });
  for (const x of info) {
    steps.push({
      title: label(x.side),
      text: [x.startShape, x.facing, x.from].filter(Boolean).join(" · "),
      frame: at(x.idx[0]), phase: "start",
    });
  }
  const mid = at(main.idx[Math.floor(main.idx.length / 2)]);
  for (const x of info) {
    if (both && x !== main && x.move.still) {
      steps.push({ title: "Bewegung", text: `${label(x.side)} bleibt ruhig.`, frame: mid, phase: "move" });
      continue;
    }
    steps.push({ title: both ? `Bewegung · ${label(x.side)}` : "Bewegung", text: x.move.text, frame: mid, phase: "move" });
    if (x.endShape !== x.startShape) {
      steps.push({ title: "Handform wechseln", text: `${label(x.side)}: ${x.startShape} → ${x.endShape}`, frame: mid, phase: "move" });
    }
  }
  const last = at(main.idx[main.idx.length - 1]);
  steps.push({
    title: "Ende",
    text: `${main.move.still ? "Kurz halten" : `Endet ${main.to}`}. Danach die Hände ganz senken.`,
    frame: last, phase: "end",
  });
  return steps;
}
