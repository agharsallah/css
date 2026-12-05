import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { t } from "../theme";

/** Light stage: warm page colour with two slow brand-tinted light fields. */
export const LightBackdrop: React.FC<{ children?: React.ReactNode }> = ({ children }) => {
  const f = useCurrentFrame();
  const a = Math.sin(f / 140) * 60;
  const b = Math.cos(f / 170) * 80;
  return (
    <AbsoluteFill style={{ background: t.page, overflow: "hidden" }}>
      <div style={{ position: "absolute", width: 1200, height: 1200, left: -300 + a, top: -500 + b, borderRadius: "50%", background: "radial-gradient(circle, rgba(0,164,224,0.16), transparent 62%)" }} />
      <div style={{ position: "absolute", width: 1100, height: 1100, right: -350 - b, bottom: -560 + a, borderRadius: "50%", background: "radial-gradient(circle, rgba(69,79,154,0.14), transparent 62%)" }} />
      {children}
    </AbsoluteFill>
  );
};

/** Dark stage for the architecture act: deep blue with a faint grid. */
export const NightBackdrop: React.FC<{ children?: React.ReactNode }> = ({ children }) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 40%, ${t.night2}, ${t.night} 70%)`, overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(120,170,255,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(120,170,255,0.06) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          backgroundPosition: `${-f * 0.2}px ${-f * 0.1}px`,
          maskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
        }}
      />
      {children}
    </AbsoluteFill>
  );
};
