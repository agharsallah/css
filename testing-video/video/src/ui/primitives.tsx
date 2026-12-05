import React from "react";
import { t } from "../theme";

type Tone = "blue" | "cyan" | "ai" | "success" | "warning" | "error" | "neutral" | "dark";

const toneStyle: Record<Tone, React.CSSProperties> = {
  blue: { background: t.tintBlue, color: t.blue },
  cyan: { background: t.tintCyan, color: t.cyanAA },
  ai: { background: t.aiSurface, color: t.ai },
  success: { background: t.successBg, color: t.success },
  warning: { background: t.warningBg, color: t.warning },
  error: { background: t.errorBg, color: t.error },
  neutral: { background: t.subtle, color: t.text2 },
  dark: { background: "rgba(255,255,255,0.08)", color: "#dce8ff", border: "1px solid rgba(255,255,255,0.14)" },
};

export const Chip: React.FC<{
  tone?: Tone;
  icon?: React.ReactNode;
  children: React.ReactNode;
  size?: number;
  style?: React.CSSProperties;
}> = ({ tone = "blue", icon, children, size = 22, style }) => (
  <span
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: size * 0.4,
      padding: `${size * 0.32}px ${size * 0.7}px`,
      borderRadius: t.rFull,
      fontSize: size,
      fontWeight: 500,
      letterSpacing: 0.2,
      whiteSpace: "nowrap",
      ...toneStyle[tone],
      ...style,
    }}
  >
    {icon}
    {children}
  </span>
);

export const Dot: React.FC<{ color: string; size?: number; glow?: boolean }> = ({ color, size = 10, glow }) => (
  <span
    style={{
      width: size,
      height: size,
      borderRadius: "50%",
      background: color,
      display: "inline-block",
      boxShadow: glow ? `0 0 0 ${size * 0.5}px color-mix(in srgb, ${color} 22%, transparent)` : undefined,
    }}
  />
);

export const Card: React.FC<{
  children: React.ReactNode;
  style?: React.CSSProperties;
  pad?: number;
  accent?: string;
}> = ({ children, style, pad = 32, accent }) => (
  <div
    style={{
      background: t.card,
      borderRadius: 20,
      boxShadow: "0 1px 2px rgba(0,50,125,0.06), 0 24px 60px -18px rgba(0,50,125,0.22)",
      padding: pad,
      position: "relative",
      overflow: "hidden",
      ...style,
    }}
  >
    {accent ? <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 6, background: accent }} /> : null}
    {children}
  </div>
);

export const Button: React.FC<{
  children: React.ReactNode;
  variant?: "primary" | "secondary" | "ai";
  size?: number;
  style?: React.CSSProperties;
  icon?: React.ReactNode;
}> = ({ children, variant = "primary", size = 22, style, icon }) => {
  const v: React.CSSProperties =
    variant === "primary"
      ? { background: t.blue, color: t.inverse }
      : variant === "ai"
        ? { background: t.gradAI, color: t.inverse }
        : { background: "transparent", color: t.blue, boxShadow: `inset 0 0 0 2px ${t.blue}` };
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 10,
        padding: `${size * 0.6}px ${size * 1.2}px`,
        borderRadius: "var(--css-radius-button)",
        fontSize: size,
        fontWeight: 500,
        ...v,
        ...style,
      }}
    >
      {icon}
      {children}
    </span>
  );
};

/** Small label above a block of content, uppercase and tracked. */
export const Eyebrow: React.FC<{ children: React.ReactNode; color?: string; size?: number }> = ({
  children,
  color = t.cyanAA,
  size = 18,
}) => (
  <div style={{ fontSize: size, fontWeight: 700, letterSpacing: size * 0.14, textTransform: "uppercase", color }}>
    {children}
  </div>
);

export const SourceChip: React.FC<{ n: number; label: string; host: string }> = ({ n, label, host }) => (
  <div
    style={{
      display: "flex",
      alignItems: "center",
      gap: 14,
      padding: "12px 18px",
      borderRadius: 14,
      background: t.tintBlue,
      color: t.text,
    }}
  >
    <span
      style={{
        width: 30,
        height: 30,
        borderRadius: 8,
        background: t.blue,
        color: t.inverse,
        display: "grid",
        placeItems: "center",
        fontSize: 17,
        fontWeight: 700,
      }}
    >
      {n}
    </span>
    <div>
      <div style={{ fontSize: 19, fontWeight: 500 }}>{label}</div>
      <div style={{ fontSize: 15, color: t.muted }}>{host}</div>
    </div>
  </div>
);
