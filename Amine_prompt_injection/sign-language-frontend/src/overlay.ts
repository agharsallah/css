/** Draws the tracked landmarks over the video, so the signer sees what the system sees. */

import type { Frame, Point } from "./types";
import { token } from "./ui/tokens";

const POSE_LINKS: [number, number][] = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24],
];
const HAND_LINKS: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17],
];

function lines(ctx: CanvasRenderingContext2D, pts: Point[], links: [number, number][], w: number, h: number) {
  ctx.beginPath();
  for (const [a, b] of links) {
    if (!pts[a] || !pts[b]) continue;
    ctx.moveTo(pts[a][0] * w, pts[a][1] * h);
    ctx.lineTo(pts[b][0] * w, pts[b][1] * h);
  }
  ctx.stroke();
}

function dots(ctx: CanvasRenderingContext2D, pts: Point[], w: number, h: number, r: number) {
  for (const p of pts) {
    ctx.beginPath();
    ctx.arc(p[0] * w, p[1] * h, r, 0, Math.PI * 2);
    ctx.fill();
  }
}

export function drawOverlay(canvas: HTMLCanvasElement, f: Omit<Frame, "t">, recording: boolean) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const { width: w, height: h } = canvas;
  ctx.clearRect(0, 0, w, h);
  ctx.lineWidth = Math.max(2, w / 320);
  if (f.pose) {
    ctx.strokeStyle = token("--css-primitive-white-50", "rgba(255,255,255,0.5)");
    lines(ctx, f.pose, POSE_LINKS, w, h);
  }
  const hands: [Point[] | null | undefined, string][] = [
    // right hand = brand cyan, left = SIA purple; while recording: red and amber
    [f.right_hand, recording ? token("--css-color-status-error", "red") : token("--css-color-brand-accent", "deepskyblue")],
    [f.left_hand, recording ? token("--css-primitive-amber", "orange") : token("--css-color-ai-hover", "mediumpurple")],
  ];
  for (const [hand, color] of hands) {
    if (!hand) continue;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    lines(ctx, hand, HAND_LINKS, w, h);
    dots(ctx, hand, w, h, Math.max(2, w / 300));
  }
}
