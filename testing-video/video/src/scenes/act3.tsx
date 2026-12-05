import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { evalStats } from "../content";
import { t } from "../theme";
import { s } from "../timeline";
import { NightBackdrop } from "../ui/Backdrop";
import { Book, Brain, Calc, Chart, Check, Globe, Hand, Lock, Mic, Shield, Speaker, Swap } from "../ui/icons";
import { enter, fadeInOut, ramp } from "../ui/motion";

// The architecture, built as the narration names each part. Times are scene-relative seconds
// (VO lines in timeline.ts at hood +0.6, +6.2, +9.0, +16.0, +22.0).
type Node = {
  id: string;
  title: string;
  sub: string;
  x: number;
  y: number;
  at: number;
  icon: React.FC<{ size?: number; color?: string }>;
  color: string;
  main?: boolean;
};

const ROW = 520;
const NODES: Node[] = [
  { id: "in", title: "Speech-in", sub: "language · dialect · text", x: 170, y: ROW, at: 1.0, icon: Mic, color: "#4fc3f7", main: true },
  { id: "pf", title: "privacy-filter", sub: "personal data out", x: 430, y: ROW, at: 2.6, icon: Lock, color: "#4fc3f7", main: true },
  { id: "gr", title: "guardrails", sub: "rules, then Apertus", x: 690, y: ROW, at: 4.4, icon: Shield, color: "#4fc3f7", main: true },
  { id: "ka", title: "knowledge-api", sub: "BAG + css.ch search", x: 950, y: ROW, at: 9.0, icon: Book, color: "#b39ddb", main: true },
  { id: "ae", title: "answer-engine", sub: "Apertus 70B", x: 1210, y: ROW, at: 10.2, icon: Brain, color: "#b39ddb", main: true },
  { id: "dc", title: "dialect check", sub: "same numbers spoken", x: 1470, y: ROW, at: 16.2, icon: Check, color: "#80cbc4", main: true },
  { id: "tts", title: "tts-api + avatar", sub: "voice in the dialect", x: 1730, y: ROW, at: 17.4, icon: Speaker, color: "#80cbc4", main: true },
  { id: "calc", title: "calculator", sub: "code, not the model", x: 1210, y: 790, at: 12.8, icon: Calc, color: "#ffcc80" },
  { id: "src", title: "official sources", sub: "bag.admin.ch · css.ch", x: 950, y: 300, at: 8.8, icon: Globe, color: "#b39ddb" },
  { id: "sign", title: "sign-api", sub: "DSGS sign language in", x: 170, y: 790, at: 19.0, icon: Hand, color: "#80cbc4" },
  { id: "hum", title: "a human", sub: "emergencies, personal data", x: 690, y: 300, at: 6.5, icon: Shield, color: "#ef9a9a" },
];

const EDGES: [string, string, number][] = [
  ["in", "pf", 2.4], ["pf", "gr", 4.2], ["gr", "ka", 8.8], ["ka", "ae", 10.0], ["ae", "dc", 16.0], ["dc", "tts", 17.2],
  ["ae", "calc", 12.6], ["src", "ka", 8.8], ["sign", "in", 18.8], ["gr", "hum", 6.3],
];

const W = 210;
const H = 118;

const byId = (id: string) => NODES.find((n) => n.id === id)!;

export const Hood: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const sec = f / 30;
  const o = fadeInOut(f, dur, 14, 14);
  const zoom = interpolate(f, [s(21.5), s(25)], [1, 0.8], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const ring = enter(f, s(22.4));
  const swap = enter(f, s(24.2));

  // The travelling question: a dot along the main row, timed to the narration.
  const main = NODES.filter((n) => n.main);
  const dotX = interpolate(sec, main.map((n) => n.at), main.map((n) => n.x), { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const dotOn = sec > 0.8 && sec < 21;

  return (
    <NightBackdrop>
      <AbsoluteFill style={{ opacity: o, fontFamily: t.font }}>
        <div style={{ position: "absolute", top: 56, left: 0, right: 0, textAlign: "center", opacity: ramp(f, 0, 20) }}>
          <div style={{ fontSize: 20, letterSpacing: 4, fontWeight: 700, color: "#7fb4ff" }}>UNDER THE HOOD</div>
          <div style={{ fontSize: 46, color: "#fff", fontWeight: 300, marginTop: 10 }}>One question, followed through the system</div>
        </div>

        <AbsoluteFill style={{ transform: `scale(${zoom})`, transformOrigin: "50% 55%" }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            <defs>
              <filter id="glow"><feGaussianBlur stdDeviation="6" /></filter>
            </defs>
            {EDGES.map(([a, b, at]) => {
              const A = byId(a);
              const B = byId(b);
              const p = ramp(f, s(at), s(at) + 14);
              const x2 = A.x + (B.x - A.x) * p;
              const y2 = A.y + (B.y - A.y) * p;
              return <line key={a + b} x1={A.x} y1={A.y} x2={x2} y2={y2} stroke="rgba(160,200,255,0.45)" strokeWidth={3} strokeDasharray={A.main && B.main ? undefined : "8 8"} />;
            })}
            {dotOn ? (
              <>
                <circle cx={dotX} cy={ROW} r={22} fill="#fff" opacity={0.35} filter="url(#glow)" />
                <circle cx={dotX} cy={ROW} r={9} fill="#fff" />
              </>
            ) : null}
          </svg>

          {NODES.map((n) => {
            const p = enter(f, s(n.at), 14);
            const active = Math.abs(sec - n.at) < 2.4 || (n.main && Math.abs(dotX - n.x) < 40 && dotOn);
            const Icon = n.icon;
            return (
              <div
                key={n.id}
                style={{
                  position: "absolute",
                  left: n.x - W / 2,
                  top: n.y - H / 2,
                  width: W,
                  height: H,
                  borderRadius: 20,
                  padding: "16px 18px",
                  background: active ? "rgba(255,255,255,0.14)" : "rgba(255,255,255,0.06)",
                  border: `1.5px solid ${active ? n.color : "rgba(255,255,255,0.14)"}`,
                  boxShadow: active ? `0 0 40px -6px ${n.color}` : "none",
                  opacity: p,
                  transform: `scale(${0.85 + 0.15 * p})`,
                  color: "#fff",
                  backdropFilter: "blur(4px)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <Icon size={24} color={n.color} />
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{n.title}</div>
                </div>
                <div style={{ fontSize: 17, color: "rgba(220,232,255,0.75)", marginTop: 10 }}>{n.sub}</div>
                <div
                  style={{
                    position: "absolute", top: -14, right: -14, width: 34, height: 34, borderRadius: 17, background: "#fff",
                    display: "grid", placeItems: "center", opacity: swap, transform: `scale(${swap}) rotate(${(1 - swap) * -90}deg)`,
                  }}
                >
                  <Swap size={18} color={t.night} />
                </div>
              </div>
            );
          })}
        </AbsoluteFill>

        {/* Act 3 finale: tested, open, replaceable. */}
        <div style={{ position: "absolute", left: 0, right: 0, bottom: 140, display: "flex", justifyContent: "center", gap: 22, opacity: ring, transform: `translateY(${(1 - ring) * 30}px)` }}>
          {[
            { icon: Chart, text: `Evals: ${evalStats.cases} cases · ${evalStats.turns} turns · ${evalStats.languages} languages` },
            { icon: Check, text: "Numbers exact · forbidden promises: 0" },
            { icon: Swap, text: "Open models · Swiss hosting · every part replaceable" },
          ].map(({ icon: I, text }) => (
            <div key={text} style={{ display: "flex", alignItems: "center", gap: 12, padding: "14px 22px", borderRadius: 999, background: "rgba(255,255,255,0.1)", border: "1px solid rgba(255,255,255,0.18)", color: "#fff", fontSize: 22 }}>
              <I size={22} color="#7fb4ff" /> {text}
            </div>
          ))}
        </div>
      </AbsoluteFill>
    </NightBackdrop>
  );
};
