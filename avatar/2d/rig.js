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

  // blush (smiling): soft radial fade so happy expressions never show hard-edged ovals
  const gBlush = el("radialGradient", { id: `${id}-blush`, cx: 0.5, cy: 0.5, r: 0.5 }, defs);
  const blushCol = mix(col.lips, "#ff8a8a", 0.35);
  el("stop", { offset: 0, "stop-color": blushCol, "stop-opacity": 0.6 }, gBlush);
  el("stop", { offset: 0.65, "stop-color": blushCol, "stop-opacity": 0.22 }, gBlush);
  el("stop", { offset: 1, "stop-color": blushCol, "stop-opacity": 0 }, gBlush);
  const blush = el("g", { opacity: 0 }, person);
  for (const e of eyes) {
    el("ellipse", { cx: e.cx + (e.cx < faceCx ? -6 : 6), cy: e.cy + e.ry * 2.7, rx: e.rx * 0.95, ry: e.ry * 0.6,
                    fill: `url(#${id}-blush)` }, blush);
  }

  // brows
  const brows = a.brows.map((b, i) => {
    const g = el("g", {}, person);
    image(g, i === 0 ? c.art.browL : c.art.browR, b.x, b.y, b.w, b.h);
    return { g, inner: i === 0 ? b.x + b.w : b.x, cy: b.y + b.h / 2, side: i === 0 ? -1 : 1 };
  });

  // the mouth, centred on the lips' seam; lip thickness scales with face size (eye spacing), not raw mouth width
  const faceScale = Math.abs(eyes[1].cx - eyes[0].cx) / 145;
  const lipped = dist(col.lips, col.skin) > 28;               // Luca: subtle natural tint, no lipstick
  const lowerCol = lipped ? col.lower : mix(col.skin, "#c97d6b", 0.24);
  // Lea's upper lip sampled close to skin in anchors.js: derive a warm slightly deeper shade so it stays visible
  const upperCol = lipped
    ? (dist(col.upper, col.skin) < 22 ? mix(col.lower, col.line, 0.14) : col.upper)
    : mix(col.skin, "#b87462", 0.18);
  const lipRim = lipped ? mix(lowerCol, col.line, 0.4) : mix(col.skin, col.line, 0.3);
  const cavityCol = mix(col.line, "#4a141c", 0.55);
  const tongueCol = mix("#d46e74", lowerCol, 0.22);

  const mouth = el("g", { transform: `translate(${f(m.cx)} ${f(m.cy)})` }, person);
  const upperLip = el("path", {
    fill: upperCol, "fill-opacity": lipped ? 1 : 0,
    stroke: lipped ? lipRim : "none", "stroke-width": f(1.3 * faceScale), "stroke-opacity": 0.5,
    "stroke-linejoin": "round",
  }, mouth);
  const lowerLip = el("path", {
    fill: lowerCol, "fill-opacity": lipped ? 1 : 0,
    stroke: lipped ? lipRim : "none", "stroke-width": f(1.3 * faceScale), "stroke-opacity": 0.5,
    "stroke-linejoin": "round",
  }, mouth);
  const lipShine = el("path", { fill: "#fff", opacity: lipped ? 0.2 : 0 }, mouth);
  const clipM = el("clipPath", { id: `${id}-m` }, defs);
  const clipMPath = el("path", {}, clipM);
  const inside = el("g", { "clip-path": `url(#${id}-m)` }, mouth);
  const cavity = el("path", { fill: cavityCol }, inside);
  const tongue = el("path", { fill: tongueCol }, inside);
  const teeth = el("path", { fill: "#fbf7f2", stroke: "#dfd4ca", "stroke-width": f(1.1 * faceScale) }, inside);
  const edge = el("path", {
    fill: "none", stroke: col.line, "stroke-width": f(2.3 * faceScale),
    "stroke-linejoin": "round", "stroke-linecap": "round",
  }, mouth);
  const seam = el("path", {
    fill: "none", stroke: col.line, "stroke-width": f(2.5 * faceScale), "stroke-linecap": "round",
  }, mouth);
  const under = el("path", {
    fill: "none", stroke: lipped ? mix(lowerCol, col.line, 0.45) : mix(col.skin, col.line, 0.38),
    "stroke-width": f(2.0 * faceScale), "stroke-linecap": "round",
  }, mouth);

  // no coloured lips (Luca): the sheet draws a line and, under it, a small separate lower lip with a dark top
  // edge (art/prepare.py measures it: `mouth.lip`); drawn here so it moves down with the jaw
  const lipC = m.lip && !lipped ? el("path", { fill: col.lower }, mouth) : null;
  const lipCEdge = lipC ? el("path", { fill: "none", stroke: col.line, "stroke-width": f(2.4 * faceScale),
                                       "stroke-linecap": "round" }, mouth) : null;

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

    // the mouth: corners (wide, round, smile, side), opening (upper lip lifts less than lower drops)
    const hw0 = m.w / 2;
    const round = clamp(p.round, 0, 1), wide = clamp(p.wide, 0.6, 1.3), smile = clamp(p.smile, -1, 1);
    const op = clamp(p.open, 0, 1);
    // keep closed width faithful to each portrait; gently normalise wide mouths when open so aa/E don't look stretched
    const openHwBase = hw0 + (50 * faceScale - hw0) * op * 0.45;
    const hw = openHwBase * (0.86 + 0.14 * wide) * (1 - 0.5 * round) * (1 + 0.04 * smile);
    const mid = clamp(p.mouthSide, -1, 1) * hw0 * 0.12;
    // the portrait's own curve (its corners sit higher than the middle), then the smile: a gentle lift, a clearer
    // dip on concern
    const cyC = -(m.curve ?? 0) * 0.85 * (1 - 0.5 * op) * (smile < 0 ? 0.4 : 1)
      - smile * (smile >= 0 ? 6.5 : 10) * faceScale;
    const Hm = 45 * faceScale;                                 // full open height, proportional to face size
    const sag = smile * 3.8 * faceScale * (1 - op);            // closed smile dips softly below the corners
    const yT = -op * Hm * (0.19 + 0.2 * round) + sag;
    const yB = op * Hm * (0.65 + 0.16 * round) + sag;
    const Lx = mid - hw, Rx = mid + hw;

    // cubic Bézier cavity contour: crisp corners when wide, true rounded oval when round -> 1 (O / U)
    const kx = 0.28 * (1 - 0.62 * round);
    const kyU = 0.35 + 0.52 * round, kyB = 0.48 + 0.4 * round;
    const mx = 0.42 + 0.18 * round;
    const uCtrlY = cyC + (yT - cyC) * kyU, bCtrlY = cyC + (yB - cyC) * kyB;
    const innerU = `M${f(Lx)} ${f(cyC)} ` +
      `C${f(Lx + hw * kx)} ${f(uCtrlY)} ${f(mid - hw * mx)} ${f(yT)} ${f(mid)} ${f(yT)} ` +
      `C${f(mid + hw * mx)} ${f(yT)} ${f(Rx - hw * kx)} ${f(uCtrlY)} ${f(Rx)} ${f(cyC)}`;
    const innerURev = `C${f(Rx - hw * kx)} ${f(uCtrlY)} ${f(mid + hw * mx)} ${f(yT)} ${f(mid)} ${f(yT)} ` +
      `C${f(mid - hw * mx)} ${f(yT)} ${f(Lx + hw * kx)} ${f(uCtrlY)} ${f(Lx)} ${f(cyC)}`;
    const innerB = `C${f(Rx - hw * kx)} ${f(bCtrlY)} ${f(mid + hw * mx)} ${f(yB)} ${f(mid)} ${f(yB)} ` +
      `C${f(mid - hw * mx)} ${f(yB)} ${f(Lx + hw * kx)} ${f(bCtrlY)} ${f(Lx)} ${f(cyC)}`;
    const innerBFwd = `M${f(Lx)} ${f(cyC)} ` +
      `C${f(Lx + hw * kx)} ${f(bCtrlY)} ${f(mid - hw * mx)} ${f(yB)} ${f(mid)} ${f(yB)} ` +
      `C${f(mid + hw * mx)} ${f(yB)} ${f(Rx - hw * kx)} ${f(bCtrlY)} ${f(Rx)} ${f(cyC)}`;

    // lips compress slightly as the mouth stretches open, staying proportional to faceScale
    const uH = (lipped ? 10.2 : 5.2) * faceScale * (1 - 0.18 * op) * (1 + 0.12 * round);
    const lH = (lipped ? 13.5 : 7.5) * faceScale * (1 - 0.18 * op) * (1 + 0.12 * round);
    const topY = Math.min(yT - uH, cyC - uH * 0.25);
    const bowY = topY + uH * (0.24 - 0.16 * round);
    const upper = `M${f(Lx)} ${f(cyC)} ` +
      `C${f(Lx + hw * 0.22)} ${f(topY + uH * 0.4)} ${f(mid - hw * 0.44)} ${f(topY)} ${f(mid - hw * 0.18)} ${f(topY)} ` +
      `Q${f(mid)} ${f(bowY)} ${f(mid + hw * 0.18)} ${f(topY)} ` +
      `C${f(mid + hw * 0.44)} ${f(topY)} ${f(Rx - hw * 0.22)} ${f(topY + uH * 0.4)} ${f(Rx)} ${f(cyC)} ` +
      `${innerURev} Z`;
    const botY = yB + lH;
    const lower = `${innerBFwd} ` +
      `C${f(Rx - hw * 0.18)} ${f(cyC + (botY - cyC) * 0.68)} ${f(mid + hw * 0.5)} ${f(botY)} ${f(mid)} ${f(botY)} ` +
      `C${f(mid - hw * 0.5)} ${f(botY)} ${f(Lx + hw * 0.18)} ${f(cyC + (botY - cyC) * 0.68)} ${f(Lx)} ${f(cyC)} Z`;
    upperLip.setAttribute("d", upper);
    lowerLip.setAttribute("d", lower);

    // subtle shine centred inside the lower lip
    const shY = yB + lH * 0.52, shW = hw * 0.28, shH = lH * 0.18;
    lipShine.setAttribute("d", `M${f(mid - shW)} ${f(shY)} Q${f(mid)} ${f(shY + shH)} ${f(mid + shW)} ${f(shY)} ` +
      `Q${f(mid)} ${f(shY - shH)} ${f(mid - shW)} ${f(shY)} Z`);

    const hole = `${innerU} ${innerB} Z`;
    clipMPath.setAttribute("d", hole);
    cavity.setAttribute("d", hole);
    inside.setAttribute("opacity", f(clamp((op - 0.02) * 10, 0, 1)));

    // curved upper teeth (tucked away on rounded O/U shapes) and soft lower tongue
    const gap = Math.max(0, yB - yT);
    const tDrop = clamp(gap * 0.35, 0, 11.5 * faceScale);
    const tEdge = yT + tDrop * 0.72, tMid = yT + tDrop;
    teeth.setAttribute("d", `M${f(Lx - 6)} ${f(yT - 14)} L${f(Rx + 6)} ${f(yT - 14)} ` +
      `L${f(Rx + 6)} ${f(tEdge)} Q${f(mid)} ${f(tMid + 1.5 * faceScale)} ${f(Lx - 6)} ${f(tEdge)} Z`);
    teeth.setAttribute("opacity", f(clamp((op - 0.06) * 8, 0, 1) * clamp(1 - round * 0.9, 0, 1)));

    const tgY = yB - gap * 0.28, tgW = hw * 0.62;
    tongue.setAttribute("d", `M${f(mid - tgW)} ${f(yB + 12)} ` +
      `Q${f(mid - tgW * 0.45)} ${f(tgY - 2 * faceScale)} ${f(mid)} ${f(tgY + 1.2 * faceScale)} ` +
      `Q${f(mid + tgW * 0.45)} ${f(tgY - 2 * faceScale)} ${f(mid + tgW)} ${f(yB + 12)} Z`);
    tongue.setAttribute("opacity", f(clamp((op - 0.22) * 3.5, 0, 1)));

    // clean crossfade: delicate closed seam (smooth tangent at center, no V-kink on smile) -> opening outline
    const dip = clamp(1 - op * 12, 0, 1) * clamp(1 - Math.max(0, smile) * 2.2, 0, 1) * 1.1 * faceScale;
    const midY = yT + dip;
    const closedSeam = `M${f(Lx)} ${f(cyC)} ` +
      `C${f(Lx + hw * 0.28)} ${f(cyC + (midY - cyC) * 0.55)} ${f(mid - hw * 0.36)} ${f(midY)} ${f(mid)} ${f(midY)} ` +
      `C${f(mid + hw * 0.36)} ${f(midY)} ${f(Rx - hw * 0.28)} ${f(cyC + (midY - cyC) * 0.55)} ${f(Rx)} ${f(cyC)}`;
    seam.setAttribute("d", closedSeam);
    seam.setAttribute("opacity", f(clamp(1 - op * 7, 0, 1)));
    edge.setAttribute("d", hole);
    edge.setAttribute("opacity", f(clamp(op * 7, 0, 1)));

    // soft short under-lip shadow, fading as the chin stretches open
    const uw = hw * 0.32;
    const uy = botY + 3.5 * faceScale;
    under.setAttribute("d", `M${f(mid - uw)} ${f(uy)} Q${f(mid)} ${f(uy + 2.5 * faceScale)} ${f(mid + uw)} ${f(uy)}`);
    under.setAttribute("opacity", f(lipC ? 0 : (lipped ? 0.38 : 0.46) * (1 - 0.72 * op)));
    if (lipC) {
      const L2 = m.lip, chw = L2.hw * (1 - 0.25 * round) * (1 + 0.08 * wide - 0.08);
      // closed: the sheet's gap under the line; opening: the lip closes up under the opening's lower edge
      const top = yB + L2.dy * Math.max(0.12, 1 - op * 2.6) + op * 1.5 * faceScale, ch = L2.h * (1 - 0.15 * op);
      lipC.setAttribute("d", `M${f(mid - chw)} ${f(top)} Q${f(mid)} ${f(top + ch * 0.35)} ${f(mid + chw)} ${f(top)} ` +
        `Q${f(mid + chw * 0.55)} ${f(top + ch * 1.15)} ${f(mid)} ${f(top + ch * 1.15)} ` +
        `Q${f(mid - chw * 0.55)} ${f(top + ch * 1.15)} ${f(mid - chw)} ${f(top)} Z`);
      lipCEdge.setAttribute("opacity", f(clamp(1 - op * 4, 0, 1)));   // open: the opening's outline is its edge
      lipCEdge.setAttribute("d", `M${f(mid - chw * 0.92)} ${f(top + 0.6)} Q${f(mid)} ${f(top + ch * 0.35)} ${f(mid + chw * 0.92)} ${f(top + 0.6)}`);
    }

    // thought dots
    const th = clamp(p.think, 0, 1);
    dots.setAttribute("opacity", f(th));
    const tt = (performance.now() - t0) / 1000;
    dotEls.forEach((d, k) => d.setAttribute("opacity", f(0.45 + 0.55 * (0.5 + 0.5 * Math.sin(tt * 4 - k * 0.9)))));
  }

  apply(REST);
  return { svg, apply, dispose: () => svg.remove() };
}
