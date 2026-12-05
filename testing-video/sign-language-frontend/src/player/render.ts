/** Draws one landmark frame as a clear avatar for learning a sign: head, torso, thick arms, filled palms and
 * fingers, the hand's path (trail + whole-sign path with start and end), captions and a zoomed hand shape. */

import type { Frame, Point } from "../types";
import { token, withAlpha } from "../ui/tokens";

const FONT = () => token("--css-font-family-sans", "system-ui, sans-serif");

/** Scene colours from the design tokens: a deep brand-blue stage, cyan right hand, amber left hand. */
export const COLORS = {
  get right() { return token("--css-color-brand-accent", "#00a4e0"); }, // the signer's right hand (dominant)
  get left() { return token("--css-primitive-amber", "#f89f1b"); },
  get body() { return token("--css-primitive-blue-20", "#ccd6e5"); },
  get bg1() { return shade(token("--css-primitive-blue-100", "#00327d"), 0.75); },
  get bg2() { return shade(token("--css-primitive-blue-100", "#00327d"), 0.45); },
  get torso() { return shade(token("--css-primitive-blue-70", "#4d70a4"), 0.5); },
  get head() { return shade(token("--css-primitive-blue-70", "#4d70a4"), 0.6); },
  get shoulders() { return shade(token("--css-primitive-blue-70", "#4d70a4"), 0.75); },
  get outline() { return shade(token("--css-primitive-blue-100", "#00327d"), 0.25); },
  get text() { return token("--css-primitive-white", "#ffffff"); },
  get muted() { return token("--css-primitive-blue-40", "#99adcb"); },
  get scrim() { return token("--css-primitive-black-50", "rgba(0,0,0,0.5)"); },
  get track() { return token("--css-primitive-white-20", "rgba(255,255,255,0.2)"); },
};

/** One colour per finger (thumb → little finger), the same in the picture, the zoom and the legend. */
export const FINGER_COLORS = ["#fc8181", "#f6e05e", "#68d391", "#63b3ed", "#d6a4ff"];

const NOSE = 0, L_EYE = 2, R_EYE = 5, L_EAR = 7, R_EAR = 8, MOUTH_L = 9, MOUTH_R = 10;
const L_SH = 11, R_SH = 12, L_EL = 13, R_EL = 14, L_WR = 15, R_WR = 16, L_HIP = 23, R_HIP = 24;
const FINGERS = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [0, 17, 18, 19, 20]];
const PALM = [0, 1, 5, 9, 13, 17];

export interface Caption {
  gloss: string;
  text: string;
  index: number; // 1-based
  count: number;
}

export interface SceneOptions {
  mirror: boolean; // draw as in a mirror (easier to copy)
  trails: { right: [number, number][]; left: [number, number][] }; // recent wrist positions, oldest first
  paths: { right: [number, number][]; left: [number, number][] }; // whole current sign
  handZoom: boolean;
  caption: Caption | null;
  progress: { segments: { start: number; end: number; active: boolean }[]; at: number; total: number } | null;
  speed: number;
  resting: boolean; // between signs: hands lowered
  ghosts?: Omit<Frame, "t">[]; // faint hands where the sign starts and ends
  shapes?: { right?: string; left?: string }; // hand-shape names for the zoom boxes
}

type XY = [number, number];

export function drawScene(ctx: CanvasRenderingContext2D, f: Omit<Frame, "t">, o: SceneOptions) {
  const { width: w, height: h } = ctx.canvas;
  const P = (p: Point | XY): XY => [(o.mirror ? 1 - p[0] : p[0]) * w, p[1] * h];

  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, COLORS.bg1);
  g.addColorStop(1, COLORS.bg2);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);

  const pose = f.pose;
  const sw = pose ? Math.hypot(...sub(P(pose[L_SH]), P(pose[R_SH]))) : w * 0.25; // shoulder width, px
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  // path of the whole sign: faint, with a start dot and an arrow at the end
  for (const side of ["left", "right"] as const) drawPath(ctx, o.paths[side].map(P), colorOf(side), sw);
  ctx.globalAlpha = 0.22;
  for (const g of o.ghosts ?? []) {
    if (g.right_hand) drawHand(ctx, g.right_hand.map(P), colorOf("right"), false);
    if (g.left_hand) drawHand(ctx, g.left_hand.map(P), colorOf("left"), false);
  }
  ctx.globalAlpha = 1;

  if (pose) drawBody(ctx, pose.map(P), sw);
  for (const side of ["left", "right"] as const) {
    const hand = side === "right" ? f.right_hand : f.left_hand;
    const wristIdx = side === "right" ? R_WR : L_WR;
    const elbowIdx = side === "right" ? R_EL : L_EL;
    const shIdx = side === "right" ? R_SH : L_SH;
    if (pose) {
      // arm: shoulder -> elbow -> hand wrist (or pose wrist when the hand is not tracked)
      const wrist = hand ? P(hand[0]) : P(pose[wristIdx]);
      stroke(ctx, [P(pose[shIdx]), P(pose[elbowIdx]), wrist], shade(colorOf(side), 0.42), sw * 0.12);
    }
    drawTrail(ctx, o.trails[side].map(P), colorOf(side), sw);
    if (hand) drawHand(ctx, hand.map(P), colorOf(side));
  }

  if (o.handZoom) drawZoom(ctx, f, o.mirror, w, h, o.shapes ?? {});
  if (o.caption) drawCaption(ctx, o.caption, w, h, o.resting);
  if (o.progress) drawProgress(ctx, o.progress, w, h, o.speed);
}

function colorOf(side: "left" | "right") {
  return side === "right" ? COLORS.right : COLORS.left;
}

function sub(a: XY, b: XY): XY {
  return [a[0] - b[0], a[1] - b[1]];
}

function stroke(ctx: CanvasRenderingContext2D, pts: XY[], color: string, width: number) {
  if (pts.length < 2) return;
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.beginPath();
  ctx.moveTo(...pts[0]);
  for (const p of pts.slice(1)) ctx.lineTo(...p);
  ctx.stroke();
}

function shade(hex: string, k: number) {
  const n = parseInt(hex.slice(1), 16);
  const c = (v: number) => Math.round(v * k + 20 * (1 - k));
  return `rgb(${c(n >> 16)},${c((n >> 8) & 255)},${c(n & 255)})`;
}

function drawBody(ctx: CanvasRenderingContext2D, p: XY[], sw: number) {
  const { height: h } = ctx.canvas;
  // torso: shoulders down to the hips, or to the bottom of the picture when the hips are not visible
  const hipsY = Math.min(h * 1.02, Math.max(p[L_HIP]?.[1] ?? 0, p[R_HIP]?.[1] ?? 0) || h * 1.02);
  ctx.fillStyle = COLORS.torso;
  ctx.beginPath();
  ctx.moveTo(...p[L_SH]);
  ctx.lineTo(...p[R_SH]);
  ctx.lineTo(p[R_SH][0] + (p[R_SH][0] - p[L_SH][0]) * 0.05, hipsY);
  ctx.lineTo(p[L_SH][0] - (p[R_SH][0] - p[L_SH][0]) * 0.05, hipsY);
  ctx.closePath();
  ctx.fill();
  stroke(ctx, [p[L_SH], p[R_SH]], COLORS.shoulders, sw * 0.08);

  // neck and head
  const ears: XY = [(p[L_EAR][0] + p[R_EAR][0]) / 2, (p[L_EAR][1] + p[R_EAR][1]) / 2];
  const r = Math.max(sw * 0.3, Math.hypot(...sub(p[L_EAR], p[R_EAR])) * 0.75);
  const neckTop: XY = [ears[0], ears[1] + r * 0.7];
  const neckBottom: XY = [(p[L_SH][0] + p[R_SH][0]) / 2, (p[L_SH][1] + p[R_SH][1]) / 2];
  stroke(ctx, [neckTop, neckBottom], COLORS.torso, sw * 0.22);
  ctx.fillStyle = COLORS.head;
  ctx.beginPath();
  ctx.ellipse(ears[0], ears[1] + r * 0.05, r * 0.85, r, 0, 0, Math.PI * 2);
  ctx.fill();
  // face: eyes, nose, mouth (shows where the face looks and where the sign is placed)
  ctx.fillStyle = COLORS.body;
  for (const i of [L_EYE, R_EYE]) dot(ctx, p[i], sw * 0.025);
  dot(ctx, p[NOSE], sw * 0.02);
  stroke(ctx, [p[MOUTH_L], p[MOUTH_R]], COLORS.body, sw * 0.02);
}

function dot(ctx: CanvasRenderingContext2D, p: XY, r: number) {
  ctx.beginPath();
  ctx.arc(p[0], p[1], r, 0, Math.PI * 2);
  ctx.fill();
}

function drawHand(ctx: CanvasRenderingContext2D, p: XY[], color: string, glow = true) {
  const size = Math.hypot(...sub(p[9], p[0])) || 1;
  if (glow) {
    ctx.shadowColor = color;
    ctx.shadowBlur = size * 0.5;
  }
  // palm: a tinted surface in the hand's colour (cyan = right, amber = left), outlined
  const alpha = ctx.globalAlpha;
  ctx.beginPath();
  ctx.moveTo(...p[PALM[0]]);
  for (const i of PALM.slice(1)) ctx.lineTo(...p[i]);
  ctx.closePath();
  ctx.globalAlpha = alpha * 0.55;
  ctx.fillStyle = color;
  ctx.fill();
  ctx.globalAlpha = alpha;
  ctx.shadowBlur = 0;
  ctx.strokeStyle = color;
  ctx.lineWidth = size * 0.06;
  ctx.stroke();
  // fingers: a dark outline under each coloured finger keeps neighbouring fingers apart
  const fw = size * 0.17;
  FINGERS.forEach((chain) => stroke(ctx, chain.map((i) => p[i]), COLORS.outline, fw * 1.6));
  FINGERS.forEach((chain, k) => stroke(ctx, chain.map((i) => p[i]), FINGER_COLORS[k], fw));
  // knuckles small, fingertips large
  ctx.fillStyle = COLORS.outline;
  for (const chain of FINGERS) for (const i of chain.slice(1, -1)) if (i) dot(ctx, p[i], fw * 0.28);
  FINGERS.forEach((chain, k) => {
    const tip = p[chain[chain.length - 1]];
    ctx.fillStyle = COLORS.text;
    dot(ctx, tip, fw * 0.75);
    ctx.fillStyle = FINGER_COLORS[k];
    dot(ctx, tip, fw * 0.45);
  });
}

function drawTrail(ctx: CanvasRenderingContext2D, pts: XY[], color: string, sw: number) {
  const light = COLORS.text;
  for (let i = 1; i < pts.length; i++) {
    const a = i / pts.length;
    ctx.globalAlpha = a * 0.9;
    stroke(ctx, [pts[i - 1], pts[i]], light, sw * 0.008 + sw * 0.014 * a);
    ctx.fillStyle = color;
    if (i % 2 === 0) dot(ctx, pts[i], sw * 0.012 + sw * 0.01 * a);
  }
  ctx.globalAlpha = 1;
}

function drawPath(ctx: CanvasRenderingContext2D, pts: XY[], color: string, sw: number) {
  if (pts.length < 3) return;
  ctx.globalAlpha = 0.6;
  ctx.setLineDash([sw * 0.05, sw * 0.04]);
  stroke(ctx, pts, color, sw * 0.022);
  ctx.setLineDash([]);
  ctx.globalAlpha = 0.95;
  // start: ring
  ctx.strokeStyle = color;
  ctx.lineWidth = sw * 0.02;
  ctx.beginPath();
  ctx.arc(...pts[0], sw * 0.05, 0, Math.PI * 2);
  ctx.stroke();
  // end: arrowhead in the direction of the last movement
  const end = pts[pts.length - 1];
  let k = pts.length - 2;
  while (k > 0 && Math.hypot(...sub(end, pts[k])) < sw * 0.05) k--;
  const ang = Math.atan2(end[1] - pts[k][1], end[0] - pts[k][0]);
  const s = sw * 0.09;
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(end[0] + Math.cos(ang) * s, end[1] + Math.sin(ang) * s);
  ctx.lineTo(end[0] + Math.cos(ang + 2.5) * s, end[1] + Math.sin(ang + 2.5) * s);
  ctx.lineTo(end[0] + Math.cos(ang - 2.5) * s, end[1] + Math.sin(ang - 2.5) * s);
  ctx.closePath();
  ctx.fill();
  ctx.globalAlpha = 1;
}

/** Enlarged hand shapes in the top-right corner: the handshape is the hardest part to see and to copy. */
function drawZoom(ctx: CanvasRenderingContext2D, f: Omit<Frame, "t">, mirror: boolean, w: number, h: number,
                  shapes: { right?: string; left?: string }) {
  const hands = ([["right", f.right_hand], ["left", f.left_hand]] as const).filter(([, hd]) => hd);
  const box = Math.min(w * 0.27, hands.length > 1 ? h * 0.44 : h * 0.4);
  const pad = w * 0.015;
  hands.forEach(([side, hand], i) => {
    const x0 = w - pad - box, y0 = pad + i * (box + pad);
    ctx.fillStyle = COLORS.scrim;
    ctx.strokeStyle = colorOf(side);
    ctx.lineWidth = 3;
    roundRect(ctx, x0, y0, box, box, box * 0.06);
    ctx.fill();
    ctx.stroke();
    // fit the hand (with aspect-correct x) into the box, centred on its bounding box
    const aspect = w / h;
    const pts = hand!.map((p) => [(mirror ? -p[0] : p[0]) * aspect, p[1]] as XY);
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) || 1;
    const k = (box * 0.6) / span;
    drawHand(ctx, pts.map((p) => [x0 + box / 2 + (p[0] - cx) * k, y0 + box * 0.52 + (p[1] - cy) * k] as XY), colorOf(side), false);
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillStyle = colorOf(side);
    ctx.font = `700 ${Math.round(box * 0.075)}px ${FONT()}`;
    ctx.fillText(side === "right" ? "rechte Hand" : "linke Hand", x0 + box * 0.05, y0 + box * 0.04);
    const name = shapes[side];
    if (name) {
      ctx.fillStyle = COLORS.scrim;
      ctx.fillRect(x0 + 2, y0 + box * 0.8, box - 4, box * 0.2 - 2);
      ctx.fillStyle = COLORS.text;
      ctx.font = `500 ${Math.round(box * 0.065)}px ${FONT()}`;
      wrapText(ctx, name, x0 + box * 0.05, y0 + box * 0.83, box * 0.9, box * 0.075);
    }
    ctx.textBaseline = "alphabetic";
  });
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, maxW: number, lh: number) {
  const words = text.split(" ");
  let line = "";
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width > maxW && line) {
      ctx.fillText(line, x, y);
      line = word;
      y += lh;
    } else line = next;
  }
  if (line) ctx.fillText(line, x, y);
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function drawCaption(ctx: CanvasRenderingContext2D, c: Caption, w: number, h: number, resting: boolean) {
  const pad = w * 0.025, top = h * 0.1; // below the stage badge in the top-left corner
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.globalAlpha = resting ? 0.45 : 1;
  ctx.fillStyle = COLORS.text;
  ctx.font = `700 ${Math.round(h * 0.075)}px ${FONT()}`;
  ctx.fillText(c.gloss, pad, top);
  ctx.fillStyle = COLORS.muted;
  ctx.font = `500 ${Math.round(h * 0.04)}px ${FONT()}`;
  ctx.fillText(`„${c.text}“ · Gebärde ${c.index}/${c.count}${resting ? " · Hände senken" : ""}`, pad, top + h * 0.085);
  ctx.globalAlpha = 1;
  ctx.textBaseline = "alphabetic";
}

function drawProgress(ctx: CanvasRenderingContext2D, p: NonNullable<SceneOptions["progress"]>, w: number, h: number, speed: number) {
  const pad = w * 0.025, bh = h * 0.018, y = h - pad - bh, x0 = pad, bw = w - 2 * pad - w * 0.09;
  ctx.fillStyle = COLORS.track;
  ctx.fillRect(x0, y, bw, bh);
  for (const s of p.segments) {
    ctx.fillStyle = s.active ? COLORS.right : withAlpha(COLORS.right, 0.35);
    ctx.fillRect(x0 + (s.start / p.total) * bw, y, ((s.end - s.start) / p.total) * bw, bh);
  }
  ctx.fillStyle = COLORS.text;
  ctx.fillRect(x0 + (p.at / p.total) * bw - 1.5, y - bh * 0.6, 3, bh * 2.2);
  ctx.font = `700 ${Math.round(h * 0.035)}px ${FONT()}`;
  ctx.textAlign = "right";
  ctx.fillStyle = speed < 1 ? COLORS.left : COLORS.muted;
  ctx.fillText(`${speed}×`, w - pad, y + bh);
}
