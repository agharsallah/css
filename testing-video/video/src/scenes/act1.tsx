import React from "react";
import { AbsoluteFill, Audio, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";
import { answerB001, audio, broll, case2, followUp } from "../content";
import { t } from "../theme";
import { FPS, s } from "../timeline";
import { LightBackdrop } from "../ui/Backdrop";
import { Book, Calc, Check, Globe, Sparkle, Speaker } from "../ui/icons";
import { enter, fadeInOut, ramp, rise } from "../ui/motion";
import { AppHeader, BotBubble, Chat, MicBar, Phone, UserBubble } from "../ui/Phone";
import { Card, Chip, Eyebrow, SourceChip } from "../ui/primitives";
import { CountUp, TypeWords } from "../ui/text";
import { Waveform } from "../ui/Waveform";

// ---------------------------------------------------------------------------------------------------------
// Shared layout: phone on the left, "what is happening" panel on the right.
// ---------------------------------------------------------------------------------------------------------
const PHONE_X = 250;
const PANEL_X = 860;

export const Stage: React.FC<{ phone: React.ReactNode; panel: React.ReactNode; dur: number }> = ({ phone, panel, dur }) => {
  const f = useCurrentFrame();
  const o = fadeInOut(f, dur, 10, 10);
  return (
    <LightBackdrop>
      <AbsoluteFill style={{ opacity: o, fontFamily: t.font }}>
        <div style={{ position: "absolute", left: PHONE_X, top: 90 }}>{phone}</div>
        <div style={{ position: "absolute", left: PANEL_X, top: 0, bottom: 0, width: 900, display: "flex", flexDirection: "column", justifyContent: "center" }}>
          {panel}
        </div>
      </AbsoluteFill>
    </LightBackdrop>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:00 Cold open: Rea's line, white on black.
// ---------------------------------------------------------------------------------------------------------
export const ColdOpen: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const o = fadeInOut(f, dur, 18, 20);
  return (
    <AbsoluteFill style={{ background: "#000", display: "grid", placeItems: "center", fontFamily: t.font }}>
      <div style={{ opacity: o, textAlign: "center" }}>
        <div style={{ color: "#fff", fontSize: 72, fontWeight: 300, letterSpacing: -1 }}>
          <TypeWords text="“Don’t just give AI a voice.”" start={8} perWord={7} />
        </div>
        <div style={{ color: "rgba(255,255,255,0.5)", fontSize: 24, marginTop: 28, opacity: ramp(f, 50, 70) }}>
          The CSS challenge, Hack Apertus
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:04 The bill. Stand-in for the B-roll shot (kitchen table, evening light): a statement with the two words
// nobody understands circled. Swap for the generated clip by passing `broll`.
// ---------------------------------------------------------------------------------------------------------
export const Statement: React.FC<{ resolved?: boolean; f: number }> = ({ resolved, f }) => {
  const circle = (delay: number) => ramp(f, delay, delay + 18);
  const Row: React.FC<{ k: string; v: string; mark?: number; bold?: boolean }> = ({ k, v, mark, bold }) => (
    <div style={{ display: "flex", justifyContent: "space-between", padding: "14px 0", borderBottom: "1px solid #e8e6df", fontSize: 26, fontWeight: bold ? 700 : 300, color: "#2a3346", position: "relative" }}>
      <span style={{ position: "relative" }}>
        {k}
        {mark !== undefined && !resolved ? (
          <svg style={{ position: "absolute", left: -18, top: -14, overflow: "visible" }} width={k.length * 15 + 36} height={58}>
            <ellipse cx={(k.length * 15 + 36) / 2} cy={29} rx={(k.length * 15 + 30) / 2} ry={25} fill="none" stroke="#d53419" strokeWidth={3}
              strokeDasharray={400} strokeDashoffset={400 * (1 - circle(mark))} />
            <text x={k.length * 15 + 40} y={10} fill="#d53419" fontSize={34} fontWeight={700} opacity={circle(mark)}>?</text>
          </svg>
        ) : null}
      </span>
      <span style={{ fontVariantNumeric: "tabular-nums" }}>{v}</span>
    </div>
  );
  return (
    <div style={{ width: 760, padding: "54px 60px", background: "#fffdf8", borderRadius: 6, boxShadow: "0 40px 80px -30px rgba(40,25,0,0.55), 0 2px 0 #eee inset", fontFamily: t.font }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <div style={{ fontSize: 38, fontWeight: 700, color: "#1d2a44" }}>Leistungsabrechnung</div>
        <div style={{ fontSize: 18, color: "#8a8f99" }}>Beispiel · fiktiv</div>
      </div>
      <div style={{ fontSize: 19, color: "#8a8f99", margin: "8px 0 26px" }}>Grundversicherung KVG · ambulante Behandlung</div>
      <Row k="Arztrechnung" v="CHF 1'000.00" />
      <Row k="Franchise" v="CHF 300.00" mark={40} />
      <Row k="Selbstbehalt 10 %" v="CHF 70.00" mark={70} />
      <Row k="Ihr Anteil" v={resolved ? "CHF 370.00" : "CHF ???"} bold />
      {resolved ? (
        <div style={{ marginTop: 22, display: "flex", alignItems: "center", gap: 12, color: "#007d57", fontSize: 24, fontWeight: 500, opacity: ramp(f, 10, 30) }}>
          <Check size={30} color="#007d57" stroke={3} /> Verstanden.
        </div>
      ) : null}
    </div>
  );
};

/** Full-bleed B-roll with a slow push-in; `dim` 0..1 blurs and darkens it so a card can sit on top. */
export const BRoll: React.FC<{ src: string; dur: number; dim: number; startFrom?: number }> = ({ src, dur, dim, startFrom = 0 }) => {
  const f = useCurrentFrame();
  const push = interpolate(f, [0, dur], [1.0, 1.06]);
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: "#000" }}>
      <AbsoluteFill style={{ transform: `scale(${push})`, filter: `blur(${dim * 10}px) brightness(${1 - dim * 0.45})` }}>
        <OffthreadVideo src={staticFile(src)} startFrom={startFrom} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      </AbsoluteFill>
      <AbsoluteFill style={{ boxShadow: "inset 0 0 260px rgba(0,0,0,0.6)" }} />
    </AbsoluteFill>
  );
};

export const Bill: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const push = interpolate(f, [0, dur], [1.0, 1.12]);
  const o = fadeInOut(f, dur, 14, 8);
  if (broll.bill) {
    // Live shot first, then the statement card lands on top as the VO names the two words.
    const card = enter(f, s(2.2), 20);
    return (
      <AbsoluteFill style={{ opacity: o }}>
        <BRoll src={broll.bill} dur={dur} dim={ramp(f, s(1.8), s(2.6))} />
        <AbsoluteFill style={{ display: "grid", placeItems: "center", opacity: card, transform: `translateY(${(1 - card) * 60}px) scale(${0.96 + card * 0.04}) rotate(-3deg)` }}>
          <Statement f={f - s(2.2) + 30} />
        </AbsoluteFill>
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{ background: "radial-gradient(ellipse at 40% 30%, #6b4a2b, #2a1a0d 75%)", overflow: "hidden" }}>
      {/* warm lamp light */}
      <div style={{ position: "absolute", width: 1600, height: 1600, left: -200, top: -900, borderRadius: "50%", background: "radial-gradient(circle, rgba(255,214,150,0.35), transparent 60%)" }} />
      <AbsoluteFill style={{ display: "grid", placeItems: "center", opacity: o, transform: `scale(${push}) rotate(-4deg)` }}>
        <Statement f={f} />
      </AbsoluteFill>
      <AbsoluteFill style={{ boxShadow: "inset 0 0 300px rgba(0,0,0,0.75)" }} />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:12 Phone intro: the bill turns into the app. One big mic.
// ---------------------------------------------------------------------------------------------------------
export const PhoneIntro: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const p = enter(f, 2);
  const pulse = (Math.sin(f / 6) + 1) / 2;
  return (
    <Stage
      dur={dur}
      phone={
        <div style={{ ...rise(p, 80) }}>
          <Phone>
            <AppHeader status="Bereit · Deutsch, Schweizerdeutsch, Français, Italiano" />
            <Chat>
              <BotBubble>
                Grüezi! Ich bin ein KI-Assistent. Fragen Sie in Ihren eigenen Worten, auch im Dialekt. Für Persönliches verbinde ich Sie mit einem Menschen.
              </BotBubble>
            </Chat>
            <MicBar pulse={pulse} />
          </Phone>
        </div>
      }
      panel={
        <div style={{ ...rise(enter(f, 14)) }}>
          <Eyebrow>Say what you need</Eyebrow>
          <div style={{ fontSize: 84, fontWeight: 700, color: t.text, letterSpacing: -2, lineHeight: 1.02, marginTop: 18 }}>
            Not where
            <br />
            to find it.
          </div>
          <div style={{ display: "flex", gap: 12, marginTop: 36, flexWrap: "wrap" }}>
            {["Baseldytsch", "Bärndütsch", "Walliserdütsch", "Innerschwiiz", "Français", "Italiano"].map((x, i) => (
              <span key={x} style={{ ...rise(enter(f, 26 + i * 4), 14) }}>
                <Chip tone={i < 4 ? "blue" : "cyan"} icon={<Globe size={20} />}>{x}</Chip>
              </span>
            ))}
          </div>
        </div>
      }
    />
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:16 Listen: the real Basel recording, live waveform, dialect detected, Standard German transcript.
// ---------------------------------------------------------------------------------------------------------
const LISTEN_AUDIO_AT = s(1.0); // scene-relative frame where the clip starts

export const Listen: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const clipFrom = s(case2.clip.from);
  const clipLen = s(case2.clip.to - case2.clip.from);
  const playing = f >= LISTEN_AUDIO_AT && f < LISTEN_AUDIO_AT + clipLen;
  const offset = clipFrom - LISTEN_AUDIO_AT;
  const tx = (i: number) => LISTEN_AUDIO_AT + s(case2.transcript[i].at);
  const detect = enter(f, s(2.2));
  const dialect = enter(f, s(3.6));
  const done = enter(f, LISTEN_AUDIO_AT + clipLen + 4);
  return (
    <>
      <Sequence from={LISTEN_AUDIO_AT} durationInFrames={clipLen}>
        <Audio src={staticFile(audio.case2)} startFrom={clipFrom} volume={(fr) => Math.min(1, fr / 6, (clipLen - fr) / 8)} />
      </Sequence>
      <Stage
        dur={dur}
        phone={
          <Phone>
            <AppHeader status={playing ? "Hört zu …" : done > 0.5 ? "Denkt nach …" : "Bereit"} tone={playing ? "listen" : done > 0.5 ? "think" : "idle"} />
            <Chat>
              {f > tx(0) ? (
                <UserBubble meta={detect > 0.2 ? <Chip tone="blue" size={14}>Basel · gsw-BS</Chip> : null}>
                  <TypeWords text={case2.transcript[0].text} start={tx(0)} perWord={8} />{" "}
                  <TypeWords text={case2.transcript[1].text} start={tx(1)} perWord={6} />
                </UserBubble>
              ) : null}
            </Chat>
            <MicBar listening={playing} src={staticFile(audio.case2)} offsetFrames={offset} />
          </Phone>
        }
        panel={
          <div>
            <Eyebrow>Speech-in · real CSS test recording, Basel</Eyebrow>
            <div style={{ color: t.error, marginTop: 30, marginBottom: 30 }}>
              <Waveform src={staticFile(audio.case2)} offsetFrames={offset} active={playing} bars={56} width={820} height={190} color={t.blue} />
            </div>
            <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
              <span style={rise(detect, 12)}>
                <Chip tone="neutral" size={24} icon={<Globe size={22} />}>Sprache: Deutsch</Chip>
              </span>
              <span style={{ ...rise(dialect, 12), color: t.muted, fontSize: 30 }}>→</span>
              <span style={rise(dialect, 12)}>
                <Chip tone="blue" size={24}>Dialekt: Basel-gsw-BS</Chip>
              </span>
            </div>
            <div style={{ marginTop: 30, fontSize: 24, color: t.text2, lineHeight: 1.5, maxWidth: 820, opacity: done }}>
              <Check size={22} color={t.success} stroke={3} /> Transcribed to Standard German, so everything after it speaks one language.
            </div>
          </div>
        }
      />
    </>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:30 Answer: the numbers come from the calculator, the words from Apertus, the sources from the corpus.
// ---------------------------------------------------------------------------------------------------------
const SplitBar: React.FC<{ you: number; insurer: number; p: number; height?: number }> = ({ you, insurer, p, height = 64 }) => {
  const total = you + insurer || 1;
  const w = (you / total) * 100 * p + (1 - p) * 50;
  return (
    <div style={{ display: "flex", height, borderRadius: 16, overflow: "hidden", background: t.subtle }}>
      <div style={{ width: `${w}%`, background: t.blue, color: "#fff", display: "flex", alignItems: "center", paddingLeft: 22, fontSize: 24, fontWeight: 500, whiteSpace: "nowrap" }}>
        Sie
      </div>
      <div style={{ flex: 1, background: t.cyan, color: "#fff", display: "flex", alignItems: "center", justifyContent: "flex-end", paddingRight: 22, fontSize: 24, fontWeight: 500, whiteSpace: "nowrap" }}>
        {insurer > 0 ? "Krankenkasse" : ""}
      </div>
    </div>
  );
};

export const AnswerPhone: React.FC<{ f: number; extra?: React.ReactNode; status?: string; tone?: "idle" | "think" | "speak" }> = ({ f, extra, status = "Antwort", tone = "idle" }) => (
  <Phone>
    <AppHeader status={status} tone={tone} />
    <Chat>
      <UserBubble meta={<Chip tone="blue" size={14}>Basel · gsw-BS</Chip>}>
        Franchise 300, Arztrechnung 1'000. Wie viel zahle ich selbst?
      </UserBubble>
      <BotBubble>
        <div style={{ fontSize: 15, color: t.ai, fontWeight: 700, letterSpacing: 1.5, marginBottom: 8, display: "flex", gap: 6, alignItems: "center" }}>
          <Sparkle size={16} color={t.ai} /> KI-ANTWORT
        </div>
        <div style={{ fontSize: 30, fontWeight: 700, color: t.text }}>
          Sie: <CountUp to={answerB001.customer} start={6} end={30} prefix="CHF " />
        </div>
        <div style={{ fontSize: 18, color: t.text2, marginTop: 4 }}>
          Krankenkasse: CHF {answerB001.insurer}
        </div>
        <div style={{ fontSize: 16, color: t.text2, marginTop: 10, lineHeight: 1.45 }}>
          Zuerst die Franchise von CHF 300. Vom Rest (CHF 700) zahlen Sie 10 %, also CHF 70. <span style={{ color: t.cyanAA, fontWeight: 500 }}>[1] [2]</span>
        </div>
      </BotBubble>
      {extra}
    </Chat>
    <MicBar />
  </Phone>
);

export const Answer: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const bar = ramp(f, 14, 50);
  return (
    <Stage
      dur={dur}
      phone={<AnswerPhone f={f} />}
      panel={
        <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
          <div style={rise(enter(f, 0))}>
            <Eyebrow color={t.ai}>Apertus explains · code calculates</Eyebrow>
          </div>
          <Card style={{ ...rise(enter(f, 4)), width: 820 }} pad={36}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", marginBottom: 22 }}>
              <div>
                <div style={{ fontSize: 22, color: t.muted }}>Sie zahlen</div>
                <div style={{ fontSize: 80, fontWeight: 700, color: t.blue, letterSpacing: -2, lineHeight: 1 }}>
                  <CountUp to={answerB001.customer} start={14} end={50} prefix="CHF " />
                </div>
              </div>
              <div style={{ textAlign: "right" }}>
                <div style={{ fontSize: 22, color: t.muted }}>Krankenkasse</div>
                <div style={{ fontSize: 50, fontWeight: 500, color: t.cyanAA, lineHeight: 1 }}>
                  <CountUp to={answerB001.insurer} start={14} end={50} prefix="CHF " />
                </div>
              </div>
            </div>
            <SplitBar you={answerB001.customer} insurer={answerB001.insurer} p={bar} />
            <div style={{ marginTop: 26, display: "flex", flexDirection: "column", gap: 12 }}>
              {answerB001.steps.map((st, i) => {
                const p = enter(f, 40 + i * 12);
                return (
                  <div key={st.label} style={{ ...rise(p, 10), display: "flex", alignItems: "center", gap: 16, fontSize: 24 }}>
                    <span style={{ width: 38, height: 38, borderRadius: 19, background: t.tintBlue, color: t.blue, display: "grid", placeItems: "center", fontWeight: 700 }}>{i + 1}</span>
                    <span style={{ fontWeight: 500, color: t.text, width: 200 }}>{st.label}</span>
                    <span style={{ color: t.text2, flex: 1 }}>{st.detail}</span>
                    <span style={{ fontWeight: 700, color: t.text, fontVariantNumeric: "tabular-nums" }}>CHF {st.amount}</span>
                  </div>
                );
              })}
            </div>
          </Card>
          <div style={{ display: "flex", gap: 16, ...rise(enter(f, 84)) }}>
            {answerB001.sources.map((x) => (
              <SourceChip key={x.n} {...x} />
            ))}
          </div>
          <div style={{ display: "flex", gap: 12, ...rise(enter(f, 100)) }}>
            <Chip tone="ai" icon={<Sparkle size={18} />}>Apertus 70B</Chip>
            <Chip tone="success" icon={<Calc size={18} />}>Calculator: deterministic</Chip>
            <Chip tone="blue" icon={<Book size={18} />}>BAG + CSS sources</Chip>
          </div>
        </div>
      }
    />
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:40 Speak: the dialect answer, karaoke-style, with the avatar slot.
// Avatar slot: a stand-in portrait ring until the avatar capture (avatar/web) is dropped in as video.
// ---------------------------------------------------------------------------------------------------------
export const AvatarSlot: React.FC<{ f: number; speaking: boolean; size?: number; label?: string }> = ({ f, speaking, size = 300, label = "Avatar" }) => {
  const r = speaking ? (Math.sin(f / 3) + Math.sin(f / 5.3)) * 0.5 : 0;
  return (
    <div style={{ position: "relative", width: size, height: size }}>
      {[0, 1, 2].map((i) => (
        <div key={i} style={{
          position: "absolute", inset: -i * 26 - Math.max(0, r) * 10, borderRadius: "50%",
          border: `2px solid ${t.cyan}`, opacity: speaking ? 0.35 - i * 0.1 : 0.1,
        }} />
      ))}
      <div style={{ position: "absolute", inset: 0, borderRadius: "50%", background: t.gradBrand, display: "grid", placeItems: "center", boxShadow: "0 30px 60px -20px rgba(0,50,125,0.5)" }}>
        <svg width={size * 0.55} height={size * 0.55} viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth={1.2} strokeLinecap="round">
          <circle cx="12" cy="8.5" r="4" />
          <path d="M4.5 21c1-4 4-6 7.5-6s6.5 2 7.5 6" />
          <path d={`M10.3 10.2 Q12 ${10.6 + Math.max(0, r) * 1.2} 13.7 10.2`} />
        </svg>
      </div>
      <div style={{ position: "absolute", bottom: -54, left: 0, right: 0, textAlign: "center", fontSize: 18, color: t.muted }}>{label}</div>
    </div>
  );
};

export const Speak: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const words = answerB001.speech.split(" ");
  const per = (dur - 30) / words.length;
  return (
    <Stage
      dur={dur}
      phone={<AnswerPhone f={999} status="Spricht · Schweizerdeutsch" tone="speak" />}
      panel={
        <div style={{ display: "flex", gap: 70, alignItems: "center" }}>
          <AvatarSlot f={f} speaking={f > 10 && f < dur - 14} />
          <div style={{ width: 470 }}>
            <Eyebrow>
              <span style={{ display: "inline-flex", gap: 10, alignItems: "center" }}><Speaker size={20} /> Spoken in dialect</span>
            </Eyebrow>
            <div style={{ fontSize: 31, lineHeight: 1.42, marginTop: 20, color: t.muted, fontWeight: 300 }}>
              {words.map((w, i) => {
                const on = f > 12 + i * per;
                return (
                  <span key={i} style={{ color: on ? t.text : "rgba(0,50,125,0.28)", fontWeight: on ? 500 : 300 }}>
                    {w}{" "}
                  </span>
                );
              })}
            </div>
            <div style={{ marginTop: 26, display: "flex", gap: 12, flexWrap: "wrap" }}>
              <Chip tone="success" size={19} icon={<Check size={18} stroke={3} />}>Same numbers as the text</Chip>
              <Chip tone="neutral" size={19}>Schweizerdeutsch</Chip>
            </div>
          </div>
        </div>
      }
    />
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:48 Follow-up: "and if my franchise were 1000?" — the bill is remembered, the split recomputes.
// ---------------------------------------------------------------------------------------------------------
export const FollowUp: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const ask = enter(f, 8);
  const recompute = ramp(f, 46, 80);
  const you = Math.round(answerB001.customer + (followUp.customer - answerB001.customer) * recompute);
  const ins = Math.round(answerB001.insurer + (followUp.insurer - answerB001.insurer) * recompute);
  return (
    <Stage
      dur={dur}
      phone={
        <AnswerPhone
          f={999}
          extra={
            <>
              {f > 8 ? (
                <div style={rise(ask, 20)}>
                  <UserBubble>{followUp.user}</UserBubble>
                </div>
              ) : null}
              {f > 50 ? (
                <div style={rise(enter(f, 50), 20)}>
                  <BotBubble>
                    Dann zahlen Sie die ganzen <b>CHF 1'000</b> selbst: die Rechnung liegt unter Ihrer Franchise.
                  </BotBubble>
                </div>
              ) : null}
            </>
          }
        />
      }
      panel={
        <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
          <div style={rise(enter(f, 20))}>
            <Eyebrow>Session memory</Eyebrow>
          </div>
          <div style={{ display: "flex", gap: 14, ...rise(enter(f, 26)) }}>
            <Chip tone="success" size={26} icon={<Check size={22} stroke={3} />}>Gemerkt: {followUp.remembered}</Chip>
            <Chip tone="blue" size={26}>Neu: Franchise CHF 1'000</Chip>
          </div>
          <Card style={{ width: 820, ...rise(enter(f, 34)) }} pad={36}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 20 }}>
              <div style={{ fontSize: 64, fontWeight: 700, color: t.blue, letterSpacing: -1.5, fontVariantNumeric: "tabular-nums" }}>CHF {you.toLocaleString("de-CH").replace(/’/g, "'")}</div>
              <div style={{ fontSize: 44, fontWeight: 500, color: t.cyanAA, alignSelf: "flex-end", fontVariantNumeric: "tabular-nums" }}>CHF {ins}</div>
            </div>
            <SplitBar you={you} insurer={ins} p={1} />
          </Card>
        </div>
      }
    />
  );
};
