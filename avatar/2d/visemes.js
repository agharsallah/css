// Letters -> mouth shapes, for any of the bot's languages (de, gsw, fr, it, en). Simple on purpose: per letter, with
// the digraphs that change the mouth (sch, ch, ou, ei, ...). A 2D mouth does not need phonetics; the loudness of
// the voice (avatar2d.js) sets how far it opens.

/** Mouth pose per shape: open 0..1, wide 0.6..1.25, round 0..1, close = lips pressed (p, b, m). */
export const SHAPES = {
  sil: { open: 0, wide: 1, round: 0 },
  PP: { open: 0, wide: 0.96, round: 0, close: true },
  FF: { open: 0.1, wide: 1.02, round: 0 },
  DD: { open: 0.32, wide: 1.02, round: 0 },
  SS: { open: 0.16, wide: 1.08, round: 0 },
  kk: { open: 0.38, wide: 0.98, round: 0 },
  CH: { open: 0.24, wide: 0.82, round: 0.55 },
  RR: { open: 0.3, wide: 0.92, round: 0.25 },
  aa: { open: 0.9, wide: 1.06, round: 0 },
  E: { open: 0.52, wide: 1.16, round: 0 },
  I: { open: 0.3, wide: 1.22, round: 0 },
  O: { open: 0.66, wide: 0.82, round: 0.8 },
  U: { open: 0.36, wide: 0.72, round: 1 },
};

const DIGRAPHS = [
  ["sch", "CH"], ["tsch", "CH"], ["ch", "CH"], ["sh", "CH"], ["ph", "FF"], ["th", "DD"], ["qu", "kk"],
  ["ou", "U"], ["oo", "U"], ["au", "O"], ["eu", "O"], ["äu", "O"], ["oi", "aa"], ["ei", "aa"], ["ai", "aa"],
  ["ie", "I"], ["ee", "E"], ["gn", "nn"], ["gli", "I"],
];

const LETTER = {
  a: "aa", à: "aa", â: "aa", á: "aa", ä: "E", e: "E", é: "E", è: "E", ê: "E", ë: "E", i: "I", î: "I", ì: "I", ï: "I",
  y: "I", o: "O", ô: "O", ò: "O", ó: "O", ö: "O", œ: "O", u: "U", ù: "U", û: "U", ú: "U", ü: "U",
  b: "PP", m: "PP", p: "PP", f: "FF", v: "FF", w: "FF", d: "DD", t: "DD", l: "DD", n: "DD",
  s: "SS", z: "SS", ß: "SS", c: "SS", ç: "SS", x: "SS", g: "kk", k: "kk", q: "kk", r: "RR", j: "CH",
  // digits ("144", "1'000"): the vowel of the spoken number (German), so the mouth moves while saying them
  0: "U", 1: "aa", 2: "aa", 3: "aa", 4: "I", 5: "U", 6: "E", 7: "I", 8: "aa", 9: "O",
};
SHAPES.nn = SHAPES.DD;

/** One shape name per character of `word` (same length; h and punctuation keep the previous shape or sil). */
export function wordShapes(word) {
  const w = word.toLowerCase();
  const out = new Array(w.length).fill(null);
  for (let i = 0; i < w.length; i++) {
    if (out[i]) continue;
    const d = DIGRAPHS.find(([g]) => w.startsWith(g, i));
    if (d) {
      for (let k = 0; k < d[0].length; k++) out[i + k] = d[1];
      i += d[0].length - 1;
      continue;
    }
    out[i] = LETTER[w[i]] ?? null;
  }
  let prev = "sil";
  return out.map((s) => (s ? (prev = s) : prev));
}

/**
 * A timeline of shapes for timed speech: [{ t, shape }] in ms, sorted. `wchars[w][i]` = when letter i of word w
 * starts (ElevenLabs letter timestamps); without them the letters are spread evenly over the word.
 */
export function shapeTimeline({ words, wtimes, wdurations, wchars }) {
  const out = [];
  if (!words?.length || !wtimes) return out;
  words.forEach((word, w) => {
    const t0 = wtimes[w], dur = Math.max(40, wdurations?.[w] ?? 300), t1 = t0 + dur;
    const shapes = wordShapes(word);
    const chars = wchars?.[w];
    shapes.forEach((shape, i) => {
      const t = chars && chars.length === shapes.length ? chars[i] : t0 + (i / shapes.length) * dur;
      if (out.length && out[out.length - 1].shape === shape) return;
      out.push({ t, shape });
    });
    const next = wtimes[w + 1];
    // close the mouth between words only when there is a real gap
    if (next === undefined || next - t1 > 90) out.push({ t: t1, shape: "sil" });
  });
  return out;
}

/** The shape at time `t` (ms) in a timeline, by binary search. */
export function shapeAt(timeline, t) {
  let lo = 0, hi = timeline.length - 1, best = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (timeline[mid].t <= t) { best = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return best < 0 ? "sil" : timeline[best].shape;
}
