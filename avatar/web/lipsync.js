// Lip sync for pre-recorded speech: NVIDIA Audio2Face when available (see a2fAnim), else the method below,
// which is still better than TalkingHead's default.
//
// TalkingHead's speakAudio() only knows when each word starts and ends: it spreads the word's mouth shapes evenly
// over it and opens every vowel the same amount. Here:
//   1. Timing: each mouth shape is placed at the letters it comes from, using ElevenLabs' per-letter timestamps
//      (server.py returns them as `wchars`), so long vowels hold and quick syllables stay quick.
//   2. Strength: each shape is scaled by the voice's loudness at that moment, so stressed syllables open wider
//      and quiet ones stay small; open vowels (a, o) open more than i or consonants.
//   3. Lips that must close (p, b, m) or touch the teeth (f, v) always do so fully.
// Then the result goes into TalkingHead's normal speech queue, exactly as speakAudio() would put it there.

const BASE = { aa: 0.85, O: 0.8, E: 0.7, U: 0.7, I: 0.6, sil: 0 };  // others (consonants) 0.5
const FULL = { PP: 1.0, FF: 0.9 };

// Loudness per 10 ms frame (RMS), relative to the loud parts of this answer (95th percentile).
function loudness(buffer) {
  const data = buffer.getChannelData(0);
  const hop = Math.round(buffer.sampleRate / 100);
  const env = [];
  for (let i = 0; i < data.length; i += hop) {
    let s = 0;
    const n = Math.min(hop, data.length - i);
    for (let j = 0; j < n; j++) s += data[i + j] * data[i + j];
    env.push(Math.sqrt(s / n));
  }
  const ref = [...env].sort((a, b) => a - b)[Math.floor(env.length * 0.95)] || 1;
  return (t0, t1) => {  // loudest frame between t0 and t1 (ms), about 0..1.2
    let m = 0;
    for (let f = Math.max(0, Math.floor(t0 / 10)); f <= Math.ceil(t1 / 10) && f < env.length; f++) m = Math.max(m, env[f]);
    return Math.min(1.2, m / ref);
  };
}

// speech: { words, wtimes, wdurations, wchars? } from server.py; buffer: the AudioBuffer that will play.
export function buildLipsync(head, speech, buffer, lang) {
  const loud = loudness(buffer);
  const anim = [];
  speech.words.forEach((word, w) => {
    const t0 = speech.wtimes[w], dur = Math.max(1, speech.wdurations[w]), t1 = t0 + dur;
    const val = head.lipsyncWordsToVisemes(head.lipsyncPreProcessText(word, lang), lang);
    if (!val?.visemes?.length) return;
    const n = val.visemes.length;
    const total = val.times[n - 1] + val.durations[n - 1] || 1;
    const chars = speech.wchars?.[w];
    // TalkingHead's time units within the word -> ms, through the letter timestamps when there are any.
    const at = (u) => {
      const x = Math.min(1, u / total);
      if (!chars || chars.length < 2) return t0 + x * dur;
      const p = x * chars.length, i = Math.min(chars.length - 1, Math.floor(p));
      const a = chars[i], b = i + 1 < chars.length ? chars[i + 1] : t1;
      return a + (p - i) * (b - a);
    };
    for (let j = 0; j < n; j++) {
      const v = val.visemes[j];
      const t = at(val.times[j]);
      const d = Math.max(30, at(val.times[j] + val.durations[j]) - t);
      const level = v in FULL ? FULL[v]
        : Math.max(0.2, Math.min(1, (BASE[v] ?? 0.5) * (0.55 + 0.55 * loud(t, t + d))));
      if (!level) continue;
      anim.push({
        template: { name: "viseme" },
        ts: [t - Math.min(60, (2 * d) / 3), t + Math.min(25, d / 2), t + d + Math.min(60, d / 2)],
        vs: { ["viseme_" + v]: [null, level, 0] },
      });
    }
  });
  return anim;
}

// Audio2Face (a2f/bake.py): the mouth and jaw face shapes frame by frame (30 fps), computed by NVIDIA's
// Audio2Face-3D model from the voice itself. One TalkingHead animation item; TalkingHead interpolates
// between the frames. The last frame goes back to 0 so the mouth closes.
export function a2fAnim(a2f) {
  const step = 1000 / a2f.fps;
  const ts = a2f.frames.map((_, i) => i * step);
  ts.push(ts.length * step);
  const vs = {};
  a2f.names.forEach((name, k) => { vs[name] = [...a2f.frames.map((f) => f[k]), 0]; });
  return { template: { name: "a2f" }, ts, vs };
}

// The loudness envelope (10 ms steps, smoothed over 70 ms: syllables, not single periods) and its 95th percentile.
function syllableLoudness(buffer) {
  const data = buffer.getChannelData(0), hop = Math.round(buffer.sampleRate / 100);
  const env = [];
  for (let i = 0; i < data.length; i += hop) {
    let s = 0;
    const n = Math.min(hop, data.length - i);
    for (let j = 0; j < n; j++) s += data[i + j] * data[i + j];
    env.push(Math.sqrt(s / n));
  }
  const sm = env.map((_, i) => {  // 70 ms smoothing: syllables, not single periods
    let s = 0, n = 0;
    for (let k = Math.max(0, i - 3); k <= Math.min(env.length - 1, i + 3); k++) { s += env[k]; n++; }
    return s / n;
  });
  const ref = [...sm].sort((a, b) => a - b)[Math.floor(sm.length * 0.95)] || 1;
  return { sm, ref };
}

// The most stressed syllables: loudness peaks, the strongest at least 1.2 s apart, in time order.
// [{t: ms from the start of the audio, v: loudness relative to the 95th percentile}]
export function stressPeaks(buffer) {
  const { sm, ref } = syllableLoudness(buffer);
  const peaks = [];
  for (let i = 15; i < sm.length - 15; i++) {
    const v = sm[i] / ref;
    if (v < 0.75) continue;
    let top = true;
    for (let k = i - 15; k <= i + 15; k++) if (sm[k] > sm[i]) { top = false; break; }
    if (top) peaks.push({ t: i * 10, v });
  }
  // the strongest, at least 1.2 s apart
  peaks.sort((a, b) => b.v - a.v);
  const chosen = [];
  for (const p of peaks) if (chosen.every((c) => Math.abs(c.t - p.t) > 1200)) chosen.push(p);
  return chosen.sort((a, b) => a.t - b.t);
}

// Emphasis, as people do it while talking: on the most stressed syllables the brows lift a little and the head
// gives a small nod; at some pauses the eyes blink. Strength 0..1 scales it all.
export function emphasisAnim(buffer, strength = 1) {
  const { sm, ref } = syllableLoudness(buffer);
  const anim = [];
  stressPeaks(buffer).forEach((p, k) => {
    const a = Math.min(1, (p.v - 0.6) * 1.6) * strength;
    const nod = (k % 3 === 2 ? 0.5 : 1) * a;  // not every stress gets the same nod
    anim.push({
      template: { name: "emphasis" },
      ts: [p.t - 220, p.t - 40, p.t + 160, p.t + 520],
      vs: {
        browInnerUp: [null, 0.32 * a, 0.28 * a, 0],
        browOuterUpLeft: [null, 0.2 * a, 0.16 * a, 0],
        browOuterUpRight: [null, 0.2 * a, 0.16 * a, 0],
        headRotateX: [null, 0.045 * nod, 0.03 * nod, 0],
      },
    });
  });
  // blinks at pauses (silence of 250 ms or more after speech), about every other pause
  let quiet = 0, n = 0;
  for (let i = 0; i < sm.length; i++) {
    if (sm[i] / ref < 0.08) quiet++;
    else {
      if (quiet >= 25 && i * 10 > 800 && n++ % 2 === 0) {
        const t = (i - quiet + 5) * 10;
        anim.push({ template: { name: "pauseblink" }, ts: [t, t + 70, t + 180],
                    vs: { eyeBlinkLeft: [null, 1, 0], eyeBlinkRight: [null, 1, 0] } });
      }
      quiet = 0;
    }
  }
  return anim;
}

// Like head.speakAudio({audio, words, ..., markers, mtimes}), with Audio2Face when the answer has it, else
// the letter-based lip sync above (also when mode is "letters"). Emphasis (brows, nods, blinks) unless
// emphasis is 0.
export function speakWithLipsync(head, speech, buffer, lang, markers = [], mtimes = [], mode = "a2f", emphasis = 1) {
  const anim = speech.a2f && mode === "a2f" ? [a2fAnim(speech.a2f)] : buildLipsync(head, speech, buffer, lang);
  if (emphasis > 0) anim.push(...emphasisAnim(buffer, emphasis));
  markers.forEach((fn, i) => anim.push({ template: { name: "markers" }, ts: [mtimes[i]], vs: { function: [fn] } }));
  head.speechQueue.push({ audio: buffer, anim });
  head.speechQueue.push({ break: 300 });
  head.startSpeaking();
}
