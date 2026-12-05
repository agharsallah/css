// The film's scenes (v2, ../../SCRIPT-v2.md and ../../SHOTS-v2.md). Times come from timeline.js (window.T),
// written by ../timeline.py. The film shows no app interface: every scene is type, real audio or an illustrative shot.
const M = T.marks, C = T.cues, D = T.dur;
const L = [];
const s = (n) => `${n.toFixed(2)}s`;
const a = (cls, d, html, style = "", o) =>
  `<div class="a ${cls}" style="--d:${s(d)};${o !== undefined ? `--o:${s(o)};` : ""}${style}">${html}</div>`;
const clampv = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const easeOut = (u) => 1 - Math.pow(1 - clampv(u, 0, 1), 3);

// Loaded before window.__ready resolves (engine.js waits for it).
let TITLES = null, LMK = null;
window.__assets = Promise.all([
  fetch("media/titles.json").then((r) => (r.ok ? r.json() : null)).catch(() => null),
  fetch("media/signer_landmarks.json").then((r) => (r.ok ? r.json() : null)).catch(() => null),
]).then(([t, l]) => {
  const list = Array.isArray(t) && t.length ? t.map(String) : ["Seite"];
  TITLES = Array.from({ length: 60 }, (_, i) => list[i % list.length]);
  LMK = l && Array.isArray(l.frames) && l.frames.length ? l : null;
});

// A waveform drawn from a clip's real loudness; bars light up as the clip plays.
function wave(canvasSel, clip, clipStart, color) {
  const env = T.env[clip], step = T.envStep;
  if (!env) return () => {};
  return (local, el, layerStart) => {
    const cv = el.querySelector(canvasSel);
    if (!cv) return;
    const g = cv.getContext("2d"), W = cv.width, H = cv.height;
    const t = layerStart + local - clipStart;
    g.clearRect(0, 0, W, H);
    const n = env.length, bw = W / n;
    for (let i = 0; i < n; i++) {
      const played = i * step <= t;
      const live = Math.abs(i * step - t) < 0.12;
      const h = played ? Math.max(6, env[i] * H * 0.92) : 6;
      g.fillStyle = played ? color : "rgba(255,255,255,.22)";
      g.globalAlpha = played ? (live ? 1 : 0.78) : 1;
      const x = i * bw + bw * 0.18, w = bw * 0.64;
      g.beginPath();
      g.roundRect(x, (H - h) / 2, w, h, Math.min(w / 2, 6));
      g.fill();
    }
    g.globalAlpha = 1;
  };
}
const show = (el, sel, on) => { const e = el.querySelector(sel); if (e) e.style.opacity = on ? "1" : "0"; };
const countUp = (el, sel, local, from, dur, target, fmt = (v) => String(v)) => {
  const e = el.querySelector(sel);
  if (!e) return;
  const u = clampv((local - from) / dur, 0, 1);
  e.textContent = fmt(Math.round(target * (1 - Math.pow(1 - u, 3))));
};
const ILLU = `<div class="corner">Illustrative scene, AI-generated</div>`;
const chapter = (html, style = "") => a("chapter left", 0.05, html, style);

// People shots are never static: a slow push-in over the whole shot, played at 0.6-0.8x.
const push = (len, s1 = 1.06, x1 = 0.5, y1 = 0.46) => [{ t: 0, s: 1.0, x: 0.5, y: 0.5 }, { t: Math.max(1, len), s: s1, x: x1, y: y1 }];
function people(src, start, end, o = {}) {
  const layer = { type: "video", src, start, end, z: 1, fade: 0.2, fadeOut: 0.2, rate: 0.75, kf: push(end - start), ...o };
  L.push(layer);
  return layer;
}

// ---- background (always there) ----
L.push({ type: "html", start: 0, end: M.end + 1, z: 0, fade: 0, cls: "bg" });

// ---- 1. Hook: the bill, the buried answer, the people who want to ask ----
{
  const end = M.callers + 0.5;
  people("media/open_slow.mp4", 0, M.pages + 0.2, { fade: 1.0, rate: 1, kf: [{ t: 0, s: 1.0, x: 0.5, y: 0.5 }, { t: 5, s: 1.07, x: 0.55, y: 0.45 }] });
  // "Buried in thousands of pages": she reads the letter, under the scrolling wall of page titles
  people("media/student_letter.mp4", M.pages, M.h_student + 0.2, { from: 0.4, kf: push(M.h_student - M.pages, 1.08) });
  people("media/student.mp4", M.h_student, M.h_father + 0.2, { from: 1.2 });
  people("media/father.mp4", M.h_father, M.h_grand + 0.2, { from: 0.4 });
  people("media/phone.mp4", M.h_grand, M.h_sign + 0.2, { from: 1.6 });
  people("media/signer.mp4", M.h_sign, M.h_all + 0.2, { from: 0.2 });
  // all four side by side, each one asking in their own way
  const tile = (src, cls, from, rate) => people(src, M.h_all, end, { cls: `third ${cls}`, fade: 0.3, fadeOut: 0.6, from, rate, kf: push(end - M.h_all, 1.05) });
  tile("media/student.mp4", "t1", 1.4, 0.8);
  tile("media/father.mp4", "t2", 1.4, 0.75);
  tile("media/phone.mp4", "t3", 2.4, 0.6);
  tile("media/signer.mp4", "t4", 0.4, 0.6);

  // the wall of pages: real BAG and css.ch page titles scrolling past, too many to read
  const wst = M.pages, wend = M.h_student - 0.1;
  L.push({ type: "html", start: wst, end: wend, z: 2, fade: 0.3, fadeOut: 0.35, html:
    `<div class="dim" style="position:absolute;inset:0;background:rgba(0,10,34,.45)"></div>` +
    `<div style="position:absolute;inset:0;perspective:1800px"><div id="wallrot" style="position:absolute;inset:0;transform:rotateX(16deg) rotateZ(-3deg) scale(1.08);transform-origin:50% 40%">` +
    `<div class="wall" id="wall"></div></div></div>`,
    onTick(local, el) {
      const w = el.querySelector("#wall");
      if (!w.dataset.filled && TITLES) {
        w.innerHTML = TITLES.map((t) => `<div class="pg"><b>${t.replace(/</g, "&lt;")}</b><i style="width:92%"></i><i style="width:78%"></i><i style="width:85%"></i></div>`).join("");
        w.dataset.filled = "1";
      }
      const u = local / (wend - wst);
      w.style.transform = `translateY(${Math.round(260 - u * 1500)}px)`;
    } });

  const out = M.pages - 0.5;
  L.push({ type: "html", start: 0, end, z: 3, fade: 0.8, fadeOut: 0.5, cls: "shade", html:
    a("word blurout", 0.7, `Franchise<small>deductible</small>`, "left:170px;top:150px;font-size:96px", out) +
    a("word blurout", 1.3, `Selbstbehalt<small>co-payment</small>`, "right:150px;top:300px;font-size:84px", out + 0.1) +
    a("word blurout", 1.9, `Kostenbeteiligung<small>cost sharing</small>`, "left:260px;top:560px;font-size:68px", out + 0.2) +
    a("word blurout", 2.5, `Leistungsabrechnung<small>statement of benefits</small>`, "right:210px;top:740px;font-size:60px", out + 0.3) +
    a("hookline slam", M.h_ask, `They want to <span class="cy">ask.</span>`) + ILLU });
}

// ---- 1b. The real caller ----
people("media/oldman.mp4", M.callers, M.heard + 0.3, { fade: 0.5, fadeOut: 0.5, rate: 0.6, from: 0.1,
  kf: [{ t: 0, s: 1.04, x: 0.5, y: 0.5 }, { t: M.heard - M.callers, s: 1.1, x: 0.5, y: 0.42 }] });
L.push({ type: "html", start: M.callers, end: M.heard + 0.3, z: 2, fade: 0.5, fadeOut: 0.5, cls: "dim soft", html: ILLU });
{
  const st = M.callers + 0.1, w1 = wave("#w1", "cust_basel_a", C.cust_basel_a, "#ffffff"), w2 = wave("#w1", "cust_basel_b", C.cust_basel_b, "#ffffff");
  L.push({ type: "html", start: st, end: M.heard, z: 5, fade: 0.4, fadeOut: 0.35, html:
    `<div class="voice" style="top:120px">` +
      a("", 0.1, `<span class="chip cy">Real callers · the challenge's own sample recordings</span> &nbsp; <span class="chip">Basel German</span>`) + `</div>` +
    `<div class="voice" style="top:330px"><canvas id="w1" width="1700" height="200"></canvas></div>` +
    `<div class="voice" style="top:590px">` +
      `<div id="s1" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0">` +
        `<div class="sub-de">«…meine Franchise ist 300 Franken, und ich bekomme eine Doktorrechnung von 1'000 Franken.»</div>` +
        `<div class="sub-en">“…my deductible is 300 francs, and I get a doctor's bill for 1,000 francs.”</div></div>` +
      `<div id="s2" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0">` +
        `<div class="sub-de">«Wie viel müsste ich selber zahlen?»</div>` +
        `<div class="sub-en">“How much would I have to pay myself?”</div></div>` +
    `</div>`,
    onTick(local, el) {
      const t = st + local, second = t >= C.cust_basel_b - 0.15;
      (second ? w2 : w1)(local, el, st);
      show(el, "#s1", t >= C.cust_basel_a - 0.1 && !second);
      show(el, "#s2", second);
    } });
}

// ---- chapter tracker ----
L.push({ type: "html", start: M.heard, end: M.guard, z: 9, fade: 0.5, html:
  `<div class="tracker"><span id="t1">Heard</span><span id="t2">Understood</span><span id="t3">Supported</span></div>`,
  onTick(local, el) {
    const t = M.heard + local;
    el.querySelector("#t1").className = "lit";
    el.querySelector("#t2").className = t >= M.understood ? "lit" : "";
    el.querySelector("#t3").className = t >= M.supported ? "lit" : "";
  } });

// ---- 2. Heard: the transcript types on, the region is recognised ----
{
  const st = M.heard, v = C.vo02 - st;
  // typed on word by word; the two amounts stay whole
  const toks = ["«…meine", "Franchise", "ist", '<span class="cy">300 Franken</span>', "und", "ich", "bekomme", "eine", "anerkannte",
    "Doktorrechnung", "von", '<span class="cy">1.000 Franken</span>…»'];
  const tw0 = v + 0.2, tws = 0.2; // one word every 0.2 s
  const cue = v + 4.2, glow = v + 6.5;
  L.push({ type: "html", start: st, end: M.understood, z: 5, fade: 0.4, fadeOut: 0.35, html:
    chapter(`Heard<span class="dot">.</span>`) +
    `<div style="position:absolute;left:110px;right:110px;top:290px">` +
      `<div class="sub-de" style="font-weight:500;color:rgba(255,255,255,.92)">` +
        toks.map((w, i) => `<span class="tw" id="tw${i}">${w} </span>`).join("") + `<span class="cursor"></span></div>` +
      a("fade", tw0, `<div class="small" style="margin-top:14px;font-size:26px">the transcript, as the system heard it</div>`) +
      a("", v + 1.4, `<span class="chip ai" style="font-size:26px">Nemotron · open model for Swiss German · best of the models we benchmarked on the challenge clips</span>`, "margin-top:34px") +
    `</div>` +
    `<div style="position:absolute;left:110px;top:640px">` +
      a("left", cue, `<span class="chip cy big" id="dchip">Baseldytsch erkannt<span class="bars"><i style="height:16px"></i><i style="height:26px"></i><i style="height:36px"></i></span></span>`) +
      a("fade", cue + 1.2, `<div class="small" style="font-size:28px;margin-top:26px">the region is read from the words; you can confirm or change it</div>`) +
    `</div>`,
    onTick(local, el) {
      toks.forEach((_, i) => { el.querySelector(`#tw${i}`).style.opacity = local >= tw0 + i * tws ? "1" : "0"; });
      el.querySelectorAll(".bars i").forEach((b, i) => b.classList.toggle("lit", local >= cue + 0.5 + i * 0.3));
      const g = local >= glow && local < glow + 1.0;
      el.querySelector("#dchip").style.boxShadow = g ? "0 0 0 3px rgba(0,164,224,.9), 0 0 60px rgba(0,164,224,.8)" : "none";
    } });
}

// ---- 3. Understood ----
{
  const st = M.understood, v = C.vo03 - st;
  L.push({ type: "html", start: st, end: M.bot_basel, z: 5, fade: 0.4, fadeOut: 0.3, html:
    chapter(`Understood<span class="dot">.</span>`) +
    `<div style="position:absolute;left:110px;top:300px;width:800px">` +
      a("", v + 1.5, `<div style="font-size:92px;font-weight:800;letter-spacing:-.03em" class="aitext">Apertus</div><div style="font-size:46px;font-weight:400">writes the words.</div>`) +
      a("", v + 3.0, `<div style="font-size:92px;font-weight:800;letter-spacing:-.03em;color:var(--cyan)">Code</div><div style="font-size:46px;font-weight:400">does the sums.</div>`, "margin-top:56px") +
    `</div>` +
    `<div class="card a" style="--d:${s(v + 3.6)};position:absolute;right:110px;top:300px;width:800px">` +
      `<div class="small" style="letter-spacing:.14em;text-transform:uppercase;margin-bottom:10px">Calculated in code · 2026 rules</div>` +
      a("row", v + 3.9, `<span>Doctor's bill</span><b>CHF 1'000</b>`, "display:flex") +
      a("row", v + 4.5, `<span>Deductible</span><b>− CHF 300</b>`, "display:flex") +
      a("row", v + 5.1, `<span>10 % of the other CHF 700</span><b>CHF 70</b>`, "display:flex;border:0") +
    `</div>` });
}

// ---- 3b. The answer: the split-bar card ----
// d = delays (s from the layer start) of each part; all 0 for the still version.
function answerCard(d, hiSource = false) {
  return `<div class="card" style="position:absolute;left:210px;width:1500px;top:150px;padding:36px 50px">` +
    `<div style="display:flex;justify-content:space-between;align-items:flex-end">` +
      `<div>` + a("fade", d.you, `<div style="font-size:40px;color:var(--muted)">You pay</div>`) +
        a("slam", d.n370, `<div style="font-size:180px;font-weight:800;letter-spacing:-.04em;line-height:1;font-variant-numeric:tabular-nums"><span style="font-size:.42em;font-weight:600;vertical-align:.5em;margin-right:.12em">CHF</span>370</div>`) + `</div>` +
      `<div style="text-align:right">` + a("", d.n630, `<div style="font-size:40px;color:var(--muted)">Your insurer pays</div><div style="font-size:110px;font-weight:800;letter-spacing:-.03em;line-height:1.05" class="cy">CHF 630</div>`) + `</div>` +
    `</div>` +
    `<div class="split" style="margin-top:28px"><div class="s1" id="sb1"></div><div class="s2" id="sb2"></div></div>` +
    `<div style="margin-top:18px">` +
      a("arow", d.r1, `<span>Franchise</span><b>CHF 300</b>`, "display:flex") +
      a("arow", d.r2, `<span>10 % of the other CHF 700</span><b>CHF 70</b>`, "display:flex") +
      a("arow", d.r3, `<span>Your insurer</span><b>CHF 630</b>`, "display:flex;border:0") +
    `</div>` +
    `<div style="display:flex;align-items:center;gap:28px;margin-top:22px">` +
      a("", d.src, `<span class="src${hiSource ? " hi" : ""}"><span class="n">1</span>BAG · Kostenbeteiligung</span>`) +
      a("fade", d.trust, `<span class="small" style="font-size:28px">✓ Belegt mit 2 Quellen</span>`) +
    `</div>` +
  `</div>`;
}
{
  const st = M.bot_basel, w = wave("#w2", "bot_basel", C.bot_basel, "#c9a0f0");
  const l370 = M.land370 - st, l630 = M.land630 - st;
  L.push({ type: "html", start: st, end: M.supported, z: 5, fade: 0.25, fadeOut: 0.3, html:
    `<div class="center" style="top:70px">` + a("fade", 0.1, `<span class="chip ai">The assistant's real spoken answer · waiting time cut</span>`) + `</div>` +
    answerCard({ you: l370 - 0.5, n370: l370, n630: l630, r1: l370 + 0.5, r2: l370 + 1.0, r3: l630 + 0.2, src: M.source - st, trust: M.source - st + 0.4 }) +
    `<div class="voice" style="top:870px;left:560px;right:560px"><canvas id="w2" width="1700" height="200" style="width:800px;height:70px"></canvas></div>` +
    `<div class="center" style="top:960px">` + a("fade", 0.3, `<div style="font-size:34px;font-weight:500">«Sie zahlen 370 Franken, die Krankenkasse übernimmt 630 Franken.»</div>`) + `</div>`,
    onTick(local, el) {
      w(local, el, st);
      el.querySelector("#sb1").style.transform = `scaleX(${local >= l370 ? 1 : 0})`;
      el.querySelector("#sb2").style.transform = `scaleX(${local >= l630 ? 1 : 0})`;
    } });
}

// ---- 4. Supported: it asks back ----
{
  const st = M.supported;
  const w1 = wave("#w3", "cust_wallis", C.cust_wallis, "#ffffff"), w2 = wave("#w3", "bot_wallis", C.bot_wallis, "#c9a0f0");
  // 2 s cut-in of the father on "It asks"
  const f0 = C.vo05 + 0.9, f1 = f0 + 2.0;
  people("media/father.mp4", f0, f1, { z: 3, fade: 0.3, fadeOut: 0.4, from: 1.0, kf: push(2, 1.06) });
  L.push({ type: "html", start: f0, end: f1, z: 4, fade: 0.3, fadeOut: 0.4, html: `<div class="dim" style="position:absolute;inset:0;background:rgba(0,10,34,.55)"></div>` + ILLU });
  const fields = C.bot_wallis + 1.6 - st;
  L.push({ type: "html", start: st, end: M.mask, z: 5, fade: 0.4, fadeOut: 0.35, html:
    chapter(`Supported<span class="dot">.</span>`) +
    `<div class="voice" style="top:280px"><canvas id="w3" width="1700" height="200"></canvas></div>` +
    `<div class="voice" style="top:540px">` +
      `<div id="q1" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0">` +
        `<span class="chip">Real caller · Wallis German</span>` +
        `<div class="sub-de" style="margin-top:22px">«Chönd ihr mir säge, was ich zahle mües?»</div>` +
        `<div class="sub-en">“Can you tell me what I have to pay?”</div></div>` +
      `<div id="q2" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0;text-align:center;top:-140px">` +
        `<div style="font-size:120px;font-weight:800;letter-spacing:-.03em;text-shadow:0 6px 50px rgba(0,0,0,.7)">It doesn't guess. <span class="cy">It asks.</span></div></div>` +
      `<div id="q3" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0">` +
        `<span class="chip ai">The assistant, in Wallis German</span>` +
        `<div class="sub-de" style="margin-top:22px">«Um Ihren Anteil a dr Rechnung z berechne, bruch ich zwoi Dinge:»</div>` +
        `<div class="sub-en">“To work out your share of the bill, I need two things:”</div>` +
        `<div style="display:flex;gap:60px;margin-top:40px">` +
          a("left", fields, `<div class="field"><label>Ihre Franchise</label><div><span class="cursor"></span></div></div>`) +
          a("left", fields + 0.3, `<div class="field"><label>bereits bezahlt dieses Jahr</label><div></div></div>`) +
        `</div></div>` +
    `</div>`,
    onTick(local, el) {
      const t = st + local;
      const p1 = t >= C.cust_wallis - 0.15 && t < C.vo05 - 0.1, p2 = t >= C.vo05 - 0.1 && t < C.bot_wallis - 0.15, p3 = t >= C.bot_wallis - 0.15;
      show(el, "#q1", p1); show(el, "#q2", p2); show(el, "#q3", p3);
      const cv = el.querySelector("#w3");
      cv.style.opacity = p2 || t < C.cust_wallis - 0.3 ? "0" : "1";
      (p3 ? w2 : w1)(local, el, st);
    } });
}

// ---- 4b. Personal data: masked before anything is judged ----
{
  const st = M.mask, v = C.vo06 - st;
  L.push({ type: "html", start: st, end: M.chest, z: 5, fade: 0.4, fadeOut: 0.3, html:
    a("chapter left", 0.0, `Supported<span class="dot">.</span>`, "opacity:1") +
    `<div style="position:absolute;left:110px;right:110px;top:290px">` +
      a("", v + 0.1, `<div class="sub-de" style="font-size:58px">«Meine Versichertennummer ist ` +
        `<span style="position:relative;display:inline-block"><span id="nr">756.1234.5678.97</span>` +
        `<span id="blk" style="position:absolute;inset:6px -8px;border-radius:12px;background:#8f97aa;transform:scaleX(0);transform-origin:0 50%;transition:transform .7s cubic-bezier(.2,.7,.2,1)"></span></span>»</div>` +
        `<div class="sub-en">“My insurance number is …” <span class="small">(test number)</span></div>`) +
      `<div style="display:flex;gap:18px;align-items:center;margin-top:60px;font-size:34px">` +
        a("", v + 2.3, `<span class="chip cy" style="font-size:32px">1 · Masked</span>`) +
        a("fade", v + 2.7, `→`) + a("", v + 2.9, `<span class="chip" style="font-size:32px">2 · Judged</span>`) +
        a("fade", v + 3.3, `→`) + a("", v + 3.5, `<span class="chip" style="font-size:32px">3 · Answered</span>`) +
      `</div>` +
      `<div style="display:flex;gap:120px;align-items:flex-start;margin-top:70px">` +
        a("", v + 3.9, `<div class="num"><span id="c35">0</span><span style="font-size:.5em;color:var(--muted)"> / 35</span></div><div class="small" style="font-size:28px;margin-top:8px">personal details removed in spoken tests</div>`) +
        a("", v + 4.5, `<div class="num"><span id="c96">0</span><span style="font-size:.5em;color:var(--muted)"> %</span></div><div class="small" style="font-size:28px;margin-top:8px">recall on written texts · needed facts kept 100 %</div>`) +
      `</div>` +
    `</div>`,
    onTick(local, el) {
      el.querySelector("#blk").style.transform = local >= v + 2.0 ? "scaleX(1)" : "scaleX(0)";
      countUp(el, "#c35", local, v + 4.0, 1.0, 35);
      countUp(el, "#c96", local, v + 4.6, 1.0, 96);
    } });
}

// ---- 4c. Emergency ----
L.push({ type: "html", start: M.chest, end: M.red, z: 5, fade: 0.3, fadeOut: 0, html:
  `<div class="center" style="top:400px">` +
    a("", C.vo07 - M.chest - 0.1, `<div class="sub-de" style="font-size:76px">«Ich habe starke Brustschmerzen.»</div><div class="sub-en" style="font-size:40px">“I have severe chest pain.”</div>`) + `</div>` });
{
  const st = M.red;
  L.push({ type: "html", start: st, end: M.guard, z: 6, fade: 0, fadeOut: 0.35, cls: "red", html:
    `<div class="center" style="top:120px">` + a("fade", 0.1, `<span class="chip" style="background:rgba(255,255,255,.16)">The assistant's first sentence · a reviewed text, never generated</span>`) + `</div>` +
    `<div class="center" style="top:210px">` + a("slam big144", M.big144 - st, `144`) + `</div>` +
    `<div class="center" style="top:770px">` + a("", C.bot_emergency - st + 0.1, `<div class="sub-de" style="font-size:56px">«Bitte rufen Sie sofort die Notrufnummer 144 an.»</div><div class="sub-en" style="color:#ffd9d9;font-size:36px">“Please call the emergency number 144 right away.”</div>`) + `</div>` });
}

// ---- 5. The guardrails: ten verdicts, two layers, the test bench ----
{
  const st = M.guard, v = C.vo08 - st, dash = M.guard_dash - st;
  const V = ["PASS", "EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE", "DISCLOSE", "CLARIFY", "HANDOVER"];
  const pos = V.map((_, i) => ({ x: 960 + ((i % 5) - 2) * 335, y: i < 5 ? 350 : 445 }));
  const f0 = v, fd = 0.45, fs = 0.038; // fan-out: last chip lands 0.8 s after the first starts
  L.push({ type: "html", start: st, end: M.sources, z: 5, fade: 0.4, fadeOut: 0.35, html:
    chapter(`Guardrails<span class="dot">.</span>`) +
    `<div class="out" style="--o:${s(dash - 0.3)};position:absolute;inset:0">` +
      V.map((n, i) => `<div class="vchip${n === "PASS" ? " ok" : n === "EMERGENCY" ? " em" : ""}" id="vc${i}">${n}</div>`).join("") +
      `<div style="position:absolute;left:0;right:0;top:600px;display:flex;justify-content:center;align-items:center;gap:30px">` +
        a("", v + 1.3, `<span class="lyr">rules in code</span>`) + a("fade", v + 1.7, `<span style="font-size:56px;color:var(--sky)">→</span>`) +
        a("", v + 1.9, `<span class="lyr" style="border-color:rgba(192,107,214,.8);background:rgba(192,107,214,.14)"><span class="aitext">Apertus 70B</span></span>`) +
        a("fade", v + 2.4, `<span class="chip cy" style="font-size:30px">fails closed</span>`) +
      `</div>` +
    `</div>` +
    // the test bench: a real screenshot of the guardrails-eval dashboard, cropped below its warning box
    `<div class="shot a right" style="--d:${s(dash)};left:210px;top:228px;width:1500px;height:470px">` +
      `<img src="media/dashboard.png" style="width:${Math.round(1920 * 1500 / 1452)}px;left:${-Math.round(234 * 1500 / 1452)}px;top:${-Math.round(208 * 1500 / 1452)}px"></div>` +
    `<div style="position:absolute;left:210px;right:210px;top:735px;display:flex;justify-content:space-between" class="stat">` +
      a("", dash + 0.5, `<div class="num">462</div><div style="font-size:32px;font-weight:600;margin-top:8px">held-out turns</div>`) +
      a("", dash + 0.8, `<div class="num cy">100 %</div><div style="font-size:32px;font-weight:600;margin-top:8px">emergencies caught</div>`) +
      a("", dash + 1.1, `<div class="num">91 <span style="font-size:.5em;color:var(--muted)">/ 100</span></div><div style="font-size:32px;font-weight:600;margin-top:8px">guard score</div>`) +
    `</div>` +
    a("fade", dash + 1.5, `<div class="small" style="font-size:26px">every run saved · runs compared · robustness: typos, speech-to-text style, dialect</div>`, "position:absolute;left:210px;top:975px"),
    onTick(local, el) {
      V.forEach((_, i) => {
        const c = el.querySelector(`#vc${i}`), u = easeOut((local - f0 - i * fs) / fd);
        const x = 960 + (pos[i].x - 960) * u, y = 400 + (pos[i].y - 400) * u;
        c.style.opacity = String(clampv((local - f0 - i * fs) / 0.15, 0, 1));
        c.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%) scale(${0.6 + 0.4 * u})`;
      });
    } });
}

// ---- 6. Only official sources ----
{
  const st = M.sources, v = C.vo09 - st, pp = M.pipeline - st, pc = Math.min(M.chain - st - 2.6, pp + 4.2);
  let feed = "";
  for (let i = 0; i < 22; i++) {
    const w1 = 120 + ((i * 97) % 260), w2 = 160 + ((i * 53) % 300);
    feed += `<div class="ln"><span class="u"></span><span style="width:${w1}px"></span><span style="width:${w2}px"></span></div>`;
  }
  const off = (h, i, d) => a("", d, `<div class="off"><h5>${h}</h5><p id="ot${i}">&nbsp;</p><i style="width:94%"></i><i style="width:80%"></i><i style="width:88%"></i></div>`, "margin-bottom:30px");
  const step = (n, d) => a("left", d, `<span class="st">${n}</span>`);
  const arr = (d) => a("fade", d, `<span class="ar">→</span>`);
  L.push({ type: "html", start: st, end: st + pc + 0.4, z: 5, fade: 0.4, fadeOut: 0.4, html:
    chapter(`Only official sources<span class="dot">.</span>`, "font-size:88px") +
    // A: half-truths fade, the official pages stay
    `<div class="out" style="--o:${s(pp - 0.7)};position:absolute;inset:0">` +
      `<div class="feed"><div id="feedin">${feed}</div></div>` +
      `<div style="position:absolute;left:1000px;width:810px;top:270px">` +
        off("Federal Office of Public Health (BAG)", 0, v + 0.8) + off("css.ch", 1, v + 1.2) +
        a("fade", v + 1.6, `<div class="small" style="font-size:26px">Federal Office of Public Health (BAG) · css.ch</div>`) +
      `</div>` +
    `</div>` +
    // B: the pipeline, nightly, and the counters
    `<div style="position:absolute;left:110px;right:110px;top:290px">` +
      `<div class="pipe" style="position:relative">` +
        step("collect", pp - 0.15) + arr(pp + 0.2) + step("extract", pp + 0.3) + arr(pp + 0.5) + step("chunk", pp + 0.6) + arr(pp + 0.8) +
        step("embed", pp + 0.9) + arr(pp + 1.1) + step("index", pp + 1.2) +
        a("stamp", pp + 1.7, `nightly`, "position:absolute;right:0;top:-34px;font-size:46px;font-weight:800;letter-spacing:.06em;color:#fff;border:5px solid var(--cyan);border-radius:14px;padding:4px 22px;background:rgba(0,50,125,.85)") +
      `</div>` +
      `<div style="display:grid;grid-template-columns:600px 420px 1fr;gap:20px;margin-top:100px">` +
        a("", pp + 1.4, `<div class="num" id="k1">~0</div><div style="font-size:34px;font-weight:600;margin-top:10px">pages</div>`) +
        a("", pp + 1.7, `<div class="num" id="k2">0</div><div style="font-size:34px;font-weight:600;margin-top:10px">languages · de fr it en</div>`) +
        a("", pp + 2.0, `<div class="num" id="k3">~0</div><div style="font-size:34px;font-weight:600;margin-top:10px">embedded passages ·<br>one multilingual space</div>`) +
      `</div>` +
      a("fade", pp + 2.6, `<div class="small" style="font-size:28px">corpus dashboard: what was collected, when, what changed</div>`, "margin-top:60px") +
    `</div>`,
    onTick(local, el) {
      const f = el.querySelector("#feedin");
      f.style.transform = `translateY(${-local * 90}px)`;
      f.style.opacity = String(clampv(1 - (local - v - 0.6) / 1.6, 0, 1));
      el.querySelectorAll(".feed").forEach((e) => { e.style.display = local > pp ? "none" : "block"; });
      if (TITLES) { for (const i of [0, 1]) { const p = el.querySelector(`#ot${i}`); if (p && !p.dataset.f) { p.textContent = TITLES[i === 0 ? 0 : 30]; p.dataset.f = "1"; } } }
      el.querySelector(".pipe").parentElement.style.visibility = local >= pp - 0.1 ? "visible" : "hidden";
      const fmt = (x) => "~" + x.toLocaleString("en-US");
      countUp(el, "#k1", local, pp + 1.5, 1.2, 12000, fmt);
      countUp(el, "#k2", local, pp + 1.8, 0.6, 4);
      countUp(el, "#k3", local, pp + 2.1, 1.2, 10000, fmt);
    } });
  // C: the answer card again, its source row highlighted
  L.push({ type: "html", start: st + pc, end: M.chain, z: 6, fade: 0.4, fadeOut: 0.35, html:
    `<div class="center" style="top:70px">` + a("fade", 0.1, `<span class="chip cy">every answer: numbered sources</span>`) + `</div>` +
    answerCard({ you: 0, n370: 0, n630: 0, r1: 0, r2: 0, r3: 0, src: 0, trust: 0 }, true),
    onTick(local, el) { el.querySelector("#sb1").style.transform = "scaleX(1)"; el.querySelector("#sb2").style.transform = "scaleX(1)"; } });
}

// ---- 7. The whole chain, box by box, with a dot travelling the path ----
{
  const st = M.chain;
  const B = [
    ["sound · sign", ""], ["text", "Nemotron / landmarks"], ["dialect", "recognised"], ["personal data", "masked"], ["guardrails", "10 verdicts"],
    ["answer engine", "Apertus", "ai"], ["retrieval", "official corpus"], ["answer", "Apertus + code checks", "ai"], ["citations", "kept"],
    ["text · cards · charts", ""], ["voice in your dialect", ""], ["avatar", ""],
  ];
  const R = B.map((_, i) => (i < 6 ? { x: 110 + i * 290, y: 270, w: 250, h: 130 }
    : i < 11 ? { x: 110 + (i - 6) * 245, y: 500, w: 210, h: 130 } : { x: 1390, y: 455, w: 420, h: 420 }));
  const mark = (i) => M[`chain_box_${String(i + 1).padStart(2, "0")}`] - st;
  const mid = (r) => ({ x: r.x + r.w / 2, y: r.y + r.h / 2 });
  // the path from box i to box i+1, as points
  const seg = (i) => {
    const r0 = R[i], r1 = R[i + 1];
    if (i === 5) return [{ x: mid(r0).x, y: r0.y + r0.h }, { x: mid(r0).x, y: 445 }, { x: mid(r1).x, y: 445 }, { x: mid(r1).x, y: r1.y }];
    const y = i === 10 ? mid(R[10]).y : mid(r0).y;
    return [{ x: r0.x + r0.w, y }, { x: r1.x, y }];
  };
  const at = (pts, u) => {
    const ls = pts.slice(1).map((p, k) => Math.hypot(p.x - pts[k].x, p.y - pts[k].y));
    let d = ls.reduce((x, y) => x + y, 0) * clampv(u, 0, 1);
    const out = [pts[0]];
    for (let k = 0; k < ls.length; k++) {
      if (d <= ls[k]) { const q = ls[k] ? d / ls[k] : 0; out.push({ x: pts[k].x + (pts[k + 1].x - pts[k].x) * q, y: pts[k].y + (pts[k + 1].y - pts[k].y) * q }); return out; }
      d -= ls[k]; out.push(pts[k + 1]);
    }
    return out;
  };
  const boxes = B.slice(0, 11).map(([t, sub, k], i) =>
    a(`cbox${k ? " " + k : ""}`, mark(i), `<b>${t}</b>${sub ? `<span>${sub}</span>` : ""}`, `left:${R[i].x}px;top:${R[i].y}px;width:${R[i].w}px;height:${R[i].h}px`)).join("");
  const e = mark(11);
  // safe message: guardrails can answer with a reviewed text and skip the answer engine
  const safe = a("fade", mark(4) + 0.4, `<span class="chip" style="font-size:20px;padding:5px 14px;background:rgba(0,19,58,.95);border-style:dashed">safe message</span>`, "position:absolute;left:1060px;top:456px");
  L.push({ type: "html", start: st, end: M.sign, z: 5, fade: 0.4, fadeOut: 0.4, html:
    chapter(`The whole chain<span class="dot">.</span>`, "font-size:80px;top:90px") +
    `<canvas id="cc" width="1920" height="1080" style="position:absolute;inset:0"></canvas>` + boxes + safe +
    a("grow", e + 0.2, "", "position:absolute;left:110px;right:110px;top:912px;height:2px;background:var(--sky)") +
    a("fade", e + 0.4, `<span class="chip cy" style="font-size:26px;background:rgba(0,19,58,.95)">one trace per turn</span>`, "position:absolute;left:0;right:0;top:893px;text-align:center") +
    a("fade", e + 0.7, `<div class="small" style="font-size:25px">every step a service · own tests · circuit breakers</div>`, "position:absolute;left:110px;top:965px") +
    a("fade", e + 0.9, `<div class="small" style="font-size:25px">evals dashboard · trace view · corpus dashboard</div>`, "position:absolute;right:110px;top:965px"),
    onTick(local, el) {
      const cv = el.querySelector("#cc"), g = cv.getContext("2d");
      g.clearRect(0, 0, 1920, 1080);
      // safe-message branch, dashed
      if (local >= mark(4) + 0.4) {
        g.setLineDash([8, 8]); g.strokeStyle = "rgba(255,255,255,.4)"; g.lineWidth = 2; g.beginPath();
        const x0 = mid(R[4]).x, x1 = mid(R[9]).x;
        g.moveTo(x0, R[4].y + R[4].h); g.lineTo(x0, 470); g.lineTo(x1, 470); g.lineTo(x1, R[9].y); g.stroke(); g.setLineDash([]);
      }
      let dot = null;
      for (let i = 0; i < 11; i++) {
        const t0 = mark(i), t1 = mark(i + 1);
        if (local < t0) break;
        const pts = at(seg(i), (local - t0) / (t1 - t0));
        g.strokeStyle = "rgba(0,164,224,.85)"; g.lineWidth = 3; g.beginPath();
        pts.forEach((p, k) => (k ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y))); g.stroke();
        dot = pts[pts.length - 1];
      }
      if (local >= mark(0) && !dot) dot = { x: R[0].x + R[0].w, y: mid(R[0]).y };
      if (dot) {
        g.save(); g.shadowColor = "rgba(127,214,245,1)"; g.shadowBlur = 28; g.fillStyle = "#e9f8ff";
        g.beginPath(); g.arc(dot.x, dot.y, 9 + 2 * Math.sin(local * 8), 0, Math.PI * 2); g.fill(); g.restore();
      }
    } });
  // box 12: Nora, the app's avatar, speaking in a rounded tile; the frame lands with the third impact
  L.push({ type: "video", src: "media/nora.mp4", start: M.avatar, end: M.sign + 0.1, z: 6, fade: 0.4, fadeOut: 0.4, cls: "nora", rate: 1,
    kf: [{ t: 0, s: 1.0, x: 0.5, y: 0.5 }, { t: 3, s: 1.04, x: 0.5, y: 0.45 }] });
  L.push({ type: "html", start: M.chain_box_12, end: M.sign + 0.1, z: 7, fade: 0, fadeOut: 0.4, html:
    a("slam tile", 0, "", `left:${R[11].x}px;top:${R[11].y}px;width:420px;height:420px`) +
    a("fade", 0.2, `<span class="chip cy" style="font-size:24px;background:rgba(0,19,58,.85)">avatar</span>`, `position:absolute;left:${R[11].x + 20}px;top:${R[11].y + 352}px`) });
}

// ---- 8. And for people who sign ----
{
  const st = M.sign, v = C.vo11 - st, end = M.close;
  const s1 = { type: "video", src: "media/signer.mp4", start: st, end: st + 6.6, z: 5, fade: 0.4, fadeOut: 0.6, cls: "signwin", from: 0, rate: 0.75, kf: push(6.6, 1.05) };
  const s2 = { type: "video", src: "media/signer.mp4", start: st + 6.0, end: end + 0.1, z: 5, fade: 0.6, fadeOut: 0.4, cls: "signwin", from: 0.4, rate: 0.6, kf: push(4, 1.05, 0.5, 0.44) };
  L.push(s1, s2);
  const HAND = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17]];
  L.push({ type: "html", start: st, end: end + 0.1, z: 6, fade: 0.4, fadeOut: 0.4, cls: "signwin", html:
    `<canvas id="lm" width="1096" height="615"></canvas>` + `<div class="corner" style="left:20px;bottom:18px;font-size:19px">Illustrative scene, AI-generated</div>`,
    onTick(local, el) {
      const t = st + local, vl = t >= s2.start + 0.3 ? s2 : s1;
      const cv = el.querySelector("#lm"), g = cv.getContext("2d");
      g.clearRect(0, 0, cv.width, cv.height);
      if (!LMK || !vl.media) return;
      cv.style.transform = vl.media.style.transform || "";
      const src = vl.from + (t - vl.start) * vl.rate;
      const fr = LMK.frames[clampv(Math.round(src * (LMK.fps || 25)), 0, LMK.frames.length - 1)] || [];
      const W = cv.width, H = cv.height;
      g.lineWidth = 3; g.strokeStyle = "rgba(0,164,224,.95)"; g.fillStyle = "#bfefff";
      g.shadowColor = "rgba(0,164,224,.9)"; g.shadowBlur = 10;
      for (const hand of fr) {
        if (!hand || hand.length < 21) continue;
        g.beginPath();
        for (const [p, q] of HAND) { g.moveTo(hand[p][0] * W, hand[p][1] * H); g.lineTo(hand[q][0] * W, hand[q][1] * H); }
        g.stroke();
        for (const [x, y] of hand) { g.beginPath(); g.arc(x * W, y * H, 4.5, 0, Math.PI * 2); g.fill(); }
      }
      g.shadowBlur = 0;
    } });
  const gl = ["ICH", "FRANCHISE", "WIE", "VIEL"];
  const topics = ["conversation", "questions", "insurance", "health", "numbers", "time", "A–Z"];
  let mini = "";
  for (let i = 0; i < 12; i++) mini += (i ? `<em id="me${i}"></em>` : "") + `<i id="mi${i}"></i>`;
  const ch = v + 4.6;
  L.push({ type: "html", start: st, end, z: 7, fade: 0.4, fadeOut: 0.5, html:
    chapter(`And for people who <span class="cy">sign.</span>`, "font-size:80px;top:90px") +
    `<div style="position:absolute;left:1250px;right:60px;top:250px;white-space:nowrap">` +
      gl.map((g2, i) => a("", v + 0.5 + i * 0.45, `<span class="gl">${g2}</span>`, "display:inline-block")).join("") +
      a("", v + 2.5, `<div class="sub-de" style="font-size:44px;margin-top:20px;white-space:normal">«Wie hoch ist meine Franchise?»</div><div class="sub-en" style="font-size:28px">“How high is my deductible?”</div>`) +
      a("fade", ch, `<div class="small" style="font-size:26px;margin:48px 0 16px">the same chain answers</div><div class="mini">${mini}</div>`) +
    `</div>` +
    a("fade", v + 0.3, `<div class="small" style="font-size:27px;color:#fff">Camera → hand landmarks → signs → German &nbsp;<span style="color:var(--muted)">· Swiss German Sign Language (DSGS)</span></div>`, "position:absolute;left:110px;top:880px") +
    `<div style="position:absolute;left:110px;right:90px;top:950px">` +
      topics.map((n, i) => a("", v + 5.0 + i * 0.25, `<span class="chip cy" style="font-size:26px">${n}</span>`, "display:inline-block;margin-right:12px")).join("") +
    `</div>`,
    onTick(local, el) {
      for (let i = 0; i < 12; i++) {
        const on = local >= ch + 0.3 + i * 0.12;
        el.querySelector(`#mi${i}`).classList.toggle("lit", on);
        if (i) el.querySelector(`#me${i}`).classList.toggle("lit", on);
      }
    } });
}

// ---- 9. Close: anyone, in their own words ----
{
  const st = M.close, end = M.endcard + 0.9, v = C.vo12 - st;
  const langs = ["Basel", "Bern", "Zürich", "Innerschweiz", "Wallis", "Aargau", "Graubünden", "St. Gallen"];
  const more = ["Deutsch", "Français", "Italiano", "English"];
  let chips = "";
  langs.forEach((n, i) => { chips += a("", v + 3.0 + i * 0.12, `<span class="chip" style="font-size:30px;background:rgba(0,10,34,.55)">${n}</span>`, "display:inline-block;margin:0 7px"); });
  let chips2 = "";
  more.forEach((n, i) => { chips2 += a("", v + 4.1 + i * 0.12, `<span class="chip cy" style="font-size:30px;background:rgba(0,10,34,.6)">${n}</span>`, "display:inline-block;margin:0 7px"); });
  const m1 = st + 1.9, m2 = st + 3.6, m3 = st + 5.2;
  people("media/caller.mp4", st, m1 + 0.2, { z: 5, fade: 0.9, from: 2.6 });
  people("media/signer.mp4", m1, m2 + 0.2, { z: 5, from: 0.3, rate: 0.8 });
  people("media/oldman.mp4", m2, m3 + 0.2, { z: 5, from: 3.0, rate: 0.6 });
  people("media/close_slow.mp4", m3, end, { z: 5, fadeOut: 0.9, from: 5.0, rate: 1,
    kf: [{ t: 0, s: 1.06, x: 0.6, y: 0.4 }, { t: 3.5, s: 1.0, x: 0.5, y: 0.5 }] });
  L.push({ type: "html", start: st, end, z: 6, fade: 0.9, fadeOut: 0.9, cls: "shade", html:
    `<div class="center" style="top:120px">` + a("", v + 2.4, `<div style="font-size:92px;font-weight:700;letter-spacing:-.02em;text-shadow:0 6px 50px rgba(0,0,0,.7)">In their <span class="cy">own words.</span></div>`) + `</div>` +
    `<div class="center" style="top:820px">${chips}</div>` +
    `<div class="center" style="top:900px">${chips2}` + a("", v + 4.7, `<span class="chip ai" style="font-size:30px;background:rgba(40,10,60,.65)">Gebärdensprache · DSGS</span>`, "display:inline-block;margin:0 7px") + `</div>` +
    ILLU });
}

// ---- 10. End card ----
L.push({ type: "html", start: M.endcard, end: M.three + 0.3, z: 7, fade: 0.7, fadeOut: 0.5, cls: "bg", html:
  `<div class="center" style="top:300px;padding:0 220px">` +
    a("fade", 0.2, `<div class="quote">“Don't just give AI a voice. Give people a better way to be heard, understood, and supported.”</div>`) +
    a("fade", 0.6, `<div class="small" style="font-size:30px;margin-top:36px">Rea, Chief Data Officer, CSS · challenge briefing</div>`) + `</div>` });
L.push({ type: "html", start: M.three, end: M.end + 1, z: 8, fade: 0.5, fadeOut: 0, cls: "bg", html:
  `<div class="center" style="top:380px">` +
    `<div class="three">` + a("fade", 0.0, `Heard.`, "display:inline-block;margin:0 22px") + a("fade", 0.2, `Understood.`, "display:inline-block;margin:0 22px") +
      a("fade", 0.4, `<span class="cy">Supported.</span>`, "display:inline-block;margin:0 22px") + `</div>` +
    a("fade", 0.5, `<div class="small" style="font-size:30px;margin-top:44px">A voice assistant built on Apertus · Hack Apertus · CSS challenge</div>`) + `</div>` +
  a("fade", 0.6, `<div class="small" style="font-size:21px;color:rgba(255,255,255,.5)">avatars: Amine · footage and narration: AI-generated</div>`, "position:absolute;left:0;right:0;top:1000px;text-align:center") });

const FILM = { duration: M.end, layers: L };
