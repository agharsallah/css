import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { t } from "../theme";
import { VO } from "../timeline";
import { FPS } from "../timeline";

/** Words appear one by one (like a live transcript), from `start` frame, `perWord` frames each. */
export const TypeWords: React.FC<{
  text: string;
  start?: number;
  perWord?: number;
  style?: React.CSSProperties;
  render?: (word: string, i: number) => React.ReactNode;
}> = ({ text, start = 0, perWord = 4, style, render }) => {
  const frame = useCurrentFrame();
  const words = text.split(" ");
  return (
    <span style={style}>
      {words.map((w, i) => {
        const p = interpolate(frame, [start + i * perWord, start + i * perWord + 6], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        return (
          <span key={i} style={{ opacity: p, filter: `blur(${(1 - p) * 4}px)`, display: "inline-block", marginRight: "0.28em" }}>
            {render ? render(w, i) : w}
          </span>
        );
      })}
    </span>
  );
};

/** Counts a number up from `from` to `to` between two frames, formatted Swiss style (1'000). */
export const CountUp: React.FC<{ from?: number; to: number; start: number; end: number; prefix?: string }> = ({
  from = 0,
  to,
  start,
  end,
  prefix = "",
}) => {
  const frame = useCurrentFrame();
  const v = Math.round(
    interpolate(frame, [start, end], [from, to], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
  );
  return (
    <span style={{ fontVariantNumeric: "tabular-nums" }}>
      {prefix}
      {v.toLocaleString("de-CH").replace(/’/g, "'")}
    </span>
  );
};

/**
 * Voice-over subtitles, film-wide. Shows the VO line active at the current film time.
 * Kept until the narration is recorded so the cut can be judged with the words in place.
 */
export const VoSubtitles: React.FC<{ dark?: boolean }> = ({ dark }) => {
  const frame = useCurrentFrame();
  const sec = frame / FPS;
  let idx = -1;
  for (let i = 0; i < VO.length; i++) if (VO[i].at <= sec) idx = i;
  if (idx < 0) return null;
  const line = VO[idx];
  const next = VO[idx + 1]?.at ?? line.at + 6;
  const end = Math.min(next, line.at + Math.max(2.6, line.text.length / 15));
  if (sec > end) return null;
  const local = (sec - line.at) * FPS;
  const out = (end - sec) * FPS;
  const o = Math.min(1, local / 8, out / 8);
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 64, display: "flex", justifyContent: "center", opacity: o, fontFamily: t.font }}>
      <div
        style={{
          maxWidth: 1300,
          padding: "14px 28px",
          borderRadius: 16,
          background: dark ? "rgba(3,22,58,0.72)" : "rgba(0,50,125,0.82)",
          color: "#fff",
          fontSize: 34,
          fontWeight: 300,
          lineHeight: 1.3,
          textAlign: "center",
          backdropFilter: "blur(6px)",
        }}
      >
        {line.text}
      </div>
    </div>
  );
};

export const H1: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div style={{ fontSize: 76, fontWeight: 700, color: t.text, letterSpacing: -1.5, lineHeight: 1.05, ...style }}>{children}</div>
);
