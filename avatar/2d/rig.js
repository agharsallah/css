// The drawing: one character from the character sheet (art/, prepared by art/prepare.py) as layered SVG, and
// `apply(p)` which poses it from a flat set of numbers. No animation here: avatar2d.js decides the numbers.
//
// Layers, bottom to top, all in the base image's pixels (art/anchors.js):
//   the portrait  the sheet's own drawing, brows and mouth painted out (art/<id>.webp)
//   eyes          the eye's inside again, shifted a little for the gaze; the upper lids (blinks) over it
//   brows         the sheet's brows, lifted out (art/<id>-brow-l|r.webp): raised, worried, frowning
//   mouth         drawn here in the sheet's style (the dark line with its corner dots, the lips), parametric
//   blush, thought dots
// The whole portrait leans, tilts, nods and breathes; the camera (`zoom`) goes from the bust to the face.

import { ART } from "./art/anchors.js";

const SVG = "http://www.w3.org/2000/svg";
let uid = 0;

/** Neutral pose. Every number avatar2d.js may set; 0 is the rest value unless noted. */
export const REST = {
  headX: 0, headY: 0, headTilt: 0, headTurn: 0,    // px, px, degrees, -1..1 (left/right)
  bodyY: 0, breath: 0, shrug: 0, lean: 0, sway: 0, // px, -1..1, 0..1, 0..1 (towards the camera), degrees
  gazeX: 0, gazeY: 0,                              // -1..1
  eyeOpen: 1, cheek: 0,                            // 0 closed .. 1 open .. 1.3 wide; cheek 0..1 (smiling eyes)
  browL: 0, browR: 0, browInner: 0, browFurrow: 0, // raise -1..1 per side; inner up 0..1 (worry); furrow 0..1
  smile: 0.12, mouthSide: 0,                       // -1..1; -1..1 corner shift (thinking)
  open: 0, wide: 1, round: 0,                      // mouth: 0..1, 0.6..1.25, 0..1
  think: 0,                                        // thought dots 0..1
  zoom: 0,                                         // camera: 0 the bust, 1 closer (head and shoulders)
};

const el = (tag, attrs = {}, parent) => {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  parent?.append(n);
  return n;
};
const f = (x) => Math.round(x * 100) / 100;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/** a hex colour mixed towards another (t 0..1) */
function mix(a, b, t) {
  const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
  const ch = [16, 8, 0].map((s) => Math.round(((pa >> s) & 255) * (1 - t) + ((pb >> s) & 255) * t));
  return `#${ch.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}
const dist = (a, b) => {
  const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
  return Math.hypot(...[16, 8, 0].map((s) => ((pa >> s) & 255) - ((pb >> s) & 255)));
};

function image(parent, href, x, y, w, h) {
  const n = el("image", { x, y, width: w, height: h, preserveAspectRatio: "none" }, parent);
  n.setAttribute("href", href);
  return n;
}

/** Draws character `c` (characters.js) into `container`; returns { svg, apply(p), dispose() }. */
export function buildRig(container, c) {
  const a = ART[c.id];
  const id = `a2d${++uid}`;
  const { w: W, h: H } = a;
  const eyes = a.eyes, m = a.mouth, col = a.colors;
  const faceCx = (eyes[0].cx + eyes[1].cx) / 2;
  const eyeY = (eyes[0].cy + eyes[1].cy) / 2;
  // the camera: the bust with some air above; close = from above the hair to the collar, centred on the face
  const VIEW_FULL = [-W * 0.06, -H * 0.04, W * 1.12, H * 1.04];
  const closeH = H * 0.8;
  const closeW = closeH * (VIEW_FULL[2] / VIEW_FULL[3]);
  const VIEW_CLOSE = [faceCx - closeW / 2, -H * 0.035, closeW, closeH];

  const svg = el("svg", { viewBox: VIEW_FULL.join(" "), class: "a2d", role: "img", "aria-label": c.name,
                          preserveAspectRatio: "xMidYMax meet" });
  const defs = el("defs", {}, svg);
  // the portrait fades into the stage at the bottom of the view (the sheet cuts it with an arc) and, close up,
  // at its sides: two masks whose fades follow the camera (apply)
  const grad = (name, vertical) => {
    const g = el("linearGradient", { id: `${id}-${name}`, gradientUnits: "userSpaceOnUse", x1: 0, y1: 0,
                                     x2: vertical ? 0 : 1, y2: vertical ? 1 : 0 }, defs);
    const stops = [0, 0, 1, 1].map((o, i) => el("stop", { offset: o, "stop-color": i === 0 || i === 3 ? "#000" : "#fff" }, g));
    return { g, stops };
  };
  const gB = grad("fadeB", true), gS = grad("fadeS", false);
  const big = { x: -W * 2, y: -H * 2, width: W * 5, height: H * 5 };
  const maskB = el("mask", { id: `${id}-mb`, maskUnits: "userSpaceOnUse", ...big }, defs);
  el("rect", { ...big, fill: `url(#${id}-fadeB)` }, maskB);
  const maskS = el("mask", { id: `${id}-ms`, maskUnits: "userSpaceOnUse", ...big }, defs);
  el("rect", { ...big, fill: `url(#${id}-fadeS)` }, maskS);
  /** a fade over [a, b] (user space): black outside, white inside, `fa`/`fb` the fade lengths at each end */
  const span = ({ g, stops }, vertical, a, b, fa, fb) => {
    g.setAttribute(vertical ? "y1" : "x1", f(a)); g.setAttribute(vertical ? "y2" : "x2", f(b));
    const len = Math.max(1, b - a);
    stops[0].setAttribute("offset", 0);
    stops[0].setAttribute("stop-color", fa > 0 ? "#000" : "#fff");
    stops[1].setAttribute("offset", f(clamp(fa / len, 0, 0.5)));
    stops[2].setAttribute("offset", f(1 - clamp(fb / len, 0, 0.5)));
    stops[3].setAttribute("offset", 1);
    stops[3].setAttribute("stop-color", fb > 0 ? "#000" : "#fff");
  };

  const world = el("g", { mask: `url(#${id}-mb)` }, svg);
  const sides = el("g", { mask: `url(#${id}-ms)` }, world);
  const person = el("g", {}, sides);
  image(person, c.art.base, 0, 0, W, H);

  // eyes: the inside of each eye again (shifted for the gaze), then the upper lid
  const eyeParts = eyes.map((e, i) => {
    const clipIn = el("clipPath", { id: `${id}-in${i}` }, defs);
    el("ellipse", { cx: e.cx, cy: e.cy, rx: e.rx * 0.8, ry: e.ry * 0.72 }, clipIn);
    const inner = el("g", { "clip-path": `url(#${id}-in${i})` }, person);
    const iris = image(inner, c.art.base, 0, 0, W, H);

    const clipLid = el("clipPath", { id: `${id}-lid${i}` }, defs);
    el("ellipse", { cx: e.cx, cy: e.cy + 1, rx: e.rx + 3, ry: e.ry + 4 }, clipLid);
    const lidG = el("g", { "clip-path": `url(#${id}-lid${i})` }, person);
    const lid = el("path", { fill: e.lid }, lidG);
    const lash = el("path", { fill: "none", stroke: col.line, "stroke-width": 4.2, "stroke-linecap": "round" }, lidG);
    return { e, iris, lid, lash };
  });

  // blush (smiling)
  const blush = el("g", { opacity: 0, style: "mix-blend-mode:multiply" }, person);
  for (const e of eyes) {
    el("ellipse", { cx: e.cx + (e.cx < faceCx ? -6 : 6), cy: e.cy + e.ry * 2.6, rx: e.rx * 0.75, ry: e.ry * 0.45,
                    fill: mix(col.lips, "#ff8a8a", 0.35) }, blush);
  }

  // brows
  const brows = a.brows.map((b, i) => {
    const g = el("g", {}, person);
    image(g, i === 0 ? c.art.browL : c.art.browR, b.x, b.y, b.w, b.h);
    return { g, inner: i === 0 ? b.x + b.w : b.x, cy: b.y + b.h / 2, side: i === 0 ? -1 : 1 };
  });

  // the mouth, centred on the lips' seam
  const lipped = dist(col.lips, col.skin) > 28;               // Luca: no coloured lips, only the line
  const mouth = el("g", { transform: `translate(${f(m.cx)} ${f(m.cy)})` }, person);
  const upperLip = el("path", { fill: lipped ? col.upper : "none" }, mouth);
  const lowerLip = el("path", { fill: lipped ? col.lower : "none" }, mouth);
  const lipShine = el("path", { fill: "#fff", opacity: lipped ? 0.16 : 0 }, mouth);
  const clipM = el("clipPath", { id: `${id}-m` }, defs);
  const clipMPath = el("path", {}, clipM);
  const inside = el("g", { "clip-path": `url(#${id}-m)` }, mouth);
  const cavity = el("path", { fill: mix(col.line, "#000", 0.15) }, inside);
  const teeth = el("rect", { fill: "#fbf7f2", rx: 3 }, inside);
  const tongue = el("ellipse", { fill: "#c8636a" }, inside);
  const edge = el("path", { fill: "none", stroke: col.line, "stroke-width": 2, "stroke-linejoin": "round" }, mouth);
  const seam = el("path", { fill: "none", stroke: col.line, "stroke-width": 4.6, "stroke-linecap": "round" }, mouth);
  const dotL = el("circle", { r: 3.6, fill: col.line }, mouth);
  const dotR = el("circle", { r: 3.6, fill: col.line }, mouth);
  const under = el("path", { fill: "none", stroke: lipped ? mix(col.lower, col.line, 0.55) : mix(col.skin, col.line, 0.45),
                             "stroke-width": lipped ? 3 : 3.4, "stroke-linecap": "round", opacity: 0.8 }, mouth);

  // thought dots, up beside the head
  const dots = el("g", { opacity: 0 }, svg);
  const dotEls = [0, 1, 2].map((k) => el("circle", { cx: W * 0.84 + k * 24, cy: H * 0.16 - k * 30, r: 8 + k * 5,
                                                     fill: "#fff", stroke: "#b8c6da", "stroke-width": 2 }, dots));

  container.append(svg);
  const t0 = performance.now();

  function apply(p) {
    // camera
    const z = clamp(p.zoom, 0, 1);
    const ez = z * z * (3 - 2 * z);
    const vb = VIEW_FULL.map((v, i) => v + (VIEW_CLOSE[i] - v) * ez);
    svg.setAttribute("viewBox", vb.map(f).join(" "));
    // the fades: the bottom 16% of the view (the bust: down to the sheet's arc); close up, 9% at each side
    const bottom = Math.min(vb[1] + vb[3], H * 0.99);
    const fb = Math.max(H * 0.17 * (1 - ez), vb[3] * 0.16);
    span(gB, true, -H * 2, bottom, 0, fb);
    const fs = vb[2] * 0.09 * ez;
    if (fs > 0.5) span(gS, false, vb[0], vb[0] + vb[2], fs, fs);
    else span(gS, false, -W * 2, W * 3, 0, 0);

    // the whole portrait: lean towards the camera, sway, tilt about the neck, nod, breathe, shrug
    const pivotX = faceCx, pivotY = m.cy + (m.cy - eyeY) * 1.1;
    const s = 1 + 0.03 * p.lean;
    const tx = p.headX * 0.8 + p.headTurn * 5;
    const ty = p.headY * 0.7 + p.bodyY - p.shrug * 5 - p.breath * 1.2;
    const sy = 1 + 0.004 * p.breath + 0.01 * p.shrug;
    person.setAttribute("transform",
      `translate(${f(tx)} ${f(ty)}) ` +
      `rotate(${f(p.sway * 0.4)} ${f(W / 2)} ${f(H)}) ` +
      `rotate(${f(p.headTilt * 0.55)} ${f(pivotX)} ${f(pivotY)}) ` +
      `translate(${f(W / 2)} ${f(H)}) scale(${f(s * (1 - Math.abs(p.headTurn) * 0.012))} ${f(s * sy)}) translate(${f(-W / 2)} ${f(-H)})`);

    // eyes: the gaze moves the inside; the lid comes down from the top
    const gx = clamp(p.gazeX, -1, 1) * 3.4 + p.headTurn * 1.5, gy = clamp(p.gazeY, -1, 1) * 1.8;
    const open = clamp(p.eyeOpen, 0, 1.3);
    for (const { e, iris, lid, lash } of eyeParts) {
      iris.setAttribute("x", f(gx));
      iris.setAttribute("y", f(gy));
      // the lid's edge, in the middle: above the eye (open) .. on the lower lid (closed); wide eyes lift it more
      const k = clamp(1 - open, -0.3, 1);
      const ym = e.cy - e.ry - 5 + (2 * e.ry + 8) * k;
      const bow = e.ry * 0.6 * (1 - k * 0.8);                 // the edge curves down in the middle
      const x0 = e.cx - e.rx - 6, x1 = e.cx + e.rx + 6, yc = ym - bow;
      lid.setAttribute("d", `M${f(x0)} ${f(e.cy - e.ry * 3)} L${f(x1)} ${f(e.cy - e.ry * 3)} L${f(x1)} ${f(yc)} ` +
                            `Q${f(e.cx)} ${f(yc + bow * 2)} ${f(x0)} ${f(yc)} Z`);
      lash.setAttribute("d", `M${f(x0)} ${f(yc)} Q${f(e.cx)} ${f(yc + bow * 2)} ${f(x1)} ${f(yc)}`);
      lash.setAttribute("opacity", f(clamp(k * 3, 0, 1)));
    }

    blush.setAttribute("opacity", f(clamp(p.cheek * 0.55 + Math.max(0, p.smile - 0.5) * 0.3, 0, 0.6)));

    // brows: up and down per side; worry lifts the inner ends, a frown pulls them down and together
    for (const { g, side, cy, inner } of brows) {
      const raise = side < 0 ? p.browL : p.browR;
      const dy = -raise * 9 + p.browFurrow * 3 - p.browInner * 2;
      const dx = -side * p.browFurrow * 3.5;
      const rot = side * (p.browInner * 9 - p.browFurrow * 8);
      g.setAttribute("transform", `translate(${f(dx)} ${f(dy)}) rotate(${f(rot)} ${f(inner)} ${f(cy)})`);
    }

    // the mouth: corners (wide, round, smile, side), the opening (the upper lip lifts less than the lower drops)
    const hw0 = m.w / 2;
    const round = clamp(p.round, 0, 1), wide = clamp(p.wide, 0.6, 1.3), smile = clamp(p.smile, -1, 1);
    const op = clamp(p.open, 0, 1);
    const hw = hw0 * (0.82 + 0.18 * wide) * (1 - 0.32 * round) * (1 + 0.06 * smile);
    const side = clamp(p.mouthSide, -1, 1) * hw0 * 0.12;
    const cyC = -smile * hw0 * 0.16;                           // corners up when smiling
    const Hm = hw0 * 0.85;                                     // the widest opening
    const sag = smile * hw0 * 0.1 * (1 - op);                  // the seam's middle sits lower than its corners
    const yT = -op * Hm * (0.28 + 0.12 * round) + sag;
    const yB = op * Hm * (0.62 + 0.15 * round) + sag;
    const L = [-hw + side, cyC], R = [hw + side, cyC];
    const cU = 2 * yT - cyC, cB = 2 * yB - cyC;
    const mid = side * 0.5;
    const innerU = `M${f(L[0])} ${f(L[1])} Q${f(mid)} ${f(cU)} ${f(R[0])} ${f(R[1])}`;
    const innerB = `Q${f(mid)} ${f(cB)} ${f(L[0])} ${f(L[1])}`;
    const uH = hw0 * (lipped ? 0.2 : 0.06), lH = hw0 * (lipped ? 0.27 : 0.1);
    const topY = Math.min(yT, cyC) - uH;
    const upper = `M${f(L[0])} ${f(L[1])} C${f(L[0] + hw * 0.25)} ${f(topY + uH * 0.35)} ${f(mid - hw * 0.5)} ${f(topY)} ` +
      `${f(mid - hw * 0.2)} ${f(topY)} Q${f(mid)} ${f(topY + uH * 0.3)} ${f(mid + hw * 0.2)} ${f(topY)} ` +
      `C${f(mid + hw * 0.5)} ${f(topY)} ${f(R[0] - hw * 0.25)} ${f(topY + uH * 0.35)} ${f(R[0])} ${f(R[1])} ` +
      `Q${f(mid)} ${f(cU)} ${f(L[0])} ${f(L[1])} Z`;
    const botY = yB + lH;
    const lower = `M${f(L[0])} ${f(L[1])} Q${f(mid)} ${f(cB)} ${f(R[0])} ${f(R[1])} ` +
      `C${f(R[0] - hw * 0.15)} ${f(botY - lH * 0.1)} ${f(mid + hw * 0.45)} ${f(botY + lH * 0.55)} ${f(mid)} ${f(botY + lH * 0.55)} ` +
      `C${f(mid - hw * 0.45)} ${f(botY + lH * 0.55)} ${f(L[0] + hw * 0.15)} ${f(botY - lH * 0.1)} ${f(L[0])} ${f(L[1])} Z`;
    upperLip.setAttribute("d", upper);
    lowerLip.setAttribute("d", lower);
    lipShine.setAttribute("d", `M${f(mid - hw * 0.32)} ${f(botY - lH * 0.15)} Q${f(mid)} ${f(botY + lH * 0.12)} ` +
      `${f(mid + hw * 0.32)} ${f(botY - lH * 0.15)} Q${f(mid)} ${f(botY - lH * 0.45)} ${f(mid - hw * 0.32)} ${f(botY - lH * 0.15)} Z`);
    const hole = `${innerU} ${innerB} Z`;
    clipMPath.setAttribute("d", hole);
    cavity.setAttribute("d", hole);
    const gap = yB - yT;
    const tw = hw * 1.3;
    const tTop = Math.min(cU, yT) - 4;
    teeth.setAttribute("x", f(mid - tw / 2)); teeth.setAttribute("width", f(tw));
    teeth.setAttribute("y", f(tTop)); teeth.setAttribute("height", f(Math.max(0, yT - tTop + gap * 0.3)));
    tongue.setAttribute("cx", f(mid)); tongue.setAttribute("cy", f(yB + gap * 0.18));
    tongue.setAttribute("rx", f(hw * 0.55)); tongue.setAttribute("ry", f(Math.max(1, gap * 0.38)));
    edge.setAttribute("d", hole);
    edge.setAttribute("opacity", f(clamp(op * 6, 0, 1)));
    seam.setAttribute("d", innerU);
    seam.setAttribute("stroke-width", f(4.6 - op * 1.6));
    dotL.setAttribute("cx", f(L[0] - 1.5)); dotL.setAttribute("cy", f(L[1] - 1.2 - smile * 2));
    dotR.setAttribute("cx", f(R[0] + 1.5)); dotR.setAttribute("cy", f(R[1] - 1.2 - smile * 2));
    const uw = hw * (lipped ? 0.42 : 0.5);
    const uy = botY + (lipped ? lH * 0.95 : hw0 * 0.32);
    under.setAttribute("d", `M${f(mid - uw)} ${f(uy)} Q${f(mid)} ${f(uy + 4)} ${f(mid + uw)} ${f(uy)}`);

    // thought dots
    const th = clamp(p.think, 0, 1);
    dots.setAttribute("opacity", f(th));
    const tt = (performance.now() - t0) / 1000;
    dotEls.forEach((d, k) => d.setAttribute("opacity", f(0.45 + 0.55 * (0.5 + 0.5 * Math.sin(tt * 4 - k * 0.9)))));
  }

  apply(REST);
  return { svg, apply, dispose: () => svg.remove() };
}
