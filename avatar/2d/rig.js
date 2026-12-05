// The drawing: one character, full body, as layered SVG in a cartoon style (dark outline, cel shading), and
// `apply(p)` which poses it from a flat set of numbers: the face, the mouth, the head, the arms, the body, the
// camera. No animation here: avatar2d.js decides the numbers each frame.
//
// Coordinates: the head is centred on x = 200 (chin at y 266), the neck pivot at (200, 255), the feet at y 940.
// The camera (`zoom`) moves the viewBox from the full figure (0) to a shot down to the hips (1).

import { OUTLINE } from "./characters.js";

const SVG = "http://www.w3.org/2000/svg";
let uid = 0;

/** Neutral pose. Every number avatar2d.js may set; 0 is the rest value unless noted. */
export const REST = {
  headX: 0, headY: 0, headTilt: 0, headTurn: 0,    // px, px, degrees, -1..1 (left/right)
  bodyY: 0, breath: 0, shrug: 0, lean: 0, sway: 0, // px, -1..1, 0..1, 0..1, degrees (weight shift, about the feet)
  gazeX: 0, gazeY: 0,                              // -1..1
  eyeOpen: 1, cheek: 0,                            // 0 closed .. 1 open .. 1.3 wide; cheek 0..1 (smiling eyes)
  browL: 0, browR: 0, browInner: 0, browFurrow: 0, // raise -1..1 per side; inner up 0..1 (worry); furrow 0..1
  smile: 0.12, mouthSide: 0,                       // -1..1; -1..1 corner shift (thinking)
  open: 0, wide: 1, round: 0,                      // mouth: 0..1, 0.6..1.25, 0..1
  // arms: degrees added to the rest pose (hands loosely together in front). R = the arm on the viewer's right.
  // Shoulder: negative = the R arm swings out; positive = the L arm swings out. Elbow: relative to the upper arm.
  // avatar2d.js gives absolute targets and subtracts REST_ARM.
  armRs: 0, armRe: 0, armLs: 0, armLe: 0,
  handR: 0, handL: 0,                              // 0 relaxed, 1 open palm, 2 index finger
  think: 0,                                        // thought dots 0..1
  zoom: 0,                                         // camera: 0 full figure, 1 to the hips
};

// the rest pose of the arms (degrees, clockwise; shoulder from straight down, elbow relative to the upper arm):
// relaxed at the sides, a little bent, the hands beside the hips
export const REST_ARM = { Rs: -7, Re: 9, Ls: 7, Le: -9 };
const UPPER = 146, FORE = 132;
const SHOULDER_R = [266, 344], SHOULDER_L = [134, 344];

const VIEW_FULL = [-60, 0, 520, 960];
const VIEW_HIP = [30, 0, 340, 640];

const el = (tag, attrs = {}, parent) => {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  parent?.append(n);
  return n;
};
const f = (x) => Math.round(x * 100) / 100;
const line = (w = 2.4) => ({ stroke: OUTLINE, "stroke-width": w, "stroke-linejoin": "round", "stroke-linecap": "round" });
const soft = (col, w = 1.6, op = 0.55) => ({ fill: "none", stroke: col, "stroke-width": w, "stroke-linecap": "round", opacity: op });

// a deterministic random (the curls look the same on every load)
function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** a hex colour, lighter (amt > 0) or darker */
function shade(hex, amt) {
  const n = parseInt(hex.slice(1), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) =>
    Math.round(amt >= 0 ? v + (255 - v) * amt : v * (1 + amt)));
  return `#${ch.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

// --- defs ---------------------------------------------------------------------------------------------------

function defs(svg, c, id) {
  const d = el("defs", {}, svg);
  const lin = (name, stops, x2 = 0, y2 = 1) => {
    const g = el("linearGradient", { id: `${id}-${name}`, x1: 0, y1: 0, x2, y2 }, d);
    stops.forEach(([o, col]) => el("stop", { offset: o, "stop-color": col }, g));
  };
  lin("skin", [[0, c.skin], [0.7, c.skin], [1, c.skinShade]], 1, 0.25);
  lin("hair", [[0, c.hairLight], [0.6, c.hair], [1, c.hairDark]], 0.25, 1);
  lin("jacket", [[0, c.jacketLight], [0.35, c.jacket], [1, c.jacketDark]], 0.9, 0.5);
  lin("shirt", [[0, c.shirt], [1, c.shirtShade]], 0, 1);
  lin("leg", [[0, c.legwear], [1, shade(c.legwear, -0.25)]], 1, 0);
  const r = el("radialGradient", { id: `${id}-iris`, cx: 0.5, cy: 0.62, r: 0.62 }, d);
  el("stop", { offset: 0, "stop-color": shade(c.iris, 0.35) }, r);
  el("stop", { offset: 0.75, "stop-color": c.iris }, r);
  el("stop", { offset: 1, "stop-color": shade(c.iris, -0.4) }, r);
  const fl = el("radialGradient", { id: `${id}-floor`, cx: 0.5, cy: 0.5, r: 0.5 }, d);
  el("stop", { offset: 0, "stop-color": "#000", "stop-opacity": 0.22 }, fl);
  el("stop", { offset: 1, "stop-color": "#000", "stop-opacity": 0 }, fl);
  if (c.stubble) {
    const pat = el("pattern", { id: `${id}-stubble`, width: 4, height: 4, patternUnits: "userSpaceOnUse" }, d);
    el("rect", { width: 4, height: 4, fill: c.stubble, opacity: 0.18 }, pat);
    el("circle", { cx: 1, cy: 1, r: 0.7, fill: c.stubble, opacity: 0.7 }, pat);
    el("circle", { cx: 3, cy: 3, r: 0.6, fill: c.stubble, opacity: 0.5 }, pat);
  }
  return d;
}

// --- hair ---------------------------------------------------------------------------------------------------

/** a scalloped (curly) outline along an ellipse arc, as a path */
function curlyPath(cx, cy, rx, ry, a0, a1, n, bump, rand) {
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const a = a0 + ((a1 - a0) * i) / n;
    const j = 1 + (rand() - 0.5) * 0.08;
    pts.push([cx + rx * j * Math.cos(a), cy + ry * j * Math.sin(a), a]);
  }
  let d = `M${f(pts[0][0])},${f(pts[0][1])}`;
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1], [x1, y1, a] = pts[i];
    const am = a - (a1 - a0) / n / 2;
    const b = bump * (0.7 + rand() * 0.6);
    const mx = (x0 + x1) / 2 + b * Math.cos(am), my = (y0 + y1) / 2 + b * Math.sin(am);
    d += ` Q${f(mx)},${f(my)} ${f(x1)},${f(y1)}`;
  }
  return d;
}

function hairBack(g, c, id) {
  const fill = `url(#${id}-hair)`;
  if (c.hairStyle === "bun") {
    el("path", { d: "M134,204 C118,140 142,84 200,80 C260,84 284,140 268,204 C262,172 256,152 246,142 L156,142 C146,152 140,172 134,204 Z", fill, ...line() }, g);
    // the bun, high on the head, with a few swirls and a flyaway
    el("path", { d: "M164,70 C158,40 182,22 204,24 C230,24 246,44 240,68 C236,86 214,94 200,92 C182,92 166,86 164,70 Z", fill, ...line() }, g);
    el("path", { d: "M176,58 C180,38 212,32 226,50", ...soft(c.hairDark, 2.2, 0.8) }, g);
    el("path", { d: "M174,72 C188,84 214,84 230,70", ...soft(c.hairDark, 2.2, 0.7) }, g);
    el("path", { d: "M188,44 C200,38 214,42 218,54", ...soft(c.hairLight, 2.4, 0.8) }, g);
    el("path", { d: "M178,34 C170,26 170,16 178,10", fill: "none", ...line(2) }, g);
  } else if (c.hairStyle === "curls") {
    const rand = rng(7);
    const d = curlyPath(200, 196, 122, 148, Math.PI * 0.64, Math.PI * 2.36, 26, 15, rand) + " C246,352 154,352 142,333 Z";
    el("path", { d, fill, ...line() }, g);
    // curl strokes over the mass
    const r2 = rng(11);
    for (let i = 0; i < 34; i++) {
      const a = Math.PI * (0.7 + r2() * 1.6), rr = 0.55 + r2() * 0.4;
      const x = 200 + 118 * rr * Math.cos(a), y = 196 + 142 * rr * Math.sin(a);
      if (Math.abs(x - 200) < 62 && y > 120 && y < 300) continue;     // not over the face
      const cr = 6 + r2() * 4;
      el("path", { d: `M${f(x - cr)},${f(y)} a${f(cr)},${f(cr)} 0 1 1 ${f(cr * 1.4)},${f(cr * 0.9)}`,
                   ...soft(r2() < 0.6 ? c.hairDark : c.hairLight, 2.4, 0.8) }, g);
    }
  } else {
    el("path", { d: "M138,194 C126,130 156,86 200,84 C246,84 276,130 264,194 C260,170 256,152 248,144 L152,144 C146,152 142,170 138,194 Z", fill, ...line() }, g);
  }
}

function hairFront(g, c, id) {
  const fill = `url(#${id}-hair)`;
  if (c.hairStyle === "bun") {
    // pulled back over the top, the hairline showing on the right
    el("path", { d: "M138,190 C130,132 158,92 204,90 C246,90 272,122 268,176 C264,156 256,140 244,130 C228,118 210,112 196,112 C176,114 158,128 148,150 C142,164 140,176 138,190 Z", fill, ...line() }, g);
    // the side-swept fringe on the left
    el("path", { d: "M206,94 C178,96 150,116 142,152 C138,172 142,194 152,210 C154,186 160,164 174,148 C190,132 206,124 222,108 Z", fill, ...line() }, g);
    el("path", { d: "M196,104 C176,114 160,134 154,164", ...soft(c.hairDark, 2, 0.7) }, g);
    el("path", { d: "M208,106 C188,120 172,140 164,170", ...soft(c.hairLight, 2.2, 0.7) }, g);
    el("path", { d: "M214,98 C236,100 254,116 262,140", ...soft(c.hairDark, 2, 0.6) }, g);
    // loose strands beside the face
    for (const d of ["M144,196 C136,220 142,240 150,252 C156,262 150,274 142,278", "M262,186 C270,210 264,232 258,244 C252,256 258,268 264,272"]) {
      el("path", { d, fill: "none", ...line(5.4) }, g);
      el("path", { d, fill: "none", stroke: c.hair, "stroke-width": 2.6, "stroke-linecap": "round" }, g);
    }
  } else if (c.hairStyle === "curls") {
    el("path", {
      d: "M122,306 C106,246 110,166 134,124 C152,94 182,82 200,84 C218,82 248,94 266,124 C290,166 294,246 278,306 " +
         "C266,276 262,246 262,214 C260,172 250,142 232,124 C222,116 210,110 200,104 C190,110 178,116 168,124 " +
         "C150,142 140,172 138,214 C138,246 134,276 122,306 Z", fill,
    }, g);
    // only the hairline is drawn: the outer edge melts into the curls behind
    el("path", { d: "M128,300 C134,276 138,246 138,214 C140,172 150,142 168,124 C178,116 190,110 200,104 C210,110 222,116 232,124 " +
                    "C250,142 260,172 262,214 C262,246 266,276 272,300", fill: "none", ...line() }, g);
    // curl arcs along the sides of the face
    const r = rng(23);
    for (let i = 0; i < 14; i++) {
      const left = i % 2 === 0, k = (Math.floor(i / 2) + r() * 0.6) / 7;
      const y = 112 + k * 180, x = left ? 120 + (y < 150 ? 26 : 2) + r() * 6 : 280 - (y < 150 ? 26 : 2) - r() * 6;
      const rr = 6 + r() * 3;
      el("path", { d: `M${f(x - rr)},${f(y)} a${f(rr)},${f(rr)} 0 1 1 ${f(rr * 1.4)},${f(rr * 0.9)}`,
                   ...soft(r() < 0.55 ? c.hairDark : c.hairLight, 2.4, 0.85) }, g);
    }
    el("path", { d: "M200,104 C196,96 196,92 200,90", ...soft(c.hairDark, 2, 0.8) }, g);
    el("path", { d: "M168,112 C180,102 192,98 200,100 M232,112 C220,102 208,98 200,100", ...soft(c.hairLight, 2.4, 0.7) }, g);
  } else {
    // short, textured, swept up to the right
    el("path", {
      d: "M140,182 C134,146 140,118 156,102 C150,92 156,82 166,82 C170,72 182,68 192,72 C200,62 216,62 224,70 " +
         "C236,64 252,70 254,82 C266,86 272,100 268,114 C272,136 270,158 264,180 C260,160 254,146 246,138 " +
         "C228,128 210,128 192,126 C176,124 162,130 154,142 C146,154 142,168 140,182 Z",
      fill, ...line(),
    }, g);
    el("path", { d: "M170,96 C184,90 200,94 210,100 M196,82 C212,84 228,92 236,104 M224,76 C240,82 252,96 256,112", ...soft(c.hairLight, 2.2, 0.75) }, g);
    el("path", { d: "M160,118 C176,108 196,108 214,114", ...soft(c.hairDark, 2, 0.7) }, g);
    // short sideburns
    el("path", { d: "M140,170 L140,198 L146,196 L146,168 Z M262,168 L262,196 L256,194 L256,166 Z", fill: c.hair, opacity: 0.85 }, g);
  }
}

// --- body ---------------------------------------------------------------------------------------------------

function legs(g, c, id) {
  const fill = `url(#${id}-leg)`;
  if (c.lower === "skirt") {
    // legs and shoes, then a pencil skirt to the knee
    for (const s of [-1, 1]) {
      const x = 200 + s * 21;
      el("path", { d: `M${x - 15},740 C${x - 15},800 ${x - 10},860 ${x - 7},905 L${x + 7},905 C${x + 10},860 ${x + 14},800 ${x + 15},740 Z`, fill: c.skin, ...line() }, g);
      el("path", { d: `M${x - 8},900 C${x - 10},920 ${x - 6 + s * 6},936 ${x + s * 18},938 C${x + s * 28},938 ${x + s * 28},926 ${x + s * 18},918 L${x + 8},900 Z`, fill: c.shoes, ...line() }, g);
    }
    el("path", { d: "M140,590 L260,590 C262,650 258,710 252,768 L148,768 C142,710 138,650 140,590 Z", fill, ...line() }, g);
    el("path", { d: "M200,712 L200,768", ...soft(OUTLINE, 2, 0.6) }, g);
  } else {
    const male = c.gender === "male";
    const w = male ? 27 : 24;
    el("path", { d: `M${200 - (male ? 53 : 47)},596 L${200 + (male ? 53 : 47)},596 L${200 + (male ? 50 : 44)},668 L200,676 L${200 - (male ? 50 : 44)},668 Z`, fill, ...line() }, g);
    for (const s of [-1, 1]) {
      const x = 200 + s * (male ? 26 : 23);
      el("path", { d: `M${x - w},596 C${x - w},700 ${x - w + 4},820 ${x - w + 6},912 L${x + w - 6},912 C${x + w - 4},820 ${x + w},700 ${x + w},596 Z`, fill, ...line() }, g);
      el("path", { d: `M${x + s * 2},640 C${x + s * 4},740 ${x + s * 2},840 ${x},906`, ...soft(OUTLINE, 1.4, 0.35) }, g);
      el("path", { d: `M${x - w + 4},906 C${x - w + 2},924 ${x - w + 6},938 ${x + s * 12},940 C${x + s * 38},940 ${x + s * 40},926 ${x + w - 4},912 Z`, fill: c.shoes, ...line() }, g);
    }
  }
}

function neck(g, c) {
  el("path", { d: "M182,232 L182,304 C192,314 208,314 218,304 L218,232 Z", fill: c.skinShade, ...line() }, g);
  el("path", { d: "M184,276 L184,304 C194,310 206,310 216,304 L216,276 C206,284 194,284 184,276 Z", fill: c.skin }, g);
  el("path", { d: "M194,298 C198,302 202,302 206,298", ...soft(c.skinShade, 1.6, 0.9) }, g);
}

function torso(g, c, id) {
  const jacket = `url(#${id}-jacket)`;
  // the shirt or top seen in the opening, behind the jacket
  if (c.top === "vneck") {
    el("path", { d: "M170,300 L230,300 L226,470 L174,470 Z", fill: c.skin }, g);
    el("path", { d: "M170,304 L200,412 L230,304 L236,470 L164,470 Z", fill: `url(#${id}-shirt)`, ...line() }, g);
  } else if (c.top === "crew") {
    el("path", { d: "M166,312 C178,322 222,322 234,312 L234,470 L166,470 Z", fill: `url(#${id}-shirt)`, ...line() }, g);
  } else {
    el("path", { d: "M164,306 L236,306 L236,470 L164,470 Z", fill: `url(#${id}-shirt)`, ...line() }, g);
  }
  // the jacket body, its hem over the hips
  el("path", {
    d: "M182,298 C160,308 134,316 122,330 C108,346 104,376 108,404 L136,520 C134,556 132,590 134,616 " +
       "C160,624 240,624 266,616 C268,590 266,556 264,520 L292,404 C296,376 292,346 278,330 C266,316 240,308 218,298 " +
       "L214,300 L200,470 L186,300 Z",
    fill: jacket, ...line(),
  }, g);
  // the closing line, a button, the pockets
  el("path", { d: "M200,470 L202,616", ...soft(OUTLINE, 2, 0.7) }, g);
  el("circle", { cx: 204, cy: 500, r: 4.2, fill: c.jacketDark, ...line(1.4) }, g);
  el("path", { d: "M146,560 L184,558 M216,558 L254,560", ...soft(OUTLINE, 1.8, 0.6) }, g);
  // the shirt collar (Luca): open, points over the lapels, buttons down the placket
  if (c.top === "shirt") {
    el("path", { d: "M182,296 L168,330 L194,346 L200,322 Z", fill: c.shirt, ...line() }, g);
    el("path", { d: "M218,296 L232,330 L206,346 L200,322 Z", fill: c.shirt, ...line() }, g);
    el("path", { d: "M186,300 C192,312 208,312 214,300 L200,324 Z", fill: c.skin, ...line(1.8) }, g);
    for (const y of [372, 418, 460]) el("circle", { cx: 200, cy: y, r: 3, fill: "#fff", ...line(1.2) }, g);
  }
  // notch lapels
  const lap = c.lapel ?? c.jacketDark;
  el("path", { d: "M186,298 C174,308 164,322 158,340 L146,356 L168,366 L200,472 C194,420 188,364 192,318 Z", fill: lap, ...line() }, g);
  el("path", { d: "M214,298 C226,308 236,322 242,340 L254,356 L232,366 L200,472 C206,420 212,364 208,318 Z", fill: lap, ...line() }, g);
  if (!c.lapel) {
    el("path", { d: "M160,346 L174,362", ...soft(c.jacketLight, 2, 0.8) }, g);
    el("path", { d: "M240,346 L226,362", ...soft(c.jacketLight, 2, 0.8) }, g);
  }
  // the pin on the lapel
  el("circle", { cx: 238, cy: 398, r: 5.5, fill: c.accent, ...line(1.6) }, g);
  el("circle", { cx: 236.5, cy: 396.5, r: 1.6, fill: "#fff", opacity: 0.8 }, g);
}

/** one arm: shoulder group > upper sleeve, elbow group > forearm, cuff, hand (3 poses) */
function arm(g, c, id, side) {
  const jacket = `url(#${id}-jacket)`;
  const sh = el("g", {}, g);
  el("path", { d: `M-17,-10 C-20,40 -18,110 -15,${UPPER + 2} L15,${UPPER + 2} C18,110 20,40 17,-10 C10,-20 -10,-20 -17,-10 Z`, fill: jacket, ...line() }, sh);
  el("path", { d: `M${side * 8},20 C${side * 10},70 ${side * 9},110 ${side * 6},${UPPER - 10}`, ...soft(c.jacketDark, 2, 0.5) }, sh);
  const elbow = el("g", { transform: `translate(0 ${UPPER})` }, sh);
  const fore = el("g", {}, elbow);
  el("circle", { cx: 0, cy: 0, r: 15, fill: jacket, ...line() }, fore);
  el("path", { d: `M-15,0 C-15,40 -14,90 -13,${FORE - 8} L13,${FORE - 8} C14,90 15,40 15,0 Z`, fill: jacket }, fore);
  el("path", { d: `M-15,2 C-15,40 -14,90 -13,${FORE - 8} M15,2 C15,40 14,90 13,${FORE - 8}`, fill: "none", ...line() }, fore);
  el("rect", { x: -13, y: FORE - 10, width: 26, height: 10, rx: 3, fill: c.shirt, ...line(1.8) }, fore);
  // hands, fingers along the forearm (away from the elbow); the thumb towards the body when relaxed
  const t = -side;
  const skin = { fill: c.skin, ...line(2) };
  const relaxed = el("g", {}, fore);
  el("path", { d: `M-13,${FORE} C-16,${FORE + 22} -12,${FORE + 40} 0,${FORE + 44} C12,${FORE + 40} 16,${FORE + 22} 13,${FORE} Z`, ...skin }, relaxed);
  el("path", { d: `M${t * 12},${FORE + 6} C${t * 20},${FORE + 14} ${t * 20},${FORE + 26} ${t * 12},${FORE + 30}`, ...skin }, relaxed);
  el("path", { d: `M-5,${FORE + 26} L-5,${FORE + 38} M3,${FORE + 27} L3,${FORE + 39}`, ...soft(c.skinShade, 1.4, 0.9) }, relaxed);
  const open = el("g", {}, fore);
  el("rect", { x: -15, y: FORE - 2, width: 30, height: 34, rx: 11, ...skin }, open);
  [[-15, 30], [-7, 36], [1, 35], [9, 28]].forEach(([x, len]) =>
    el("rect", { x, y: FORE + 22, width: 7.6, height: len, rx: 3.8, ...skin }, open));
  el("rect", { x: t > 0 ? 12 : -21, y: FORE + 2, width: 9, height: 26, rx: 4.5, transform: `rotate(${-t * 28} ${t * 14} ${FORE + 6})`, ...skin }, open);
  const index = el("g", {}, fore);
  el("rect", { x: -15, y: FORE - 2, width: 30, height: 36, rx: 12, ...skin }, index);
  el("rect", { x: t > 0 ? 6 : -14, y: FORE + 24, width: 8.5, height: 44, rx: 4.25, ...skin }, index);
  el("path", { d: `M-12,${FORE + 30} C-6,${FORE + 36} 2,${FORE + 36} ${t > 0 ? 4 : 8},${FORE + 30}`, ...soft(c.skinShade, 1.6, 1) }, index);
  return { sh, fore, hands: [relaxed, open, index] };
}

// --- face ---------------------------------------------------------------------------------------------------

function eye(g, c, id, cx, side) {
  const cy = 184, rx = 15, ry = c.lashes ? 10.5 : 9.5;
  const s = side === "L" ? -1 : 1;
  const shape = `M${cx - rx},${cy + 1} C${cx - rx * 0.55},${cy - ry * 1.3} ${cx + rx * 0.55},${cy - ry * 1.3} ${cx + rx},${cy + 1} ` +
                `C${cx + rx * 0.5},${cy + ry * 1.1} ${cx - rx * 0.5},${cy + ry * 1.1} ${cx - rx},${cy + 1} Z`;
  const clip = el("clipPath", { id: `${id}-eye${side}` }, g);
  el("path", { d: shape }, clip);
  // the crease above
  el("path", { d: `M${cx - rx * 0.8},${cy - ry - 4} C${cx - rx * 0.3},${cy - ry - 9} ${cx + rx * 0.4},${cy - ry - 9} ${cx + rx * 0.9},${cy - ry - 3}`, ...soft(c.skinShade, 1.6, 0.9) }, g);
  const e = el("g", { "clip-path": `url(#${id}-eye${side})` }, g);
  el("path", { d: shape, fill: "#fdfdfd" }, e);
  const iris = el("g", {}, e);
  el("circle", { cx, cy: cy + 0.5, r: 8.8, fill: `url(#${id}-iris)`, stroke: shade(c.iris, -0.55), "stroke-width": 1.2 }, iris);
  el("circle", { cx, cy: cy + 0.5, r: 4.2, fill: "#16100e" }, iris);
  el("circle", { cx: cx + 3, cy: cy - 2.5, r: 2.6, fill: "#fff" }, iris);
  el("circle", { cx: cx - 3, cy: cy + 3.5, r: 1.1, fill: "#fff", opacity: 0.8 }, iris);
  // eyelids slide in from above (blink) and below (smiling eyes)
  const upper = el("ellipse", { cx, cy: cy - ry - 14, rx: rx + 5, ry: 14, fill: c.skin }, e);
  const lower = el("ellipse", { cx, cy: cy + ry + 15, rx: rx + 5, ry: 14, fill: c.skin }, e);
  // the lash line (liner), with a wing for the women; it follows the upper lid
  const lash = el("g", {}, g);
  el("path", {
    d: `M${cx - rx - 1},${cy + 1.5} C${cx - rx * 0.55},${cy - ry * 1.32} ${cx + rx * 0.55},${cy - ry * 1.32} ${cx + rx + 1},${cy + 1.5}`,
    fill: "none", stroke: "#1d1412", "stroke-width": c.lashes ? 3.4 : 2.6, "stroke-linecap": "round",
  }, lash);
  if (c.lashes) el("path", { d: `M${cx + s * (rx - 1)},${cy - 1} l${s * 6},${-4.5}`, stroke: "#1d1412", "stroke-width": 2.6, "stroke-linecap": "round" }, lash);
  el("path", { d: `M${cx - rx * 0.75},${cy + ry * 0.92} C${cx - rx * 0.3},${cy + ry * 1.15} ${cx + rx * 0.3},${cy + ry * 1.15} ${cx + rx * 0.75},${cy + ry * 0.92}`, ...soft(c.skinShade, 1.4, 0.9) }, g);
  return { iris, upper, lower, lash, ry };
}

function brow(g, c, cx, side) {
  const s = side === "L" ? -1 : 1;
  const b = el("g", {}, g);
  const thick = c.gender === "male" ? 4.6 : 3.2;
  // a filled, tapered brow: thick at the inner end
  el("path", {
    d: `M${cx - s * 13},${170 + thick} C${cx - s * 4},${161} ${cx + s * 6},${158} ${cx + s * 16},${163} ` +
       `C${cx + s * 6},${161 - thick * 0.2} ${cx - s * 4},${163 - thick} ${cx - s * 13},${170 - thick * 0.4} Z`,
    fill: c.brow, stroke: c.brow, "stroke-width": 1.2, "stroke-linejoin": "round",
  }, b);
  return b;
}

// --- the mouth: one parametric shape ------------------------------------------------------------------------

const MCX = 200, MCY = 238;

function mouthGeometry(p) {
  const open = Math.max(0, Math.min(1, p.open));
  const round = Math.max(0, Math.min(1, p.round));
  const w = 17 * p.wide * (1 - 0.42 * round);
  const lift = p.smile * 5;
  const side = p.mouthSide * 4;
  const lx = MCX - w + side, rx = MCX + w + side, ly = MCY - lift + p.mouthSide * 1.5, ry = MCY - lift - p.mouthSide * 1.5;
  const cx = MCX + side;
  const up = open * 4 + round * open * 2.5;
  const dn = open * 16 + round * open * 2;
  const bow = p.smile * 3;
  const top = MCY + bow - up, bot = MCY + bow * 1.15 + dn + 0.8;
  const inner = `M${f(lx)},${f(ly)} C${f(cx - w * 0.5)},${f(top)} ${f(cx + w * 0.5)},${f(top)} ${f(rx)},${f(ry)} ` +
                `C${f(cx + w * 0.55)},${f(bot)} ${f(cx - w * 0.55)},${f(bot)} ${f(lx)},${f(ly)} Z`;
  const mline = `M${f(lx)},${f(ly)} C${f(cx - w * 0.5)},${f(top + 0.4)} ${f(cx + w * 0.5)},${f(top + 0.4)} ${f(rx)},${f(ry)}`;
  const ut = top - 4, lb = bot + 5.5;
  const outer = `M${f(lx - 1.5)},${f(ly)} C${f(cx - w * 0.6)},${f(ut)} ${f(cx - 4)},${f(ut - 1.4)} ${f(cx)},${f(ut + 0.8)} ` +
                `C${f(cx + 4)},${f(ut - 1.4)} ${f(cx + w * 0.6)},${f(ut)} ${f(rx + 1.5)},${f(ry)} ` +
                `C${f(cx + w * 0.6)},${f(lb)} ${f(cx - w * 0.6)},${f(lb)} ${f(lx - 1.5)},${f(ly)} Z`;
  const teethH = Math.min(6, (bot - top) * 0.42);
  return { inner, mline, outer, open, w, cx, top, bot, lx, rx, ly, ry, teethH };
}

// --- the whole character ------------------------------------------------------------------------------------

/** Draws character `c` (characters.js) into `container`; returns { svg, apply(p), dispose() }. */
export function buildRig(container, c) {
  const id = `a2d${++uid}`;
  const svg = el("svg", { viewBox: VIEW_FULL.join(" "), class: "a2d", role: "img", "aria-label": c.name, preserveAspectRatio: "xMidYMax meet" });
  defs(svg, c, id);
  const floor = el("ellipse", { cx: 200, cy: 940, rx: 110, ry: 14, fill: `url(#${id}-floor)` }, svg);

  const root = el("g", {}, svg);            // sway about the feet
  const headBack = el("g", {}, root);       // hair behind the head and the shoulders
  hairBack(headBack, c, id);
  const lower = el("g", {}, root);
  legs(lower, c, id);
  const body = el("g", {}, root);           // neck, torso, arms: breathing, shrug
  neck(body, c);
  torso(body, c, id);
  const armL = arm(body, c, id, -1), armR = arm(body, c, id, 1);

  const head = el("g", {}, root);
  const ears = el("g", {}, head);
  for (const x of [137, 263]) {
    const s = x < 200 ? -1 : 1;
    el("path", { d: `M${x - s * 2},176 C${x + s * 10},170 ${x + s * 14},192 ${x + s * 8},204 C${x + s * 4},210 ${x - s * 2},208 ${x - s * 2},204 Z`, fill: c.skin, ...line() }, ears);
    el("path", { d: `M${x + s * 2},182 C${x + s * 8},182 ${x + s * 9},194 ${x + s * 4},198`, ...soft(c.skinShade, 1.8, 1) }, ears);
    if (c.earrings === "stud") el("circle", { cx: x + s * 3, cy: 210, r: 3.6, fill: c.accent, ...line(1.2) }, ears);
    if (c.earrings === "pearl") el("circle", { cx: x + s * 3, cy: 212, r: 4.2, fill: "#fbf8f2", ...line(1.2) }, ears);
  }
  const jaw = c.gender === "male"
    ? "M200,104 C240,104 264,132 264,174 C264,208 256,234 238,252 C226,264 212,268 200,268 C188,268 174,264 162,252 C144,234 136,208 136,174 C136,132 160,104 200,104 Z"
    : "M200,104 C238,104 262,132 262,174 C262,208 252,234 234,252 C222,263 210,267 200,267 C190,267 178,263 166,252 C148,234 138,208 138,174 C138,132 162,104 200,104 Z";
  el("path", { d: jaw, fill: `url(#${id}-skin)`, ...line() }, head);
  // cel shade along one cheek
  el("path", { d: "M244,150 C258,170 260,204 250,230 C246,210 246,180 238,160 Z", fill: c.skinShade, opacity: 0.35 }, head);
  if (c.stubble) {
    el("path", { d: "M146,214 C152,244 172,264 200,266 C228,264 248,244 254,214 C248,236 232,250 214,252 C210,246 190,246 186,252 C168,250 152,236 146,214 Z", fill: `url(#${id}-stubble)` }, head);
    el("path", { d: "M180,226 C190,220 210,220 220,226 C214,230 186,230 180,226 Z", fill: `url(#${id}-stubble)` }, head);
  }

  const face = el("g", {}, head);
  const blush = el("g", { opacity: 0.3 }, face);
  el("ellipse", { cx: 163, cy: 216, rx: 13, ry: 7, fill: c.blush }, blush);
  el("ellipse", { cx: 237, cy: 216, rx: 13, ry: 7, fill: c.blush }, blush);
  const eyeL = eye(face, c, id, 172, "L"), eyeR = eye(face, c, id, 228, "R");
  const browL = brow(face, c, 172, "L"), browR = brow(face, c, 228, "R");
  // nose: a soft bridge and the tip
  el("path", { d: "M203,194 C204,204 206,212 207,216", ...soft(c.skinShade, 1.8, 0.8) }, face);
  el("path", { d: "M192,218 C194,224 198,225 200,224 C202,225 206,224 208,218", fill: "none", ...line(2) }, face);

  const mouth = el("g", {}, face);
  const lips = el("path", { fill: c.lips }, mouth);
  const mclip = el("clipPath", { id: `${id}-mouth` }, mouth);
  const mclipPath = el("path", {}, mclip);
  const inner = el("path", { fill: "#5a2026" }, mouth);
  const inside = el("g", { "clip-path": `url(#${id}-mouth)` }, mouth);
  const tongue = el("ellipse", { fill: "#c2606a" }, inside);
  const teeth = el("rect", { fill: "#fdfdfb", rx: 2 }, inside);
  const mline = el("path", { fill: "none", stroke: c.lipsDark, "stroke-width": 2.2, "stroke-linecap": "round" }, mouth);
  const corners = el("path", { fill: "none", stroke: c.lipsDark, "stroke-width": 1.6, "stroke-linecap": "round", opacity: 0.8 }, mouth);

  const front = el("g", {}, head);
  hairFront(front, c, id);

  const dots = el("g", { opacity: 0 }, root);
  const dotEls = [[284, 96, 6], [302, 72, 8], [326, 44, 11]].map(([x, y, r]) =>
    el("circle", { cx: x, cy: y, r, fill: "#ffffff", ...line(1.6) }, dots));

  container.append(svg);

  let lastMouth = "";
  function apply(p) {
    // camera
    const z = Math.max(0, Math.min(1, p.zoom));
    svg.setAttribute("viewBox", VIEW_FULL.map((v, i) => f(v + (VIEW_HIP[i] - v) * z)).join(" "));

    const turn = p.headTurn;
    root.setAttribute("transform", `rotate(${f(p.sway)} 200 940) translate(200 940) scale(${f(1 + p.lean * 0.02)}) translate(-200 -940)`);
    floor.setAttribute("rx", f(110 + p.sway * 4));
    const by = p.bodyY - p.breath * 1.6 - p.shrug * 8;
    body.setAttribute("transform", `translate(0 ${f(by)}) translate(200 330) scale(${f(1 + p.breath * 0.004)} ${f(1 + p.breath * 0.007)}) translate(-200 -330)`);
    const hy = p.headY + by * 0.9 - p.shrug;
    const ht = `translate(${f(p.headX + turn * 3)} ${f(hy)}) rotate(${f(p.headTilt)} 200 255)`;
    head.setAttribute("transform", ht);
    headBack.setAttribute("transform", `${ht} translate(${f(-turn * 2)} 0)`);
    face.setAttribute("transform", `translate(${f(turn * 7)} 0)`);
    front.setAttribute("transform", `translate(${f(turn * 3.5)} 0)`);
    ears.setAttribute("transform", `translate(${f(-turn * 3)} 0)`);

    // arms
    const sl = p.shrug * 6;
    armR.sh.setAttribute("transform", `translate(${SHOULDER_R[0]} ${f(SHOULDER_R[1] - sl)}) rotate(${f(REST_ARM.Rs + p.armRs)})`);
    armR.fore.setAttribute("transform", `rotate(${f(REST_ARM.Re + p.armRe)})`);
    armL.sh.setAttribute("transform", `translate(${SHOULDER_L[0]} ${f(SHOULDER_L[1] - sl)}) rotate(${f(REST_ARM.Ls + p.armLs)})`);
    armL.fore.setAttribute("transform", `rotate(${f(REST_ARM.Le + p.armLe)})`);
    const hr = Math.round(p.handR), hl = Math.round(p.handL);
    armR.hands.forEach((h, i) => h.setAttribute("display", i === hr ? "inline" : "none"));
    armL.hands.forEach((h, i) => h.setAttribute("display", i === hl ? "inline" : "none"));

    // eyes
    const gx = p.gazeX * 4.5, gy = p.gazeY * 3.2;
    const open = Math.max(0, p.eyeOpen);
    for (const e of [eyeL, eyeR]) {
      e.iris.setAttribute("transform", `translate(${f(gx)} ${f(gy)})`);
      const lid = (1 - Math.min(open, 1)) * (e.ry * 2.2 + 1) - Math.max(0, open - 1) * 6;
      e.upper.setAttribute("transform", `translate(0 ${f(lid)})`);
      e.lash.setAttribute("transform", `translate(0 ${f(Math.max(-3, lid * 0.92))})`);
      e.lower.setAttribute("transform", `translate(0 ${f(-p.cheek * 7)})`);
    }
    // brows: raise, the inner ends up (worry) or down (furrow)
    const tilt = p.browInner * 9 - p.browFurrow * 7;
    browL.setAttribute("transform", `translate(${f(p.browFurrow * 1.5)} ${f(-p.browL * 6 - p.browInner * 2 + p.browFurrow * 2)}) rotate(${f(-tilt)} 172 164)`);
    browR.setAttribute("transform", `translate(${f(-p.browFurrow * 1.5)} ${f(-p.browR * 6 - p.browInner * 2 + p.browFurrow * 2)}) rotate(${f(tilt)} 228 164)`);
    blush.setAttribute("opacity", f(0.25 + p.cheek * 0.25 + Math.max(0, p.smile) * 0.08));

    // mouth (rebuilt only when it changed)
    const m = mouthGeometry(p);
    if (m.inner !== lastMouth) {
      lastMouth = m.inner;
      lips.setAttribute("d", m.outer);
      inner.setAttribute("d", m.inner);
      mclipPath.setAttribute("d", m.inner);
      mline.setAttribute("d", m.mline);
      corners.setAttribute("d", `M${f(m.lx - 2)},${f(m.ly - 2.5)} q-1,2.5 1,4.5 M${f(m.rx + 2)},${f(m.ry - 2.5)} q1,2.5 -1,4.5`);
      corners.setAttribute("opacity", f(Math.max(0, Math.min(0.8, p.smile * 1.4))));
      const visible = m.open > 0.04;
      inner.setAttribute("opacity", visible ? 1 : 0);
      inside.setAttribute("opacity", visible ? 1 : 0);
      teeth.setAttribute("x", f(m.cx - m.w * 0.78));
      teeth.setAttribute("width", f(m.w * 1.56));
      teeth.setAttribute("y", f(m.top - 2));
      teeth.setAttribute("height", f(m.teethH + 2));
      tongue.setAttribute("cx", f(m.cx));
      tongue.setAttribute("cy", f(m.bot + 1));
      tongue.setAttribute("rx", f(m.w * 0.62));
      tongue.setAttribute("ry", f(Math.max(1, (m.bot - m.top) * 0.42)));
    }

    // thought dots
    dots.setAttribute("opacity", f(p.think));
    if (p.think > 0) {
      const t = performance.now() / 1000;
      dotEls.forEach((d, i) => d.setAttribute("opacity", f(0.35 + 0.6 * (0.5 + 0.5 * Math.sin(t * 4 - i * 0.9)))));
    }
  }

  apply(REST);
  return { svg, apply, dispose: () => svg.remove() };
}
