/* Shared engine of the two decks and their notes pages. No dependencies.

   Slides: <section class="slide" data-sec="intro|in|safe|brain|out|ops" data-title="..." data-duration="15"
           [data-autoplay="1500"]> ... <aside class="notes">script</aside></section>
   The stage shows the slides only. The script is never displayed in the deck: it is read aloud (narration) and
   printed in <deck>-notes.html (built by build_notes.py).

   Fragments: class "f" (revealed in order by a key press). Entrances: class "st" (staggered on slide entry).
   Counters: <span class="count" data-to="12000" [data-dec="1"]>0</span> tick up when visible.
   Icons: <svg><use href="#i-mic"/></svg>; the sprite is injected below.
   Chains: <div class="chain" data-path="a,b,c" data-links="a>b,b>c,x>y:dash"> with .node[data-id] children placed
   by inline left/top/width/height; connectors and a travelling dot are drawn here.
   Clips: <button class="clip" data-audio="audio/x.mp3" [data-auto] [data-after="1"]>: a play button; with sound on,
   a clip marked data-auto plays once when it becomes visible (after sentence N of the narration with data-after).
   Narration pauses while any clip plays.

   Keys: → / Space / Enter / ↓ / PageDown = next, ← / ↑ / PageUp / Backspace = back, Home / End,
   A = narration on/off, P = play through on/off, M = all sound on/off, N = notes page, F = full screen.
   Hash: #<slide> (all fragments shown) or #<slide>.<k>. Query: ?hint=0 (no hint, no start overlay), ?reduced=1. */
(function () {
  "use strict";
  var params = new URLSearchParams(location.search);
  var reduced = params.get("reduced") === "1" || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  if (reduced) document.documentElement.classList.add("reduced");

  /* ---------------- icon sprite ---------------- */
  var I = {
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/>',
    hand: '<path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V12M11 11V4a1.5 1.5 0 0 1 3 0v7M14 11V5.5a1.5 1.5 0 0 1 3 0V13M17 9.5a1.5 1.5 0 0 1 3 0V15a6 6 0 0 1-6 6h-1.5a6 6 0 0 1-4.6-2.2L4.6 15.6a1.6 1.6 0 0 1 2.3-2.2L8 14.5"/>',
    text: '<path d="M4 6h16M4 12h16M4 18h10"/>',
    pin: '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    lock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    shield: '<path d="M12 3l8 3v6c0 4.8-3.4 8.3-8 9.5C7.4 20.3 4 16.8 4 12V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    reviewed: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8.5 10.5l2.2 2.2 4.3-4.4"/>',
    spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M18 6l-2.5 2.5M8.5 15.5L6 18"/><circle cx="12" cy="12" r="2"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
    pen: '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 7l3 3"/>',
    check: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>',
    screen: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    speaker: '<path d="M4 9.5h4l5-4v13l-5-4H4z"/><path d="M16.5 9a4 4 0 0 1 0 6M19 6.5a7.5 7.5 0 0 1 0 11"/>',
    face: '<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0"/><path d="M9 9.5h.01M15 9.5h.01" stroke-width="3"/>',
    trace: '<path d="M4 6h9M4 12h13M4 18h6"/><circle cx="17" cy="6" r="2"/><circle cx="20" cy="12" r="1.5"/><circle cx="13" cy="18" r="2"/>',
    book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M8 7h7"/>',
    layers: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 3 2.6 15 0 18M12 3c-2.6 3-2.6 15 0 18"/>',
    moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
    phone: '<path d="M5 3h4l2 5-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 5a2 2 0 0 1 2-2z"/>',
    db: '<ellipse cx="12" cy="5.5" rx="7.5" ry="2.5"/><path d="M4.5 5.5v13c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5v-13M4.5 12c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5"/>',
    server: '<rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M8 7h.01M8 17h.01" stroke-width="3"/>',
    chart: '<path d="M4 20V4M4 20h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>',
    plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
    gauge: '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    palette: '<path d="M12 3a9 9 0 0 0 0 18c1.4 0 2-1 1.5-2.2-.6-1.4.3-2.8 1.8-2.8H17a4 4 0 0 0 4-4c0-5-4-9-9-9z"/><path d="M7.5 11h.01M10 7h.01M14.5 7h.01" stroke-width="3"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
    wave: '<path d="M3 12h2M7 8v8M11 5v14M15 8v8M19 10v4M21 12h0"/>',
    camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    flask: '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
    refresh: '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    play: '<path d="M7 4l13 8-13 8z" fill="currentColor" stroke="none"/>',
    pause: '<path d="M7 4h3.5v16H7zM13.5 4H17v16h-3.5z" fill="currentColor" stroke="none"/>',
    list: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01" stroke-width="3"/>',
    cloud: '<path d="M7 18a4.5 4.5 0 0 1-.5-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z"/>',
    heart: '<path d="M12 20s-8-4.8-8-10.5A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 8 2.5C20 15.2 12 20 12 20z"/>'
  };
  var sprite = '<svg xmlns="http://www.w3.org/2000/svg" style="position:absolute;width:0;height:0" aria-hidden="true">' +
    Object.keys(I).map(function (k) { return '<symbol id="i-' + k + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + I[k] + "</symbol>"; }).join("") + "</svg>";
  document.body.insertAdjacentHTML("afterbegin", sprite);

  var notesPage = document.body.classList.contains("notes-page");
  var stage = document.getElementById("stage");
  var slides = Array.prototype.slice.call(document.querySelectorAll(".slide"));
  var durations = slides.map(function (s) { return Number(s.dataset.duration || 0); });
  var cumulative = []; durations.reduce(function (a, d, i) { cumulative[i] = a + d; return a + d; }, 0);
  function fmt(sec) { sec = Math.max(0, Math.round(sec)); return Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0"); }
  function frags(s) { return Array.prototype.slice.call(s.querySelectorAll(".f")); }
  function visible(el) { var f = el.closest(".f"); return !f || f.classList.contains("on"); }

  // staggered entrances: --i per .st in document order
  slides.forEach(function (s) { Array.prototype.forEach.call(s.querySelectorAll(".st"), function (el, i) { if (!el.style.getPropertyValue("--i")) el.style.setProperty("--i", i); }); });
  // play buttons get their icon and a small equaliser
  Array.prototype.forEach.call(document.querySelectorAll(".clip"), function (b) {
    b.insertAdjacentHTML("afterbegin", '<span class="pb"><svg class="i1"><use href="#i-play"/></svg><svg class="ii"><use href="#i-pause"/></svg></span>');
    b.insertAdjacentHTML("beforeend", '<span class="wave"><i></i><i></i><i></i><i></i><i></i></span>');
  });

  /* ---------------- counters ---------------- */
  function fmtNum(v, dec) { return v.toFixed(dec).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function setCount(el, v) { el.textContent = fmtNum(v, Number(el.dataset.dec || 0)); }
  function runCounters(slide, instant) {
    Array.prototype.forEach.call(slide.querySelectorAll(".count"), function (el) {
      var to = Number(el.dataset.to);
      if (!visible(el)) { if (!el._done) setCount(el, 0); return; }
      if (el._done) return;
      el._done = true;
      if (instant || reduced) { setCount(el, to); return; }
      var t0 = performance.now(), dur = Number(el.dataset.ms || 1600);
      setCount(el, 0);
      (function step(now) {
        var t = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - t, 4);
        setCount(el, to * e);
        if (t < 1 && el._done) requestAnimationFrame(step); else if (el._done) setCount(el, to);
      })(t0);
    });
  }
  function resetCounters(slide) { Array.prototype.forEach.call(slide.querySelectorAll(".count"), function (el) { el._done = false; setCount(el, 0); }); }

  /* ---------------- chains ---------------- */
  var SVGNS = "http://www.w3.org/2000/svg";
  var markerSeq = 0;
  function rectOf(n) { return { x: n.offsetLeft, y: n.offsetTop, w: n.offsetWidth, h: n.offsetHeight }; }
  function link(a, b) {
    var ax = a.x + a.w / 2, ay = a.y + a.h / 2, bx = b.x + b.w / 2, by = b.y + b.h / 2, o, i, c1, c2, d;
    if (b.x >= a.x + a.w - 4) { o = [a.x + a.w, ay]; i = [b.x, by]; d = (i[0] - o[0]) / 2; c1 = [o[0] + d, o[1]]; c2 = [i[0] - d, i[1]]; }
    else if (b.y >= a.y + a.h - 4) { o = [ax, a.y + a.h]; i = [bx, b.y]; d = (i[1] - o[1]) / 2; c1 = [o[0], o[1] + d]; c2 = [i[0], i[1] - d]; }
    else if (b.x + b.w <= a.x + 4) { o = [a.x, ay]; i = [b.x + b.w, by]; d = (o[0] - i[0]) / 2; c1 = [o[0] - d, o[1]]; c2 = [i[0] + d, i[1]]; }
    else { o = [ax, a.y]; i = [bx, b.y + b.h]; d = (o[1] - i[1]) / 2; c1 = [o[0], o[1] - d]; c2 = [i[0], i[1] + d]; }
    return { o: o, i: i, c1: c1, c2: c2, ac: [ax, ay], bc: [bx, by] };
  }
  function P(p) { return p[0].toFixed(1) + " " + p[1].toFixed(1); }
  function buildChain(ch) {
    var nodes = {};
    Array.prototype.forEach.call(ch.querySelectorAll(".node"), function (n) { nodes[n.dataset.id] = n; });
    var old = ch.querySelector("svg.links"); if (old) old.remove();
    var oldDot = ch.querySelector(".dot"); if (oldDot) oldDot.remove();
    var svg = document.createElementNS(SVGNS, "svg");
    svg.setAttribute("class", "links");
    svg.setAttribute("width", ch.offsetWidth); svg.setAttribute("height", ch.offsetHeight);
    var mid = "arrow" + (++markerSeq);
    svg.innerHTML = '<defs><marker id="' + mid + '" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="mk" d="M0 0L10 5L0 10z"/></marker>' +
      '<marker id="' + mid + 'd" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="mk dmk" d="M0 0L10 5L0 10z"/></marker></defs>';
    ch.insertBefore(svg, ch.firstChild);
    var links = (ch.dataset.links || "").split(",").filter(Boolean).map(function (spec) {
      var dash = /:dash$/.test(spec); spec = spec.replace(/:dash$/, "");
      var ab = spec.split(">"), a = nodes[ab[0]], b = nodes[ab[1]];
      if (!a || !b) return null;
      var L = link(rectOf(a), rectOf(b));
      var p = document.createElementNS(SVGNS, "path");
      p.setAttribute("d", "M" + P(L.o) + " C" + P(L.c1) + " " + P(L.c2) + " " + P(L.i));
      p.setAttribute("marker-end", "url(#" + mid + (dash ? "d" : "") + ")");
      if (dash) p.classList.add("dash");
      svg.appendChild(p);
      return { el: p, a: a, b: b };
    }).filter(Boolean);
    var pathNodes = (ch.dataset.path || "").split(",").filter(function (id) { return nodes[id]; }).map(function (id) { return nodes[id]; });
    var d = "", stops = [], tmp = document.createElementNS(SVGNS, "path");
    tmp.setAttribute("class", "track"); svg.appendChild(tmp);
    pathNodes.forEach(function (n, k) {
      if (k === 0) { var r = rectOf(n); d = "M" + P([r.x + r.w / 2, r.y + r.h / 2]); }
      else { var L = link(rectOf(pathNodes[k - 1]), rectOf(n)); d += " L" + P(L.o) + " C" + P(L.c1) + " " + P(L.c2) + " " + P(L.i) + " L" + P(L.bc); }
      tmp.setAttribute("d", d);
      stops.push(k === 0 ? 0 : tmp.getTotalLength());
    });
    var dot = document.createElement("div"); dot.className = "dot"; ch.appendChild(dot);
    var st = { ch: ch, links: links, pathNodes: pathNodes, stops: stops, path: tmp, dot: dot, cur: 0, from: 0, to: 0, t0: 0, dur: 700, looping: false, raf: 0 };
    ch._chain = st;
    return st;
  }
  function place(st, dist) {
    st.cur = dist;
    if (!st.pathNodes.length) return;
    var pt = st.path.getPointAtLength(dist);
    st.dot.style.transform = "translate(" + pt.x.toFixed(1) + "px," + pt.y.toFixed(1) + "px)";
  }
  function isOn(n) { return !n.classList.contains("f") || n.classList.contains("on"); }
  function updateChain(st, animate) {
    st.links.forEach(function (l) { l.el.classList.toggle("off", !isOn(l.a) || !isOn(l.b)); });
    var last = -1;
    st.pathNodes.forEach(function (n, k) { if (isOn(n)) last = k; n.classList.remove("here"); });
    cancelAnimationFrame(st.raf); st.looping = false;
    st.dot.classList.toggle("show", last >= 0);
    if (last < 0) { place(st, 0); return; }
    st.pathNodes[last].classList.add("here");
    var target = st.stops[last], full = last === st.pathNodes.length - 1;
    if (!animate || reduced) { place(st, target); if (full && !reduced && animate !== null) startLoop(st); return; }
    st.from = st.cur; st.to = target; st.t0 = performance.now(); st.dur = Math.min(1100, 350 + Math.abs(target - st.cur) * 0.9);
    var step = function (now) {
      var t = Math.min(1, (now - st.t0) / st.dur), e = t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      place(st, st.from + (st.to - st.from) * e);
      if (t < 1) st.raf = requestAnimationFrame(step); else if (full) startLoop(st);
    };
    st.raf = requestAnimationFrame(step);
  }
  function startLoop(st) {
    var totalLen = st.stops[st.stops.length - 1]; if (!totalLen) return;
    st.looping = true; var speed = 0.45;
    var cycle = totalLen / speed + 900, t0 = performance.now() - (st.cur / totalLen) * (totalLen / speed);
    var step = function (now) {
      if (!st.looping) return;
      var dist = Math.min(totalLen, ((now - t0) % cycle) * speed);
      place(st, dist);
      st.pathNodes.forEach(function (n, k) { n.classList.toggle("here", dist >= st.stops[k] - 2 && (k === st.stops.length - 1 ? dist >= totalLen - 1 : dist < st.stops[k + 1] - 2)); });
      st.raf = requestAnimationFrame(step);
    };
    st.raf = requestAnimationFrame(step);
  }
  function stopChains(slide) { Array.prototype.forEach.call(slide.querySelectorAll(".chain"), function (c) { if (c._chain) { c._chain.looping = false; cancelAnimationFrame(c._chain.raf); } }); }
  function chainsOf(slide) { return Array.prototype.slice.call(slide.querySelectorAll(".chain")).map(function (c) { return c._chain || buildChain(c); }); }

  /* ---------------- notes page ---------------- */
  if (notesPage) { initNotes(); return; }

  /* ---------------- deck ---------------- */
  var idx = -1, frag = 0, autoTimer = 0;
  var bg = document.createElement("div"); bg.id = "bg";
  ["intro", "in", "safe", "brain", "out", "ops"].forEach(function (s) { var l = document.createElement("div"); l.className = "bgl"; l.dataset.sec = s; bg.appendChild(l); });
  stage.insertBefore(bg, stage.firstChild);
  stage.insertAdjacentHTML("beforeend", '<div id="hud-progress"><i></i></div><div id="hud-counter"></div>');
  var spk = document.createElement("button"); spk.id = "spk"; spk.type = "button"; spk.setAttribute("aria-label", "Sound on or off");
  spk.innerHTML = '<svg><use href="#i-speaker"/></svg><span class="lbl">Sound off</span>'; document.body.appendChild(spk);
  var toastEl = document.createElement("div"); toastEl.id = "toast"; document.body.appendChild(toastEl);
  var hint = document.createElement("div"); hint.id = "hint"; hint.textContent = "→ / space next · ← back · A narration · P play through · M sound · N notes · F full screen"; document.body.appendChild(hint);
  var quiet = params.get("hint") === "0";
  if (quiet) { hint.style.display = "none"; spk.style.display = "none"; }
  var toastT = 0;
  function toast(t) { toastEl.textContent = t; toastEl.classList.add("show"); clearTimeout(toastT); toastT = setTimeout(function () { toastEl.classList.remove("show"); }, 1400); }

  function fit() {
    var W = innerWidth, H = innerHeight, s = Math.min(W / 1920, H / 1080);
    stage.style.transform = "translate(" + ((W - 1920 * s) / 2) + "px," + ((H - 1080 * s) / 2) + "px) scale(" + s + ")";
  }
  addEventListener("resize", fit); fit();

  /* ---- sound state ---- */
  var sound = false, narrate = false, through = false;
  function hud() {
    var talking = !!(synth && (synth.speaking || synth.pending)) || !!playing;
    spk.classList.toggle("on", sound); spk.classList.toggle("talking", sound && talking);
    spk.querySelector(".lbl").textContent = !sound ? "Sound off" : talking ? (playing ? "Playing clip" : "Speaking") : (narrate ? "Sound on" : "Clips only") + (through ? " · play through" : "");
  }
  setInterval(function () { if (sound || spk.classList.contains("talking")) hud(); }, 400);

  /* ---- narration: the slide's script, sentence by sentence (we hold the queue, so a clip can pause it) ---- */
  var synth = window.speechSynthesis, voice = null;
  function pickVoice() {
    if (!synth) return;
    var vs = synth.getVoices(); if (!vs.length) return null;
    function by(test) { for (var i = 0; i < vs.length; i++) if (test(vs[i])) return vs[i]; return null; }
    voice = by(function (v) { return /^en[-_]GB/i.test(v.lang) && /Daniel/i.test(v.name); }) ||
      by(function (v) { return /^en[-_]GB/i.test(v.lang) && v.localService; }) || by(function (v) { return /^en[-_]GB/i.test(v.lang); }) ||
      by(function (v) { return /^en[-_]US/i.test(v.lang) && /Samantha/i.test(v.name); }) ||
      by(function (v) { return /^en[-_]US/i.test(v.lang); }) || by(function (v) { return /^en/i.test(v.lang); });
    return voice;
  }
  if (synth) { pickVoice(); if (synth.addEventListener) synth.addEventListener("voiceschanged", pickVoice); else synth.onvoiceschanged = pickVoice; }
  // Chrome stops long speech after ~15 s: keep it awake while speaking
  setInterval(function () { if (synth && synth.speaking && !synth.paused) synth.resume(); }, 5000);
  var nar = { slide: -1, sentences: [], i: 0, gen: 0, speaking: false, held: false, done: false };
  function sentencesOf(s) {
    var n = s.querySelector(".notes"); if (!n) return [];
    n = n.cloneNode(true); Array.prototype.forEach.call(n.querySelectorAll(".cue"), function (c) { c.remove(); });   // stage cues are for the speaker, not spoken
    var t = n.textContent.replace(/\s+/g, " ").trim();
    return (t.match(/[^.!?…]+(?:[.!?…]+["”’)]*|$)/g) || []).map(function (x) { return x.trim(); }).filter(Boolean);
  }
  function narStart(now) {           // only on a new slide, never on a fragment
    narStop();
    nar.slide = idx; nar.sentences = sentencesOf(slides[idx]); nar.i = 0; nar.done = false; nar.gen++;
    if (!(sound && narrate && synth)) { nar.done = true; return; }
    if (now) speakNext(nar.gen); else setTimeout(speakNext.bind(null, nar.gen), 450);
  }
  function narStop() { nar.gen++; nar.speaking = false; if (synth) synth.cancel(); }
  function speakNext(gen) {
    if (gen !== nar.gen || nar.held) return;
    if (nar.i >= nar.sentences.length) { nar.done = true; nar.speaking = false; onNarrationDone(); return; }
    var u = new SpeechSynthesisUtterance(nar.sentences[nar.i]);
    var v = voice || pickVoice();    // lazily: voices may arrive after the first click
    if (v) { u.voice = v; u.lang = v.lang; }   // else the browser's default voice
    synth.resume();
    u.rate = 1.02;
    nar.speaking = true;
    u.onend = function () {
      if (gen !== nar.gen) return;
      nar.speaking = false; nar.i++;
      onSentence(nar.i);
      if (!nar.held) speakNext(gen);
    };
    u.onerror = u.onend;
    synth.speak(u);
  }
  function narHold() {           // a clip starts: stop mid-sentence, repeat that sentence afterwards
    nar.held = true;
    if (nar.speaking && synth) { nar.gen++; nar.speaking = false; synth.cancel(); }
  }
  function narResume() {
    nar.held = false;
    if (nar.slide === idx && !nar.done && sound && narrate) { var g = ++nar.gen; setTimeout(function () { speakNext(g); }, 350); }
    else if (nar.done) onNarrationDone();
  }

  /* ---- clips ---- */
  var playing = null;
  function clipOf(btn) {
    if (!btn._a) {
      // data-video="#id": the clip is a <video class="talk"> on the slide, shown with its own sound while it plays
      btn._a = btn.dataset.video ? document.querySelector(btn.dataset.video) : new Audio(btn.dataset.audio);
      btn._a.preload = "auto";
      btn._a.addEventListener("ended", function () { clipEnded(btn); });
    }
    return btn._a;
  }
  function talkTile(btn, on) { var v = btn.dataset.video && btn._a, t = v && v.closest(".vtile"); if (t) t.classList.toggle("talking", on); }
  function playClip(btn) {
    if (playing && playing !== btn) stopClip(playing);
    var a = clipOf(btn);
    narHold();
    a.currentTime = 0; a.muted = false; talkTile(btn, true);
    var pr = a.play(); if (pr && pr.catch) pr.catch(function (err) { clipEnded(btn); toast("Audio clip blocked (" + (err && err.name || "error") + "): serve the repo root with python3 -m http.server. Narration continues."); });
    btn.classList.add("playing"); playing = btn; btn._played = true;
  }
  function stopClip(btn) { if (btn._a) btn._a.pause(); talkTile(btn, false); btn.classList.remove("playing"); if (playing === btn) playing = null; }
  function clipEnded(btn) { talkTile(btn, false); btn.classList.remove("playing"); if (playing === btn) playing = null; narResume(); }
  function stopAllClips() { Array.prototype.forEach.call(document.querySelectorAll(".clip.playing"), stopClip); nar.held = false; }
  document.addEventListener("click", function (e) {
    var b = e.target.closest(".clip"); if (!b) return;
    e.stopPropagation();
    if (b.classList.contains("playing")) { stopClip(b); narResume(); } else playClip(b);
  }, true);
  var autoClipT = 0;
  function autoClips(fromSentence) {
    if (!sound) return;
    var list = Array.prototype.filter.call(slides[idx].querySelectorAll(".clip[data-auto]"), function (b) { return !b._played && visible(b); });
    list.forEach(function (b) {
      var after = Number(b.dataset.after || 0);
      if (narrate && synth && after > 0) { if (fromSentence === after || (nar.done && fromSentence === -1)) playClip(b); }
      else if (fromSentence === undefined) { clearTimeout(autoClipT); autoClipT = setTimeout(function () { if (!b._played && slides[idx].contains(b)) playClip(b); }, 700); }
    });
  }
  function onSentence(n) {
    autoClips(n);
    if (through) { // reveal fragments in step with the words
      var fs = frags(slides[idx]); if (!fs.length || slides[idx].dataset.autoplay) return;
      var want = Math.ceil(fs.length * n / Math.max(1, nar.sentences.length));
      if (want > frag) show(idx, want, true);
    }
  }
  var advT = 0;
  function onNarrationDone() {
    autoClips(-1);
    if (!through) return;
    clearTimeout(advT);
    advT = setTimeout(function () { if (!playing) advance(); }, 900);
  }
  function advance() {
    var fs = frags(slides[idx]);
    if (frag < fs.length) { show(idx, fs.length, true); clearTimeout(advT); advT = setTimeout(advance, 1200); return; }
    if (idx < slides.length - 1) enter(idx + 1);
  }
  var silentT = 0;
  function silentThrough() { // play through without narration: the slide's planned seconds
    clearTimeout(silentT);
    if (!through || (sound && narrate && synth)) return;
    var ms = durations[idx] * 1000, fs = frags(slides[idx]), n = fs.length;
    if (n && !slides[idx].dataset.autoplay) fs.forEach(function (f, k) { setTimeout(function () { if (frag <= k) show(idx, k + 1, true); }, ms * (k + 1) / (n + 1)); });
    var go = function () { if (playing) { silentT = setTimeout(go, 500); return; } if (idx < slides.length - 1) enter(idx + 1); };
    silentT = setTimeout(go, ms);
  }

  /* ---- navigation ---- */
  function setHash() {
    var h = "#" + (idx + 1) + (frag < frags(slides[idx]).length ? "." + frag : "");
    if (location.hash !== h) { try { history.replaceState(null, "", h); } catch (e) { /* file:// quirks */ } }
  }
  function show(i, k, animate) {
    i = Math.max(0, Math.min(slides.length - 1, i));
    var changed = i !== idx;
    if (changed && idx >= 0) {
      stopChains(slides[idx]); clearInterval(autoTimer); autoTimer = 0; clearTimeout(advT); clearTimeout(silentT); clearTimeout(autoClipT);
      stopAllClips(); narStop(); resetCounters(slides[idx]);
      Array.prototype.forEach.call(slides[idx].querySelectorAll(".clip"), function (b) { b._played = false; });
      Array.prototype.forEach.call(slides[idx].querySelectorAll("video"), function (v) { v.pause(); });
    }
    idx = i;
    slides.forEach(function (s, j) { s.classList.toggle("active", j === idx); s.classList.toggle("past", j < idx); s.setAttribute("aria-hidden", j === idx ? "false" : "true"); });
    var sec = slides[idx].dataset.sec || "intro";
    Array.prototype.forEach.call(bg.children, function (l) { l.classList.toggle("on", l.dataset.sec === sec); });
    var fs = frags(slides[idx]);
    frag = Math.max(0, Math.min(fs.length, k));
    fs.forEach(function (f, j) { f.classList.toggle("on", j < frag); });
    chainsOf(slides[idx]).forEach(function (st) { updateChain(st, changed ? false : animate); });
    runCounters(slides[idx], document.documentElement.classList.contains("instant"));
    Array.prototype.forEach.call(slides[idx].querySelectorAll("video:not(.talk)"), function (v) { var p = v.play(); if (p && p.catch) p.catch(function () {}); });
    document.getElementById("hud-counter").textContent = (idx + 1) + " / " + slides.length;
    document.querySelector("#hud-progress i").style.width = ((idx + (fs.length ? frag / fs.length : 1)) / slides.length * 100).toFixed(2) + "%";
    if (!changed) autoClips();
    setHash();
  }
  function enter(i, now) { show(i, 0, false); startAuto(); narStart(now); autoClips(); silentThrough(); hud(); }
  function startAuto() {
    var ms = Number(slides[idx].dataset.autoplay || 0);
    clearInterval(autoTimer); autoTimer = 0;
    if (!ms) return;
    autoTimer = setInterval(function () {
      if (frag >= frags(slides[idx]).length) { clearInterval(autoTimer); autoTimer = 0; return; }
      show(idx, frag + 1, true);
    }, reduced ? Math.max(ms, 1200) : ms);
  }
  function next() {
    if (autoTimer) { clearInterval(autoTimer); autoTimer = 0; }
    if (frag < frags(slides[idx]).length) show(idx, frag + 1, true);
    else if (idx < slides.length - 1) enter(idx + 1);
  }
  function prev() {
    if (autoTimer) { clearInterval(autoTimer); autoTimer = 0; }
    if (frag > 0) show(idx, frag - 1, true);
    else if (idx > 0) { show(idx - 1, frags(slides[idx - 1]).length, false); narStart(); }
  }
  function fromHash() {
    var m = /^#(\d+)(?:\.(\d+))?$/.exec(location.hash);
    if (!m) return false;
    var i = Math.max(0, Math.min(slides.length - 1, Number(m[1]) - 1));
    show(i, m[2] !== undefined ? Number(m[2]) : frags(slides[i]).length, false);
    return true;
  }
  addEventListener("hashchange", function () { var before = idx; fromHash(); if (idx !== before) narStart(); });

  addEventListener("keydown", function (e) {
    if (e.metaKey || e.ctrlKey || e.altKey || startEl) return;
    var k = e.key;
    if (k === "ArrowRight" || k === "ArrowDown" || k === "PageDown" || k === " " || k === "Enter") { e.preventDefault(); next(); }
    else if (k === "ArrowLeft" || k === "ArrowUp" || k === "PageUp" || k === "Backspace") { e.preventDefault(); prev(); }
    else if (k === "Home") enter(0);
    else if (k === "End") enter(slides.length - 1);
    else if (k === "a" || k === "A") {
      if (!sound) sound = true;
      narrate = !narrate; hud(); toast(narrate ? "Narration on" + (voice ? " (" + voice.name + ")" : "") : "Narration off");
      if (narrate) narStart(true); else narStop();
    }
    else if (k === "p" || k === "P") {
      through = !through; hud(); toast(through ? "Play through on" : "Play through off");
      if (through) { if (sound && narrate && synth) { if (nar.done) onNarrationDone(); } else silentThrough(); } else { clearTimeout(advT); clearTimeout(silentT); }
    }
    else if (k === "m" || k === "M") {
      sound = !sound; hud(); toast(sound ? "Sound on" : "Sound off");
      if (!sound) { narStop(); stopAllClips(); } else if (narrate) narStart(true);
    }
    else if (k === "n" || k === "N") window.open(location.pathname.replace(/\.html$/, "-notes.html"), "_blank");
    else if (k === "f" || k === "F") { if (document.fullscreenElement) document.exitFullscreen(); else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen(); }
  });
  document.addEventListener("click", function (e) {
    if (startEl || e.target.closest("a, button, #start")) return;
    if (e.clientX < innerWidth * 0.15) prev(); else next();
  });

  spk.addEventListener("click", function (e) {
    e.stopPropagation();
    if (synth) synth.resume();
    sound = !sound; if (sound && !narrate) narrate = true;
    toast(sound ? "Sound on" : "Sound off");
    if (sound) { narStart(true); autoClips(); } else { narStop(); stopAllClips(); }
    hud();
  });

  /* ---- start overlay ---- */
  var startEl = null;
  function overlay() {
    startEl = document.createElement("div"); startEl.id = "start";
    startEl.innerHTML = '<div class="box"><h1>' + (document.body.dataset.brand || document.title) + '</h1>' +
      '<p>The slides narrate themselves and play the recorded clips. One click below lets the browser play sound.</p>' +
      '<div class="btns"><button class="primary" data-m="sound">Start with sound</button><button data-m="through">Play through, hands-free</button><button data-m="silent">Start silent</button></div>' +
      '<small>A narration · P play through · M sound · N notes page · F full screen</small></div>';
    document.body.appendChild(startEl);
    function go(m) {
      sound = m !== "silent"; narrate = sound; through = m === "through";
      if (synth) { synth.cancel(); synth.resume(); }
      startEl.remove(); startEl = null; removeEventListener("keydown", onKey, true);
      if (through && document.documentElement.requestFullscreen) { try { document.documentElement.requestFullscreen(); } catch (er) { /* optional */ } }
      enter(idx < 0 ? 0 : idx, true);   // speaks the first sentence inside this gesture
      hud();
    }
    function onKey(e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); go("sound"); } else if (e.key === "Escape") { e.stopPropagation(); go("silent"); } }
    addEventListener("keydown", onKey, true);
    startEl.addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) go(b.dataset.m); });
  }

  function init() {
    document.documentElement.classList.add("instant");
    setTimeout(function () { document.documentElement.classList.remove("instant"); }, 300);
    slides.forEach(function (s) { chainsOf(s); });
    if (!fromHash()) show(0, 0, false);
    hud();
    if (!quiet) overlay(); else startAuto();
  }
  var ready = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
  ready.then(function () {
    slides.forEach(function (s) { Array.prototype.forEach.call(s.querySelectorAll(".chain"), function (c) { buildChain(c); }); });
    if (idx >= 0) show(idx, frag, false);
    if (params.get("fontcheck") === "1") {
      document.body.setAttribute("data-museo-700", String(document.fonts.check('700 40px "MuseoSans"')));
    }
  });
  init();

  /* ---------------- notes page: thumbnails at their final state, a timer for rehearsal ---------------- */
  function initNotes() {
    Array.prototype.forEach.call(document.querySelectorAll(".f, .st"), function (f) { f.classList.add("on"); });
    Array.prototype.forEach.call(document.querySelectorAll(".count"), function (el) { setCount(el, Number(el.dataset.to)); });
    var draw = function () { Array.prototype.forEach.call(document.querySelectorAll(".chain"), function (c) { updateChain(buildChain(c), null); }); };
    draw(); (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve()).then(draw);
    var t = document.querySelector(".nv-timer"); if (!t) return;
    var started = 0, tick = 0, target = Number(t.dataset.target || 240);
    t.title = "click: start / reset the rehearsal timer";
    t.addEventListener("click", function () {
      if (started) { clearInterval(tick); started = 0; t.textContent = "0:00 / " + fmt(target); t.classList.remove("over"); return; }
      started = performance.now();
      tick = setInterval(function () { var s = (performance.now() - started) / 1000; t.textContent = fmt(s) + " / " + fmt(target); t.classList.toggle("over", s > target); }, 250);
    });
  }
})();
