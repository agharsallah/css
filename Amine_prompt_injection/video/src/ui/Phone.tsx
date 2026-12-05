import React from "react";
import { t } from "../theme";
import { Mic, Sparkle } from "./icons";
import { Waveform } from "./Waveform";

/** A phone shell, 430 × 900 logical px. Children are the screen. */
export const Phone: React.FC<{ children: React.ReactNode; style?: React.CSSProperties; scale?: number }> = ({
  children,
  style,
  scale = 1,
}) => (
  <div
    style={{
      width: 430,
      height: 900,
      borderRadius: 64,
      padding: 14,
      background: "linear-gradient(160deg, #1d2a44, #0b1426)",
      boxShadow: "0 50px 100px -30px rgba(0,30,80,0.55), 0 0 0 2px rgba(255,255,255,0.06) inset",
      transform: `scale(${scale})`,
      transformOrigin: "center",
      ...style,
    }}
  >
    <div
      style={{
        width: "100%",
        height: "100%",
        borderRadius: 52,
        overflow: "hidden",
        background: t.page,
        position: "relative",
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div style={{ position: "absolute", top: 12, left: "50%", transform: "translateX(-50%)", width: 120, height: 34, borderRadius: 20, background: "#0b1426", zIndex: 5 }} />
      {children}
    </div>
  </div>
);

export const AppHeader: React.FC<{ status?: string; tone?: "idle" | "listen" | "think" | "speak" }> = ({ status = "Bereit", tone = "idle" }) => {
  const color = tone === "listen" ? t.error : tone === "think" ? t.ai : tone === "speak" ? t.cyanAA : t.success;
  return (
    <div style={{ padding: "64px 26px 16px", display: "flex", alignItems: "center", gap: 14, background: t.card, boxShadow: "0 1px 0 rgba(0,50,125,0.08)" }}>
      <div style={{ width: 46, height: 46, borderRadius: 14, background: t.gradBrand, display: "grid", placeItems: "center", color: "#fff" }}>
        <Sparkle size={24} color="#fff" />
      </div>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: 21, fontWeight: 700, color: t.text }}>Versicherungs-Assistent</div>
        <div style={{ fontSize: 15, color: t.muted, display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ width: 8, height: 8, borderRadius: 4, background: color }} />
          {status}
        </div>
      </div>
      <div style={{ fontSize: 13, color: t.ai, background: t.aiSurface, padding: "5px 10px", borderRadius: 10, fontWeight: 500 }}>KI</div>
    </div>
  );
};

export const UserBubble: React.FC<{ children: React.ReactNode; meta?: React.ReactNode; style?: React.CSSProperties }> = ({ children, meta, style }) => (
  <div style={{ alignSelf: "flex-end", maxWidth: "86%", ...style }}>
    <div style={{ background: t.blue, color: "#fff", padding: "14px 18px", borderRadius: "22px 22px 6px 22px", fontSize: 19, lineHeight: 1.38, fontWeight: 300 }}>
      {children}
    </div>
    {meta ? <div style={{ display: "flex", justifyContent: "flex-end", gap: 6, marginTop: 8 }}>{meta}</div> : null}
  </div>
);

export const BotBubble: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div
    style={{
      alignSelf: "flex-start",
      maxWidth: "92%",
      background: t.card,
      color: t.text,
      padding: "16px 18px",
      borderRadius: "22px 22px 22px 6px",
      fontSize: 18,
      lineHeight: 1.42,
      boxShadow: "0 10px 30px -14px rgba(0,50,125,0.25)",
      ...style,
    }}
  >
    {children}
  </div>
);

/** Bottom bar: big mic. When listening, a live waveform from the real clip. */
export const MicBar: React.FC<{ listening?: boolean; src?: string; offsetFrames?: number; pulse?: number }> = ({ listening, src, offsetFrames, pulse = 0 }) => (
  <div style={{ marginTop: "auto", padding: "18px 22px 34px", background: t.card, boxShadow: "0 -1px 0 rgba(0,50,125,0.08)", display: "flex", alignItems: "center", gap: 16 }}>
    <div style={{ flex: 1, height: 64, borderRadius: 32, background: t.subtle, display: "flex", alignItems: "center", justifyContent: "center", color: listening ? t.error : t.muted, overflow: "hidden" }}>
      {listening ? (
        <Waveform src={src} offsetFrames={offsetFrames} bars={30} height={44} width={250} color={t.error} />
      ) : (
        <span style={{ fontSize: 18 }}>Fragen Sie einfach …</span>
      )}
    </div>
    <div
      style={{
        width: 72,
        height: 72,
        borderRadius: 36,
        background: listening ? t.error : t.blue,
        display: "grid",
        placeItems: "center",
        boxShadow: `0 0 0 ${8 + pulse * 10}px color-mix(in srgb, ${listening ? t.error : t.blue} ${Math.round(18 - pulse * 12)}%, transparent)`,
      }}
    >
      <Mic size={32} color="#fff" />
    </div>
  </div>
);

export const Chat: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ flex: 1, padding: "22px 20px", display: "flex", flexDirection: "column", gap: 16, justifyContent: "flex-end", overflow: "hidden" }}>{children}</div>
);
