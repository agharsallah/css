// The drawing: one character as layered SVG, and `apply(p)` which poses it from a flat set of numbers (the face,
// the mouth, the head, the body, the gesture hand). No animation here: avatar2d.js decides the numbers each frame.
//
// Coordinates: viewBox 0 0 400 480, the head centred on x = 200, the neck pivot at (200, 255).

const SVG = "http://www.w3.org/2000/svg";
let uid = 0;

/** Neutral pose. Every number avatar2d.js may set; 0 is the rest value unless noted. */
export const REST = {
  headX: 0, headY: 0, headTilt: 0, headTurn: 0,    // px, px, degrees, -1..1 (left/right)
  bodyY: 0, breath: 0, shrug: 0, lean: 0,          // px, -1..1, 0..1, 0..1
  gazeX: 0, gazeY: 0,                              // -1..1
  eyeOpen: 1, cheek: 0,                            // 0 closed .. 1 open .. 1.3 wide; cheek 0..1 (smiling eyes)
  browL: 0, browR: 0, browInner: 0, browFurrow: 0, // raise -1..1 per side; inner up 0..1 (worry); furrow 0..1
  smile: 0.12, mouthSide: 0,                       // -1..1; -1..1 corner shift (thinking)
  open: 0, wide: 1, round: 0,                      // mouth: 0..1, 0.6..1.25, 0..1
  hand: 0, handPose: 0, handRot: 0, handX: 0,      // 0 hidden .. 1 raised; 0 open palm, 1 index finger; degrees; px
  think: 0,                                        // thought dots 0..1
};

const el = (tag, attrs = {}, parent) => {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  parent?.append(n);
  return n;
};
const f = (x) => Math.round(x * 100) / 100;

// --- parts --------------------------------------------------------------------------------------------------

function defs(svg, c, id) {
  const d = el("defs", {}, svg);
  const lin = (name, stops, x2 = 0, y2 = 1) => {
    const g = el("linearGradient", { id: `${id}-${name}`, x1: 0, y1: 0, x2, y2 }, d);
    stops.forEach(([o, col]) => el("stop", { offset: o, "stop-color": col }, g));
  };
  lin("skin", [[0, c.skin], [0.62, c.skin], [1, c.skinShade]], 1, 0.35);
  lin("hair", [[0, c.hairLight], [0.55, c.hair], [1, c.hairDark]], 0.3, 1);
  lin("jacket", [[0, c.jacketLight], [0.5, c.jacket], [1, c.jacketDark]], 1, 0.6);
  lin("shirt", [[0, c.shirt], [1, c.shirtShade]], 0, 1);
  const r = el("radialGradient", { id: `${id}-iris`, cx: 0.45, cy: 0.4, r: 0.6 }, d);
  el("stop", { offset: 0, "stop-color": c.iris, "stop-opacity": 0.75 }, r);
  el("stop", { offset: 1, "stop-color": c.iris }, r);
  // the body fades out at the bottom edge instead of ending in a hard cut
  const fade = el("linearGradient", { id: `${id}-fadeg`, x1: 0, y1: 0, x2: 0, y2: 480, gradientUnits: "userSpaceOnUse" }, d);
  el("stop", { offset: 0.8, "stop-color": "#fff" }, fade);
  el("stop", { offset: 1, "stop-color": "#fff", "stop-opacity": 0 }, fade);
  const mask = el("mask", { id: `${id}-fade`, maskUnits: "userSpaceOnUse", x: 0, y: 0, width: 400, height: 480 }, d);
  el("rect", { x: 0, y: 0, width: 400, height: 480, fill: `url(#${id}-fadeg)` }, mask);
  return d;
}

function hairBack(g, c, id) {
  const fill = `url(#${id}-hair)`;
  if (c.hairStyle === "bun") {
    el("circle", { cx: 214, cy: 84, r: 30, fill }, g);
    el("path", { d: "M128,196 C116,128 150,80 200,80 C252,80 286,128 272,196 C268,176 262,160 252,150 L150,150 C140,160 132,176 128,196 Z", fill }, g);
  } else if (c.hairStyle === "curls") {
    // volume around the head down to the shoulders, a scalloped outline
    el("path", {
      d: "M112,290 C92,262 100,236 104,214 C88,190 100,160 110,140 C108,108 136,80 168,76 C186,62 214,62 232,76 " +
         "C266,80 292,108 290,140 C300,160 312,190 296,214 C300,236 308,262 288,290 C276,302 258,300 250,288 " +
         "L150,288 C142,300 124,302 112,290 Z", fill,
    }, g);
  } else {
    el("path", { d: "M136,186 C126,124 156,86 200,86 C246,86 276,124 266,186 C262,166 258,150 248,142 L154,142 C144,150 140,166 136,186 Z", fill }, g);
  }
}

function hairFront(g, c, id) {
  const fill = `url(#${id}-hair)`;
  if (c.hairStyle === "bun") {
    // side-swept fringe from a left parting, tucked behind the right ear
    el("path", { d: "M134,178 C128,124 160,92 204,92 C246,92 272,122 268,176 C262,150 252,132 236,122 C214,110 186,118 172,134 C160,148 150,166 134,178 Z", fill }, g);
    el("path", { d: "M176,104 C196,98 226,102 244,116", fill: "none", stroke: c.hairLight, "stroke-width": 2.5, "stroke-linecap": "round", opacity: 0.6 }, g);
  } else if (c.hairStyle === "curls") {
    el("path", {
      d: "M132,196 C120,164 126,122 156,104 C176,90 224,88 246,102 C276,120 284,160 270,196 C266,170 256,146 238,134 " +
         "C226,146 206,150 190,146 C176,142 168,134 164,130 C148,144 138,168 132,196 Z", fill,
    }, g);
    el("path", { d: "M138,150 C136,124 150,108 166,106 C170,92 190,86 204,92 C218,84 240,92 244,106 C262,110 270,128 266,150 " +
                    "C256,132 244,124 232,124 C222,132 206,134 196,128 C184,134 170,132 162,124 C152,128 144,138 138,150 Z", fill }, g);
    el("path", { d: "M180,104 C196,96 216,98 230,106", fill: "none", stroke: c.hairLight, "stroke-width": 3, "stroke-linecap": "round", opacity: 0.55 }, g);
  } else {
    // short, a soft quiff
    el("path", { d: "M138,168 C132,120 160,90 202,90 C244,90 270,118 264,168 C260,148 254,136 244,130 C226,124 214,128 200,124 C184,120 170,124 160,132 C150,140 142,154 138,168 Z", fill }, g);
    el("path", { d: "M164,108 C180,96 214,94 236,104", fill: "none", stroke: c.hairLight, "stroke-width": 3, "stroke-linecap": "round", opacity: 0.6 }, g);
    el("path", { d: "M139,168 L139,184 L142,183 L143,167 Z M263,168 L263,184 L260,183 L259,167 Z", fill: c.hair, opacity: 0.7 }, g);
  }
}

function jacket(g, c, id) {
  el("path", {
    d: "M28,480 C28,392 56,340 116,318 C142,309 166,302 180,290 L220,290 C234,302 258,309 284,318 C344,340 372,392 372,480 Z",
    fill: `url(#${id}-jacket)`,
  }, g);
}

function torso(g, c, id) {
  const male = c.gender === "male";
  // neck, with the shadow under the chin
  el("path", { d: "M180,226 L180,298 C190,308 210,308 220,298 L220,226 Z", fill: c.skinShade }, g);
  el("path", { d: "M182,268 L182,300 C192,306 208,306 218,300 L218,268 C208,276 192,276 182,268 Z", fill: c.skin }, g);
  // shirt / blouse in the V
  if (male) {
    el("path", { d: "M170,296 L200,384 L230,296 L216,290 L200,316 L184,290 Z", fill: `url(#${id}-shirt)` }, g);
    el("path", { d: "M184,290 L200,316 L178,322 L170,296 Z M216,290 L200,316 L222,322 L230,296 Z", fill: c.shirt, stroke: c.shirtShade, "stroke-width": 1.5 }, g);
    el("path", { d: "M194,316 L206,316 L210,330 L204,392 L200,398 L196,392 L190,330 Z", fill: c.tie }, g);
  } else {
    el("path", { d: "M166,298 L200,392 L234,298 C222,296 212,300 200,312 C188,300 178,296 166,298 Z", fill: `url(#${id}-shirt)` }, g);
    el("path", { d: "M180,292 C186,304 194,310 200,312 L188,330 L170,300 Z M220,292 C214,304 206,310 200,312 L212,330 L230,300 Z", fill: c.shirt, stroke: c.shirtShade, "stroke-width": 1.5 }, g);
  }
  // lapels
  el("path", { d: "M180,290 L160,306 L176,330 L164,340 L198,420 L172,300 Z", fill: c.jacketDark, opacity: 0.9 }, g);
  el("path", { d: "M220,290 L240,306 L224,330 L236,340 L202,420 L228,300 Z", fill: c.jacketDark, opacity: 0.9 }, g);
  el("path", { d: "M180,290 L160,306 L176,330 L164,340 L198,420", fill: "none", stroke: c.jacketLight, "stroke-width": 1.5, opacity: 0.7 }, g);
  el("path", { d: "M220,290 L240,306 L224,330 L236,340 L202,420", fill: "none", stroke: c.jacketLight, "stroke-width": 1.5, opacity: 0.7 }, g);
  // a small pin on the lapel, in the accent colour
  el("circle", { cx: 252, cy: 362, r: 5, fill: c.accent }, g);
  el("circle", { cx: 250.5, cy: 360.5, r: 1.6, fill: "#fff", opacity: 0.7 }, g);
  // shoulder seams, a hint of form
  el("path", { d: "M92,340 C104,372 110,420 108,480", fill: "none", stroke: c.jacketDark, "stroke-width": 2, opacity: 0.45 }, g);
  el("path", { d: "M308,340 C296,372 290,420 292,480", fill: "none", stroke: c.jacketDark, "stroke-width": 2, opacity: 0.45 }, g);
}

function eye(g, c, id, cx, side) {
  const cy = 182, rx = c.lashes ? 13.5 : 12.5, ry = c.lashes ? 10 : 9;
  const clip = el("clipPath", { id: `${id}-eye${side}` }, g);
  el("ellipse", { cx, cy, rx, ry }, clip);
  const e = el("g", { "clip-path": `url(#${id}-eye${side})` }, g);
  el("ellipse", { cx, cy, rx, ry, fill: "#fbfbfb" }, e);
  const iris = el("g", {}, e);
  el("circle", { cx, cy, r: 7.6, fill: `url(#${id}-iris)` }, iris);
  el("circle", { cx, cy, r: 3.6, fill: "#1b1210" }, iris);
  el("circle", { cx: cx + 2.6, cy: cy - 2.6, r: 2.1, fill: "#fff" }, iris);
  el("circle", { cx: cx - 2.4, cy: cy + 2.4, r: 0.9, fill: "#fff", opacity: 0.7 }, iris);
  // eyelids: skin ellipses that slide in from above (blink, sleepy) and below (smiling eyes)
  const upper = el("ellipse", { cx, cy: cy - ry - 13, rx: rx + 4, ry: 14, fill: c.skin }, e);
  const lower = el("ellipse", { cx, cy: cy + ry + 14, rx: rx + 4, ry: 14, fill: c.skin }, e);
  // lash line follows the upper lid
  const lash = el("path", {
    d: `M${cx - rx - 1},${cy + 1} C${cx - rx * 0.6},${cy - ry * 1.25} ${cx + rx * 0.6},${cy - ry * 1.25} ${cx + rx + 1},${cy + 1}`,
    fill: "none", stroke: "#2a1a14", "stroke-width": c.lashes ? 3 : 2.2, "stroke-linecap": "round",
  }, g);
  if (c.lashes) {
    const out = side === "L" ? -1 : 1;
    el("path", { d: `M${cx + out * (rx - 1)},${cy - 3} l${out * 5},${-4}`, stroke: "#2a1a14", "stroke-width": 2.2, "stroke-linecap": "round" }, lash.parentNode);
  }
  return { iris, upper, lower, lash, cx, cy, ry };
}

function brow(g, c, cx, side) {
  const s = side === "L" ? -1 : 1;
  const b = el("g", {}, g);
  const w = c.gender === "male" ? 5.5 : 4.2;
  el("path", {
    d: `M${cx - s * 15},${166} Q${cx},${155} ${cx + s * 15},${161}`,
    fill: "none", stroke: c.brow, "stroke-width": w, "stroke-linecap": "round",
  }, b);
  return b;
}

// --- the mouth: one parametric shape ------------------------------------------------------------------------

const MCX = 200, MCY = 234;

function mouthGeometry(p) {
  const open = Math.max(0, Math.min(1, p.open));
  const round = Math.max(0, Math.min(1, p.round));
  const w = 19 * p.wide * (1 - 0.42 * round);
  const lift = p.smile * 5.5;
  const side = p.mouthSide * 4;
  const lx = MCX - w + side, rx = MCX + w + side, ly = MCY - lift + p.mouthSide * 1.5, ry = MCY - lift - p.mouthSide * 1.5;
  const cx = MCX + side;
  const up = open * 4.5 + round * open * 2.5;
  const dn = open * 17 + round * open * 2;
  const bow = p.smile * 3.2;                    // the middle sits lower than the corners when smiling
  const top = MCY + bow - up, bot = MCY + bow * 1.15 + dn + 0.8;
  const inner = `M${f(lx)},${f(ly)} C${f(cx - w * 0.5)},${f(top)} ${f(cx + w * 0.5)},${f(top)} ${f(rx)},${f(ry)} ` +
                `C${f(cx + w * 0.55)},${f(bot)} ${f(cx - w * 0.55)},${f(bot)} ${f(lx)},${f(ly)} Z`;
  const line = `M${f(lx)},${f(ly)} C${f(cx - w * 0.5)},${f(top + 0.4)} ${f(cx + w * 0.5)},${f(top + 0.4)} ${f(rx)},${f(ry)}`;
  const ut = top - 4.2, lb = bot + 5.5;
  const outer = `M${f(lx - 1.5)},${f(ly)} C${f(cx - w * 0.6)},${f(ut)} ${f(cx - 4)},${f(ut - 1.4)} ${f(cx)},${f(ut + 0.8)} ` +
                `C${f(cx + 4)},${f(ut - 1.4)} ${f(cx + w * 0.6)},${f(ut)} ${f(rx + 1.5)},${f(ry)} ` +
                `C${f(cx + w * 0.6)},${f(lb)} ${f(cx - w * 0.6)},${f(lb)} ${f(lx - 1.5)},${f(ly)} Z`;
  const teethH = Math.min(6.5, (bot - top) * 0.42);
  return { inner, line, outer, open, w, cx, top, bot, teethH };
}

// --- the gesture hand ---------------------------------------------------------------------------------------

function hand(g, c, id) {
  // origin at the wrist, fingers up; the sleeve goes down out of the frame
  el("rect", { x: -26, y: 4, width: 52, height: 170, rx: 14, fill: `url(#${id}-jacket)` }, g);
  el("rect", { x: -21, y: -2, width: 42, height: 10, rx: 4, fill: c.shirt }, g);
  const skin = { fill: c.skin, stroke: c.skinShade, "stroke-width": 1.5 };
  const open = el("g", {}, g);
  el("rect", { x: -17, y: -48, width: 34, height: 50, rx: 13, ...skin }, open);
  [[-17, -78, 8.5], [-8, -86, 8.5], [1, -84, 8.5], [10, -74, 8]].forEach(([x, y, w]) =>
    el("rect", { x, y, width: w, height: -y - 30, rx: w / 2, ...skin }, open));
  el("rect", { x: -27, y: -40, width: 10, height: 30, rx: 5, transform: "rotate(-24 -20 -14)", ...skin }, open);
  const index = el("g", {}, g);
  el("rect", { x: -17, y: -50, width: 34, height: 52, rx: 13, ...skin }, index);
  el("rect", { x: -16, y: -88, width: 9, height: 50, rx: 4.5, ...skin }, index);
  [[-6, -58], [3, -56], [11, -52]].forEach(([x, y]) =>
    el("rect", { x, y, width: 8.5, height: 18, rx: 4.25, ...skin }, index));
  el("rect", { x: -12, y: -34, width: 22, height: 9, rx: 4.5, ...skin }, index);
  return { open, index };
}

// --- the whole character ------------------------------------------------------------------------------------

/** Draws character `c` (characters.js) into `container`; returns { svg, apply(p), dispose() }. */
export function buildRig(container, c) {
  const id = `a2d${++uid}`;
  const svg = el("svg", { viewBox: "0 0 400 480", class: "a2d", role: "img", "aria-label": c.name, preserveAspectRatio: "xMidYMax meet" });
  defs(svg, c, id);
  const root = el("g", { mask: `url(#${id}-fade)` }, svg);
  const bodyBack = el("g", {}, root);
  const headBack = el("g", {}, root);   // hair behind the head (and on the shoulders) moves with the head
  const body = el("g", {}, root);       // neck, shirt, lapels: in front of the long hair
  jacket(bodyBack, c, id);
  hairBack(headBack, c, id);
  torso(body, c, id);

  const head = el("g", {}, root);
  // ears
  const ears = el("g", {}, head);
  for (const x of [137, 263]) {
    el("ellipse", { cx: x, cy: 188, rx: 9, ry: 15, fill: c.skin }, ears);
    el("ellipse", { cx: x + (x < 200 ? 2 : -2), cy: 189, rx: 4.5, ry: 9, fill: c.skinShade, opacity: 0.6 }, ears);
    if (c.earrings) el("circle", { cx: x + (x < 200 ? 1 : -1), cy: 206, r: 3.4, fill: c.accent }, ears);
  }
  // face
  const jaw = c.gender === "male"
    ? "M200,102 C240,102 265,130 265,172 C265,206 256,232 238,250 C226,262 212,266 200,266 C188,266 174,262 162,250 C144,232 135,206 135,172 C135,130 160,102 200,102 Z"
    : "M200,102 C238,102 263,130 263,172 C263,206 252,232 233,250 C221,261 210,265 200,265 C190,265 179,261 167,250 C148,232 137,206 137,172 C137,130 162,102 200,102 Z";
  el("path", { d: jaw, fill: `url(#${id}-skin)` }, head);
  if (c.stubble) {
    el("path", { d: "M150,222 C158,246 176,262 200,264 C224,262 242,246 250,222 C240,240 222,252 200,252 C178,252 160,240 150,222 Z", fill: c.stubble, opacity: 0.22 }, head);
    el("path", { d: "M182,218 C192,214 208,214 218,218 C212,222 188,222 182,218 Z", fill: c.stubble, opacity: 0.25 }, head);
  }

  const face = el("g", {}, head);       // the features shift a little when the head turns
  const blush = el("g", { opacity: 0.28 }, face);
  el("ellipse", { cx: 164, cy: 214, rx: 13, ry: 7.5, fill: c.blush }, blush);
  el("ellipse", { cx: 236, cy: 214, rx: 13, ry: 7.5, fill: c.blush }, blush);
  const eyeL = eye(face, c, id, 175, "L"), eyeR = eye(face, c, id, 225, "R");
  const browL = brow(face, c, 175, "L"), browR = brow(face, c, 225, "R");
  el("path", { d: "M201,190 C199,200 196,207 193,211 C197,215 204,215 208,211", fill: "none", stroke: c.skinShade, "stroke-width": 2.6, "stroke-linecap": "round" }, face);

  const mouth = el("g", {}, face);
  const lips = el("path", { fill: c.lips }, mouth);
  const mclip = el("clipPath", { id: `${id}-mouth` }, mouth);
  const mclipPath = el("path", {}, mclip);
  const inner = el("path", { fill: "#5e2228" }, mouth);
  const inside = el("g", { "clip-path": `url(#${id}-mouth)` }, mouth);
  const tongue = el("ellipse", { fill: "#c4626a" }, inside);
  const teeth = el("rect", { fill: "#fdfdfb", rx: 2 }, inside);
  const mline = el("path", { fill: "none", stroke: c.lipsDark, "stroke-width": 2, "stroke-linecap": "round" }, mouth);

  const front = el("g", {}, head);
  hairFront(front, c, id);

  const dots = el("g", { opacity: 0 }, root);
  const dotEls = [[282, 92, 5], [298, 70, 7], [320, 44, 9]].map(([x, y, r]) =>
    el("circle", { cx: x, cy: y, r, fill: "#ffffff", opacity: 0.9 }, dots));

  const handG = el("g", {}, svg);
  const handParts = hand(handG, c, id);

  container.append(svg);

  let lastMouth = "";
  function apply(p) {
    const turn = p.headTurn;
    // body: breathing, shrug, lean (the whole figure grows a little towards the viewer)
    const by = p.bodyY - p.breath * 1.6 - p.shrug * 9;
    const s = 1 + p.lean * 0.035;
    root.setAttribute("transform", `translate(200 480) scale(${f(s)}) translate(-200 -480)`);
    const bt = `translate(0 ${f(by)}) translate(200 300) scale(1 ${f(1 + p.breath * 0.006)}) translate(-200 -300)`;
    body.setAttribute("transform", bt);
    bodyBack.setAttribute("transform", bt);
    const hy = p.headY - p.breath * 1.2 - p.shrug * 3;
    const ht = `translate(${f(p.headX + turn * 3)} ${f(hy)}) rotate(${f(p.headTilt)} 200 255)`;
    head.setAttribute("transform", ht);
    headBack.setAttribute("transform", `${ht} translate(${f(-turn * 2)} 0)`);
    face.setAttribute("transform", `translate(${f(turn * 7)} 0)`);
    front.setAttribute("transform", `translate(${f(turn * 3.5)} 0)`);
    ears.setAttribute("transform", `translate(${f(-turn * 3)} 0)`);

    // eyes
    const gx = p.gazeX * 4.2, gy = p.gazeY * 3.2;
    const open = Math.max(0, p.eyeOpen);
    for (const e of [eyeL, eyeR]) {
      e.iris.setAttribute("transform", `translate(${f(gx)} ${f(gy)})`);
      const lid = (1 - Math.min(open, 1)) * (e.ry * 2 + 1) - Math.max(0, open - 1) * 6;
      e.upper.setAttribute("transform", `translate(0 ${f(lid)})`);
      e.lash.setAttribute("transform", `translate(0 ${f(Math.max(-3, lid * 0.92))})`);
      e.lower.setAttribute("transform", `translate(0 ${f(-p.cheek * 7)})`);
    }
    // brows: raise, the inner ends up (worry) or down (furrow)
    const tilt = p.browInner * 9 - p.browFurrow * 7;
    browL.setAttribute("transform", `translate(${f(p.browFurrow * 1.5)} ${f(-p.browL * 6 - p.browInner * 2 + p.browFurrow * 2)}) rotate(${f(-tilt)} 175 162)`);
    browR.setAttribute("transform", `translate(${f(-p.browFurrow * 1.5)} ${f(-p.browR * 6 - p.browInner * 2 + p.browFurrow * 2)}) rotate(${f(tilt)} 225 162)`);
    blush.setAttribute("opacity", f(0.22 + p.cheek * 0.25 + Math.max(0, p.smile) * 0.08));

    // mouth (rebuilt only when it changed)
    const m = mouthGeometry(p);
    const key = m.inner;
    if (key !== lastMouth) {
      lastMouth = key;
      lips.setAttribute("d", m.outer);
      inner.setAttribute("d", m.inner);
      mclipPath.setAttribute("d", m.inner);
      mline.setAttribute("d", m.line);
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

    // gesture hand: rises from below the frame on the right
    const hy2 = 560 - p.hand * 250 + by * 0.5;
    handG.setAttribute("transform", `translate(${f(304 + p.handX)} ${f(hy2)}) rotate(${f(-12 + p.handRot)})`);
    handG.setAttribute("display", p.hand > 0.01 ? "inline" : "none");
    handParts.open.setAttribute("display", p.handPose < 0.5 ? "inline" : "none");
    handParts.index.setAttribute("display", p.handPose >= 0.5 ? "inline" : "none");
  }

  apply(REST);
  return { svg, apply, dispose: () => svg.remove() };
}
