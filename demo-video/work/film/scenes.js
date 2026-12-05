// The film's scenes. Times come from timeline.js (window.T), written by ../timeline.py.
// The film shows no app interface: every scene is type, real audio or an illustrative shot.
const M = T.marks, C = T.cues, D = T.dur;
const L = [];
const s = (n) => `${n.toFixed(2)}s`;
const a = (cls, d, html, style = "", o) =>
  `<div class="a ${cls}" style="--d:${s(d)};${o !== undefined ? `--o:${s(o)};` : ""}${style}">${html}</div>`;

// A waveform drawn from a clip's real loudness; bars light up as the clip plays.
function wave(canvasSel, clip, clipStart, color) {
  const env = T.env[clip], step = T.envStep;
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
  const u = Math.max(0, Math.min(1, (local - from) / dur));
  e.textContent = fmt(Math.round(target * (1 - Math.pow(1 - u, 3))));
};
const ILLU = `<div class="corner">Illustrative scene, AI-generated</div>`;

// ---- background (always there) ----
L.push({ type: "html", start: 0, end: M.end + 1, z: 0, fade: 0, cls: "bg" });

// ---- 1. Hook: the bill, and the people who get one ----
{
  const cutv = (src, start, end, o = {}) => L.push({ type: "video", src, start, end: end + 0.2, z: 1, fade: 0.2, fadeOut: 0.2, ...o });
  cutv("media/open_slow.mp4", 0, M.h_student, { fade: 1.0, kf: [{ t: 0, s: 1.0, x: 0.5, y: 0.5 }, { t: 7, s: 1.08, x: 0.55, y: 0.45 }] });
  cutv("media/student.mp4", M.h_student, M.h_father);
  cutv("media/father.mp4", M.h_father, M.h_grand);
  cutv("media/phone.mp4", M.h_grand, M.h_sign, { from: 1.6 });
  cutv("media/signer.mp4", M.h_sign, M.h_all);
  const end = M.callers + 0.5;
  // all four side by side, each one asking in their own way
  L.push({ type: "video", src: "media/student.mp4", start: M.h_all, end, z: 1, fade: 0.3, fadeOut: 0.6, cls: "third t1", from: 1.0, rate: 0.8 });
  L.push({ type: "video", src: "media/father.mp4", start: M.h_all, end, z: 1, fade: 0.3, fadeOut: 0.6, cls: "third t2", from: 1.4, rate: 0.75 });
  L.push({ type: "video", src: "media/phone.mp4", start: M.h_all, end, z: 1, fade: 0.3, fadeOut: 0.6, cls: "third t3", from: 2.6, rate: 0.6 });
  L.push({ type: "video", src: "media/signer.mp4", start: M.h_all, end, z: 1, fade: 0.3, fadeOut: 0.6, cls: "third t4", from: 0.2, rate: 0.45 });
  const out = M.h_student - 0.35;
  L.push({ type: "html", start: 0, end, z: 2, fade: 0.8, fadeOut: 0.5, cls: "shade", html:
    a("word blurout", 1.6, `Franchise<small>deductible</small>`, "left:170px;top:150px;font-size:96px", out) +
    a("word blurout", 2.5, `Selbstbehalt<small>co-payment</small>`, "right:150px;top:300px;font-size:84px", out + 0.1) +
    a("word blurout", 3.4, `Kostenbeteiligung<small>cost sharing</small>`, "left:260px;top:560px;font-size:68px", out + 0.2) +
    a("word blurout", 4.2, `Leistungsabrechnung<small>statement of benefits</small>`, "right:210px;top:740px;font-size:60px", out + 0.3) +
    a("hookline slam", M.h_ask, `They want to <span class="cy">ask.</span>`) + ILLU });
}

// ---- 1b. The real caller ----
L.push({ type: "video", src: "media/oldman.mp4", start: M.callers, end: M.callers + 5.05, z: 1, fade: 0.5, fadeOut: 0.7, rate: 0.5,
  kf: [{ t: 0, s: 1.04, x: 0.5, y: 0.5 }, { t: 5, s: 1.1, x: 0.5, y: 0.42 }] });
L.push({ type: "html", start: M.callers, end: M.callers + 5.05, z: 2, fade: 0.5, fadeOut: 0.7, cls: "dim soft", html: ILLU });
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
L.push({ type: "html", start: M.heard, end: M.proof, z: 9, fade: 0.5, html:
  `<div class="tracker"><span id="t1">Heard</span><span id="t2">Understood</span><span id="t3">Supported</span></div>`,
  onTick(local, el) {
    const t = M.heard + local;
    el.querySelector("#t1").className = "lit";
    el.querySelector("#t2").className = t >= M.understood ? "lit" : "";
    el.querySelector("#t3").className = t >= M.supported ? "lit" : "";
  } });

// ---- 2. Heard ----
{
  const st = M.heard, v = C.vo02 - st; // narration starts v seconds into the layer
  L.push({ type: "html", start: st, end: M.understood, z: 5, fade: 0.4, fadeOut: 0.35, html:
    a("chapter left", 0.05, `Heard<span class="dot">.</span>`) +
    `<div style="position:absolute;left:110px;right:110px;top:300px">` +
      a("out", v + 0.2, `<div class="sub-de" style="font-weight:500;color:rgba(255,255,255,.9)">«…meine Franchise ist <span class="cy">300 Franken</span> und ich bekomme eine anerkannte Doktorrechnung von <span class="cy">1.000 Franken</span>…»</div><div class="small" style="margin-top:12px;font-size:26px">the transcript of the caller, as our system heard it</div>`, "", v + 5.0) +
      a("", v + 2.4, `<span class="chip ai">Measured: 35.8 % word error rate · the 10 Swiss German challenge clips</span>`, "margin-top:34px", ) +
    `</div>` +
    `<div class="card a" style="--d:${s(v + 5.2)};position:absolute;left:110px;width:1120px;top:560px">` +
      `<div class="small" style="letter-spacing:.14em;text-transform:uppercase;margin-bottom:10px">Zur Kontrolle &nbsp;·&nbsp; read back before anything counts</div>` +
      `<div class="row"><span>Franchise</span><b>300 Franken${a("tick fade", v + 7.0, "✓", "display:inline-block")}</b></div>` +
      `<div class="row" style="border:0"><span>Doktorrechnung</span><b>1'000 Franken${a("tick fade", v + 7.6, "✓", "display:inline-block")}</b></div>` +
    `</div>` });
}

// ---- 3. Understood ----
{
  const st = M.understood, v = C.vo03 - st;
  L.push({ type: "html", start: st, end: M.bot_basel, z: 5, fade: 0.4, fadeOut: 0.3, html:
    a("chapter left", 0.05, `Understood<span class="dot">.</span>`) +
    `<div style="position:absolute;left:110px;top:300px;width:800px">` +
      a("", v + 1.5, `<div style="font-size:92px;font-weight:800;letter-spacing:-.03em" class="aitext">Apertus</div><div style="font-size:46px;font-weight:400">writes the words.</div>`) +
      a("", v + 3.0, `<div style="font-size:92px;font-weight:800;letter-spacing:-.03em;color:var(--cyan)">Code</div><div style="font-size:46px;font-weight:400">does the sums.</div>`, "margin-top:56px") +
    `</div>` +
    `<div class="card a" style="--d:${s(v + 3.6)};position:absolute;right:110px;top:300px;width:800px">` +
      `<div class="small" style="letter-spacing:.14em;text-transform:uppercase;margin-bottom:10px">Calculated in code · 2026 rules</div>` +
      a("row", v + 3.9, `<span>Doctor's bill</span><b>CHF 1'000</b>`, "display:flex") +
      a("row", v + 4.5, `<span>Deductible</span><b>− CHF 300</b>`, "display:flex") +
      a("row", v + 5.1, `<span>10 % of the other CHF 700</span><b>CHF 70</b>`, "display:flex;border:0") +
      a("", v + 5.9, `<span class="chip cy">every number checked against its source</span>`, "margin-top:22px") +
    `</div>` });
}

// ---- 3b. The landing: CHF 370 ----
{
  const st = M.bot_basel, w = wave("#w2", "bot_basel", C.bot_basel, "#c9a0f0");
  L.push({ type: "html", start: st, end: M.supported, z: 5, fade: 0.25, fadeOut: 0.3, html:
    `<div class="center" style="top:86px">` + a("fade", 0.1, `<span class="chip ai">The assistant's real spoken answer · waiting time cut</span>`) + `</div>` +
    `<div class="center" style="top:215px">` + a("fade", M.land370 - st - 0.5, `<div style="font-size:44px;color:var(--muted)">You pay</div>`) + `</div>` +
    `<div class="center" style="top:270px">` + a("slam big370", M.land370 - st, `<span style="font-size:.42em;font-weight:600;vertical-align:.5em;margin-right:.12em">CHF</span>370`) + `</div>` +
    `<div class="center" style="top:640px">` + a("", M.land630 - st, `<div style="font-size:54px;font-weight:500">Your insurer pays <b class="cy">CHF 630</b></div>`) + `</div>` +
    `<div class="voice" style="top:770px;left:560px;right:560px"><canvas id="w2" width="1700" height="200" style="width:800px;height:94px"></canvas></div>` +
    `<div class="center" style="top:890px">` + a("fade", 0.3, `<div style="font-size:36px;font-weight:500">«Sie zahlen 370 Franken, die Krankenkasse übernimmt 630 Franken.»</div>`) + `</div>` +
    `<div class="center" style="top:972px">` + a("", M.source - st, `<span class="chip cy">Source shown with the answer · Federal Office of Public Health (BAG)</span>`) + `</div>`,
    onTick(local, el) { w(local, el, st); } });
}

// ---- 4. Supported: at the limits ----
{
  const st = M.supported;
  const w1 = wave("#w3", "cust_wallis", C.cust_wallis, "#ffffff"), w2 = wave("#w3", "bot_wallis", C.bot_wallis, "#c9a0f0");
  L.push({ type: "html", start: st, end: M.mask, z: 5, fade: 0.4, fadeOut: 0.35, html:
    a("chapter left", 0.05, `Supported<span class="dot">.</span>`) +
    a("fade", C.vo04 - st, `<div style="font-size:46px;color:var(--muted)">Even when the question isn't clear.</div>`, "position:absolute;left:116px;top:222px") +
    `<div class="voice" style="top:330px"><canvas id="w3" width="1700" height="200"></canvas></div>` +
    `<div class="voice" style="top:580px">` +
      `<div id="q1" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0">` +
        `<span class="chip">Real caller · Wallis German</span>` +
        `<div class="sub-de" style="margin-top:22px">«Chönd ihr mir säge, was ich zahle mües?»</div>` +
        `<div class="sub-en">“Can you tell me what I have to pay?”</div></div>` +
      `<div id="q2" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0;text-align:center;top:-250px">` +
        `<div style="font-size:120px;font-weight:800;letter-spacing:-.03em">It doesn't guess. <span class="cy">It asks.</span></div></div>` +
      `<div id="q3" style="transition:opacity .35s;opacity:0;position:absolute;left:0;right:0">` +
        `<span class="chip ai">The assistant, in Wallis German</span> <span class="small" style="margin-left:14px">dialect wording by Apertus, not yet reviewed by native speakers</span>` +
        `<div class="sub-de" style="margin-top:22px">«Um Ihren Anteil a dr Rechnung z berechne, bruch ich zwoi Dinge:»</div>` +
        `<div class="sub-en">“To work out your share of the bill, I need two things:” &nbsp; <span class="chip cy" style="font-size:26px">your deductible</span> <span class="chip cy" style="font-size:26px">what you've paid this year</span></div></div>` +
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

// ---- 4b. Personal data: masked ----
{
  const st = M.mask, v = C.vo06 - st;
  L.push({ type: "html", start: st, end: M.chest, z: 5, fade: 0.4, fadeOut: 0.3, html:
    a("chapter left", 0.0, `Supported<span class="dot">.</span>`, "opacity:1") +
    `<div style="position:absolute;left:110px;right:110px;top:300px">` +
      a("", v + 0.1, `<div class="sub-de" style="font-size:58px">«Meine Versichertennummer ist ` +
        `<span style="position:relative;display:inline-block"><span id="nr">756.1234.5678.97</span>` +
        `<span id="blk" style="position:absolute;inset:6px -8px;border-radius:12px;background:#8f97aa;transform:scaleX(0);transform-origin:0 50%;transition:transform .7s cubic-bezier(.2,.7,.2,1)"></span></span>»</div>` +
        `<div class="sub-en">“My insurance number is …” <span class="small">(test number)</span></div>`) +
      `<div style="display:flex;gap:18px;align-items:center;margin-top:64px;font-size:34px">` +
        a("", v + 2.3, `<span class="chip cy" style="font-size:32px">1 · Masked</span>`) +
        a("fade", v + 2.7, `→`) + a("", v + 2.9, `<span class="chip" style="font-size:32px">2 · Judged</span>`) +
        a("fade", v + 3.3, `→`) + a("", v + 3.5, `<span class="chip" style="font-size:32px">3 · Answered</span>`) +
      `</div>` +
      `<div style="display:flex;gap:60px;align-items:flex-end;margin-top:70px">` +
        a("", v + 3.0, `<div class="num"><span id="c35">0</span><span style="font-size:.5em;color:var(--muted)"> / 35</span></div><div class="small" style="font-size:28px">personal details removed in our spoken tests</div>`) +
        a("", v + 4.4, `<div style="font-size:54px;font-weight:700">→ myCSS · a CSS advisor</div><div class="small" style="font-size:28px">a safe channel, in a reviewed reply, never a generated one</div>`, "margin-bottom:6px") +
      `</div>` +
    `</div>`,
    onTick(local, el) {
      el.querySelector("#blk").style.transform = local >= v + 2.0 ? "scaleX(1)" : "scaleX(0)";
      countUp(el, "#c35", local, v + 3.1, 1.0, 35);
    } });
}

// ---- 4c. Emergency ----
L.push({ type: "html", start: M.chest, end: M.red, z: 5, fade: 0.3, fadeOut: 0, html:
  `<div class="center" style="top:400px">` +
    a("", C.vo07 - M.chest - 0.1, `<div class="sub-de" style="font-size:76px">«Ich habe starke Brustschmerzen.»</div><div class="sub-en" style="font-size:40px">“I have severe chest pain.”</div>`) + `</div>` });
{
  const st = M.red;
  L.push({ type: "html", start: st, end: M.zero, z: 6, fade: 0, fadeOut: 0.35, cls: "red", html:
    `<div class="center" style="top:120px">` + a("fade", 0.1, `<span class="chip" style="background:rgba(255,255,255,.16)">The assistant's first sentence · a reviewed text, never generated</span>`) + `</div>` +
    `<div class="center" style="top:210px">` + a("slam big144", M.big144 - st, `144`) + `</div>` +
    `<div class="center" style="top:770px">` + a("", C.bot_emergency - st + 0.1, `<div class="sub-de" style="font-size:56px">«Bitte rufen Sie sofort die Notrufnummer 144 an.»</div><div class="sub-en" style="color:#ffd9d9;font-size:36px">“Please call the emergency number 144 right away.”</div>`) + `</div>` });
}

// ---- 4d. Held-out tests: no emergency missed ----
L.push({ type: "html", start: M.zero, end: M.proof, z: 5, fade: 0.35, fadeOut: 0.35, html:
  `<div class="center" style="top:250px">` + a("slam big370", 0.35, `0`) + `</div>` +
  `<div class="center" style="top:610px">` + a("", 0.8, `<div style="font-size:64px;font-weight:700">emergencies missed</div><div class="small" style="font-size:32px;margin-top:16px">held-out guardrail tests · 462 conversation turns</div>`) + `</div>` });

// ---- 5. What's behind it ----
{
  const st = M.proof, v = C.vo09 - st;
  const col = (id, d, label, sub) => `<div style="flex:1">` + a("", d, `<div class="num" id="${id}">0</div><div style="font-size:40px;font-weight:600;margin-top:14px">${label}</div><div class="small" style="font-size:27px;margin-top:8px">${sub}</div>`) + `</div>`;
  L.push({ type: "html", start: st, end: M.chart, z: 5, fade: 0.4, fadeOut: 0.3, html:
    a("chapter left", 0.05, `Behind it<span class="dot">.</span>`) +
    `<div style="position:absolute;left:110px;right:110px;top:380px;display:flex;gap:50px">` +
      col("n1", v + 0.7, "test conversations", "35 % of them in Swiss German") +
      col("n2", v + 3.2, "synthetic dialect recordings", "five regional varieties") +
      col("n3", v + 6.0, "official pages", "Federal Office of Public Health · css.ch") +
    `</div>`,
    onTick(local, el) {
      countUp(el, "#n1", local, v + 0.8, 1.3, 337);
      countUp(el, "#n2", local, v + 3.3, 1.2, 200);
      countUp(el, "#n3", local, v + 6.1, 1.2, 1000, (x) => (x >= 1000 ? "1000s" : String(x)));
    } });
}

// ---- 5b. The fine-tune we did not ship ----
{
  const st = M.chart, v = C.vo10 - st, full = 1500, px = (pct) => Math.round((pct / 25) * full);
  L.push({ type: "html", start: st, end: M.blocks, z: 5, fade: 0.4, fadeOut: 0.3, html:
    a("chapter left", 0.05, `Behind it<span class="dot">.</span>`) +
    `<div style="position:absolute;left:110px;right:110px;top:300px">` +
      a("fade", 0.2, `<div class="small" style="font-size:30px">Word error rate on the Swiss German challenge clips · lower is better</div>`) +
      `<div style="margin-top:50px">` + a("fade", 0.3, `<div style="font-size:38px;font-weight:600;margin-bottom:12px">Whisper large-v3 <span style="float:right" class="cy">18.3 %</span></div>`, `width:${px(18.3)}px`) +
        a("grow bar", 0.4, "", `width:${px(18.3)}px;background:var(--cyan)`) + `</div>` +
      `<div style="margin-top:56px;position:relative">` + a("fade", v + 0.4, `<div style="font-size:38px;font-weight:600;margin-bottom:12px">Whisper large-v3 + our fine-tune <span style="float:right;color:#ff8a8f">23.1 %</span></div>`, `width:${px(23.1)}px`) +
        `<div class="a grow bar" style="--d:${s(v + 0.9)};width:${px(23.1)}px;background:linear-gradient(90deg,#b84a55,#ff6b72);animation-duration:2.6s"></div>` +
        a("stamp", M.stamp - st, `NOT SHIPPED`, "position:absolute;right:120px;top:-46px;font-size:92px;font-weight:800;letter-spacing:.04em;color:#fff;border:8px solid #fff;border-radius:18px;padding:10px 34px;background:rgba(211,34,42,.9)") +
      `</div>` +
    `</div>` });
}

// ---- 6. What runs where ----
{
  const st = M.blocks, v = C.vo11 - st;
  const block = (d, h, p, style = "") => a("block", d, `<h4>${h}</h4><p>${p}</p>`, style);
  L.push({ type: "html", start: st, end: M.sign, z: 5, fade: 0.4, fadeOut: 0.3, html:
    a("chapter left", 0.05, `What runs where, <span class="cy">today.</span>`, "font-size:80px") +
    `<div style="position:absolute;left:90px;right:90px;top:350px;display:flex;gap:22px">` +
      block(v + 2.3, "Speech in", "ElevenLabs · US cloud", "border-color:rgba(255,255,255,.45)") +
      block(v + 0.2, `<span class="aitext">Privacy filter</span>`, "Apertus 8B", "border-color:rgba(192,107,214,.7);background:rgba(192,107,214,.12)") +
      block(v + 0.45, `<span class="aitext">Guardrails</span>`, "Apertus 70B", "border-color:rgba(192,107,214,.7);background:rgba(192,107,214,.12)") +
      block(v + 0.7, `<span class="aitext">Answer</span>`, "Apertus + code", "border-color:rgba(192,107,214,.7);background:rgba(192,107,214,.12)") +
      block(v + 2.5, "Speech out", "ElevenLabs · US cloud", "border-color:rgba(255,255,255,.45)") +
    `</div>` +
    `<div style="position:absolute;left:90px;right:90px;top:570px;display:flex;gap:22px">` +
      block(v + 4.7, `<span class="cy">Local option</span>`, "Whisper · one setting", "border-color:rgba(0,164,224,.7);background:rgba(0,164,224,.12)") +
      `<div style="flex:3"></div>` +
      block(v + 4.9, `<span class="cy">Local option</span>`, "Piper · one setting", "border-color:rgba(0,164,224,.7);background:rgba(0,164,224,.12)") +
    `</div>` });
}

// ---- 7. Sign language: a first step ----
{
  const st = M.sign, v = C.vo12 - st;
  let dots = "";
  for (let i = 0; i < 89; i++) dots += `<i style="--d:${s(v + 2.6 + i * 0.022)}"></i>`;
  L.push({ type: "html", start: st, end: M.close, z: 5, fade: 0.4, fadeOut: 0.5, html:
    a("chapter left", 0.05, `And for people who <span class="cy">sign.</span>`, "font-size:80px") +
    `<div style="position:absolute;left:110px;top:330px;display:flex;gap:90px;align-items:center">` +
      `<div class="dots">${dots}</div>` +
      `<div>` + a("", v + 2.6, `<div class="num">89</div><div style="font-size:44px;font-weight:600;margin-top:10px">signs of Swiss German<br>Sign Language (DSGS)</div>`) +
        a("", v + 4.2, `<span class="chip cy">A first step · experimental · accuracy not yet measured</span>`, "margin-top:28px") + `</div>` +
    `</div>` });
}

// ---- 8. Close: anyone, in their own words ----
{
  const st = M.close, end = M.endcard + 0.9, v = C.vo13 - st;
  const langs = ["Basel", "Bern", "Zürich", "Innerschweiz", "Wallis", "Aargau", "Graubünden", "St. Gallen"];
  const more = ["Deutsch", "Français", "Italiano", "English"];
  let chips = "";
  langs.forEach((n, i) => { chips += a("", v + 3.0 + i * 0.12, `<span class="chip" style="font-size:30px;background:rgba(0,10,34,.55)">${n}</span>`, "display:inline-block;margin:0 7px"); });
  let chips2 = "";
  more.forEach((n, i) => { chips2 += a("", v + 4.1 + i * 0.12, `<span class="chip cy" style="font-size:30px;background:rgba(0,10,34,.6)">${n}</span>`, "display:inline-block;margin:0 7px"); });
  const m1 = st + 2.3, m2 = st + 4.3, m3 = st + 6.3;
  L.push({ type: "video", src: "media/caller.mp4", start: st, end: m1 + 0.3, z: 5, fade: 0.9, fadeOut: 0.3, from: 3.0, rate: 0.75 });
  L.push({ type: "video", src: "media/signer.mp4", start: m1, end: m2 + 0.3, z: 5, fade: 0.3, fadeOut: 0.3, from: 0, rate: 0.8 });
  L.push({ type: "video", src: "media/oldman.mp4", start: m2, end: m3 + 0.3, z: 5, fade: 0.3, fadeOut: 0.3, from: 3.2, rate: 0.75 });
  L.push({ type: "video", src: "media/close_slow.mp4", start: m3, end, z: 5, fade: 0.3, fadeOut: 0.9, from: 5.0,
    kf: [{ t: 0, s: 1.05, x: 0.6, y: 0.4 }, { t: 3.5, s: 1.0, x: 0.5, y: 0.5 }] });
  L.push({ type: "html", start: st, end, z: 6, fade: 0.9, fadeOut: 0.9, cls: "shade", html:
    `<div class="center" style="top:120px">` + a("", v + 2.4, `<div style="font-size:92px;font-weight:700;letter-spacing:-.02em;text-shadow:0 6px 50px rgba(0,0,0,.7)">In their <span class="cy">own words.</span></div>`) + `</div>` +
    `<div class="center" style="top:820px">${chips}</div>` +
    `<div class="center" style="top:900px">${chips2}` + a("", v + 4.7, `<span class="chip ai" style="font-size:30px;background:rgba(40,10,60,.65)">Gebärdensprache · DSGS</span>`, "display:inline-block;margin:0 7px") + `</div>` +
    a("fade", v + 5.1, `<div class="small" style="font-size:25px;color:rgba(255,255,255,.8)">eight Swiss German regions, chosen in the app · four languages · sign language: input, a first step</div>`, "position:absolute;left:0;right:0;top:985px;text-align:center") +
    ILLU });
}

// ---- 9. End card ----
L.push({ type: "html", start: M.endcard, end: M.three + 0.3, z: 7, fade: 0.9, fadeOut: 0.5, html:
  `<div class="center" style="top:300px;padding:0 220px">` +
    a("fade", 0.5, `<div class="quote">“Don't just give AI a voice. Give people a better way to be heard, understood, and supported.”</div>`) +
    a("fade", 1.0, `<div class="small" style="font-size:30px;margin-top:36px">Rea, Chief Data Officer, CSS · challenge briefing</div>`) + `</div>` });
L.push({ type: "html", start: M.three, end: M.end + 1, z: 8, fade: 0.5, fadeOut: 0, html:
  `<div class="center" style="top:380px">` +
    `<div class="three">` + a("fade", 0.1, `Heard.`, "display:inline-block;margin:0 22px") + a("fade", 0.6, `Understood.`, "display:inline-block;margin:0 22px") +
      a("fade", 1.1, `<span class="cy">Supported.</span>`, "display:inline-block;margin:0 22px") + `</div>` +
    a("fade", 1.5, `<div class="small" style="font-size:30px;margin-top:44px">A voice assistant built on Apertus · Hack Apertus · CSS challenge</div>`) + `</div>` });

const FILM = { duration: M.end, layers: L };
