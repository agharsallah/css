// Film engine: plays a list of timed layers on a 1920x1080 stage, driven by one clock.
// The page is recorded with Chrome's screencast; audio is mixed separately with ffmpeg.
//
// Layer fields: { type: 'video'|'image'|'html', start, end, fade (s, default 0.4), z,
//   src, from (video source time), rate, kf: [{ t (s from layer start), s (scale), x, y (focus, 0..1) }],
//   html, cls, onTick(local, el) }

const stage = document.getElementById("stage");
const ease = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

function build(layer, i) {
  const el = document.createElement("div");
  el.className = "layer " + (layer.cls || "");
  el.style.zIndex = String(layer.z ?? i + 1);
  if (layer.type === "video") {
    const v = document.createElement("video");
    v.src = layer.src;
    v.muted = true;
    v.preload = "auto";
    v.playsInline = true;
    el.appendChild(v);
    layer.media = v;
  } else if (layer.type === "image") {
    const im = document.createElement("img");
    im.src = layer.src;
    el.appendChild(im);
    layer.media = im;
  } else {
    el.innerHTML = layer.html || "";
  }
  el.style.display = "none";
  stage.appendChild(el);
  layer.el = el;
  layer.active = false;
}

function camera(layer, local) {
  const kf = layer.kf;
  if (!kf || !kf.length) return;
  let a = kf[0];
  let b = kf[kf.length - 1];
  for (let i = 0; i < kf.length - 1; i++) {
    if (local >= kf[i].t && local <= kf[i + 1].t) {
      a = kf[i];
      b = kf[i + 1];
      break;
    }
  }
  if (local <= kf[0].t) b = a = kf[0];
  if (local >= kf[kf.length - 1].t) a = b = kf[kf.length - 1];
  const u = a === b ? 0 : ease(clamp((local - a.t) / (b.t - a.t), 0, 1));
  const s = a.s + (b.s - a.s) * u;
  const x = a.x + (b.x - a.x) * u;
  const y = a.y + (b.y - a.y) * u;
  // Keep the focus point (x, y) of the source at the centre of the stage, without showing edges.
  const tx = clamp(0.5 - x * s, 1 - s, 0) * 100;
  const ty = clamp(0.5 - y * s, 1 - s, 0) * 100;
  layer.media.style.transform = `translate(${tx}%, ${ty}%) scale(${s})`;
}

function tick(t) {
  for (const layer of FILM.layers) {
    const on = t >= layer.start && t < layer.end;
    if (on && !layer.active) {
      layer.active = true;
      layer.el.style.display = "block";
      void layer.el.offsetWidth;
      layer.el.classList.add("on");
      if (layer.type === "video") {
        layer.media.playbackRate = layer.rate || 1;
        layer.media.currentTime = (layer.from || 0) + (t - layer.start) * (layer.rate || 1);
        if (!layer.still) layer.media.play().catch(() => {});
      }
    } else if (!on && layer.active) {
      layer.active = false;
      layer.el.style.display = "none";
      layer.el.classList.remove("on");
      if (layer.type === "video") layer.media.pause();
    }
    if (!on) continue;
    const local = t - layer.start;
    const fade = layer.fade ?? 0.4;
    const fo = layer.fadeOut ?? fade;
    let o = 1;
    if (fade > 0) o = Math.min(o, clamp(local / fade, 0, 1));
    if (fo > 0) o = Math.min(o, clamp((layer.end - t) / fo, 0, 1));
    layer.el.style.opacity = String(o);
    if (layer.type === "video" && !layer.still) {
      const want = (layer.from || 0) + local * (layer.rate || 1);
      if (Math.abs(layer.media.currentTime - want) > 0.25) layer.media.currentTime = want;
    }
    if (layer.media) camera(layer, local);
    if (layer.onTick) layer.onTick(local, layer.el);
  }
}

FILM.layers.forEach(build);

let t0 = null;
let offset = Number(new URLSearchParams(location.search).get("t") || 0);
function loop(now) {
  if (t0 === null) return;
  const t = (now - t0) / 1000 + offset;
  window.__t = t;
  tick(t);
  if (t < FILM.duration + 0.5) requestAnimationFrame(loop);
  else window.__done = true;
}
// Start with a short white flash, then half a second of black: the flash marks the recording so the
// film's first frame can be found exactly when the sound is added.
window.__start = (at) => {
  if (at !== undefined) offset = at;
  window.__done = false;
  const flash = document.getElementById("flash");
  flash.style.display = "block";
  setTimeout(() => { flash.style.display = "none"; }, 150);
  setTimeout(() => { t0 = performance.now(); requestAnimationFrame(loop); }, 650);
};
window.__freeze = (t) => {
  t0 = null;
  window.__t = t;
  for (const l of FILM.layers) if (l.type === "video") { l.still = true; }
  tick(t);
  for (const l of FILM.layers) {
    if (l.type === "video" && l.active) { l.media.pause(); l.media.currentTime = (l.from || 0) + (t - l.start) * (l.rate || 1); }
  }
  // CSS entrances run from the moment a layer turns on: set each one to where it is at time t, and hold it.
  for (const an of document.getAnimations()) {
    if (typeof CSSTransition !== "undefined" && an instanceof CSSTransition) { an.finish(); continue; }
    const target = an.effect && an.effect.target;
    const layer = target && FILM.layers.find((l) => l.el.contains(target));
    if (!layer) continue;
    an.currentTime = Math.max(0, (t - layer.start) * 1000);
    an.pause();
  }
};
window.__ready = Promise.all(
  FILM.layers.filter((l) => l.type === "video").map(
    (l) => new Promise((res) => { if (l.media.readyState >= 3) res(); else { l.media.addEventListener("canplaythrough", res, { once: true }); l.media.addEventListener("error", res, { once: true }); } }),
  ),
).then(() => window.__assets).then(() => document.fonts.ready).then(() => true);
// index.html?t=38 shows the frame at 38 s, frozen (add &play to start from there with __start instead).
if (new URLSearchParams(location.search).has("t") && !new URLSearchParams(location.search).has("play")) {
  window.__ready.then(() => { window.__freeze(offset); window.__frozen = true; });
}
