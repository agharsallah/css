import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { t } from "../theme";
import { s } from "../timeline";
import { LightBackdrop } from "../ui/Backdrop";
import { Globe, Hand, Sparkle } from "../ui/icons";
import { enter, fadeInOut, ramp, rise } from "../ui/motion";
import { Card, Chip, Eyebrow } from "../ui/primitives";
import { AvatarSlot, BRoll, Statement } from "./act1";
import { broll } from "../content";

// ---------------------------------------------------------------------------------------------------------
// 1:58 Montage: four tiles, one per audience. French text: answer-engine eval http-70b, case C-002.
// ---------------------------------------------------------------------------------------------------------
export const Montage: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const o = fadeInOut(f, dur, 10, 12);
  const tile = (i: number) => enter(f, 6 + i * 16, 16);
  const Tile: React.FC<{ i: number; eyebrow: string; children: React.ReactNode }> = ({ i, eyebrow, children }) => (
    <Card style={{ ...rise(tile(i), 40), height: 380, display: "flex", flexDirection: "column", gap: 18 }} pad={34}>
      <Eyebrow>{eyebrow}</Eyebrow>
      {children}
    </Card>
  );
  return (
    <LightBackdrop>
      <AbsoluteFill style={{ opacity: o, fontFamily: t.font, padding: "120px 110px", display: "grid", gridTemplateColumns: "1fr 1fr", gap: 36 }}>
        <Tile i={0} eyebrow="Français">
          <div style={{ fontSize: 30, lineHeight: 1.4, color: t.text }}>
            « Pour savoir si votre franchise est déjà payée cette année, il me faut deux informations … »
          </div>
          <div style={{ marginTop: "auto" }}><Chip tone="cyan" icon={<Globe size={20} />}>fr-CH · question in French, answer in French</Chip></div>
        </Tile>
        <Tile i={1} eyebrow="Swiss sign language (DSGS)">
          <div style={{ display: "flex", gap: 26, alignItems: "center" }}>
            <div style={{ width: 150, height: 150, borderRadius: 30, background: t.tintPurple, display: "grid", placeItems: "center" }}>
              <Hand size={88} color={t.ai} stroke={1.5} />
            </div>
            <div style={{ fontSize: 28, color: t.text, lineHeight: 1.4 }}>Front camera → hand landmarks → signs → a German question.</div>
          </div>
          <div style={{ marginTop: "auto" }}><Chip tone="ai">sgg-CH · sign-api</Chip></div>
        </Tile>
        <Tile i={2} eyebrow="An avatar that listens">
          <div style={{ display: "flex", gap: 60, alignItems: "center", paddingLeft: 30 }}>
            <AvatarSlot f={f} speaking size={170} label="Frau" />
            <AvatarSlot f={f + 20} speaking={false} size={170} label="Mann" />
          </div>
        </Tile>
        <Tile i={3} eyebrow="Every region">
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
            {["Basel-gsw-BS", "Bern-gsw-BE", "Wallis-gsw-VS", "Innerschweiz-gsw-LU", "Zürich-gsw-ZH", "French-fr-CH", "it-CH", "en"].map((x, i) => (
              <span key={x} style={rise(enter(f, 60 + i * 4), 10)}>
                <Chip tone={i < 5 ? "blue" : "cyan"} size={22}>{x}</Chip>
              </span>
            ))}
          </div>
        </Tile>
      </AbsoluteFill>
    </LightBackdrop>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 2:08 Close: the bill again, understood. Then the line, then the end card.
// ---------------------------------------------------------------------------------------------------------
export const Close: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const billOut = 1 - ramp(f, s(1.9), s(2.5));
  const words = ["Heard.", "Understood.", "Supported."];
  const endCard = enter(f, s(6));
  const allOut = 1 - ramp(f, dur - 20, dur);
  return (
    <AbsoluteFill style={{ background: "#000", fontFamily: t.font, opacity: allOut }}>
      <AbsoluteFill style={{ background: "radial-gradient(ellipse at 40% 30%, #6b4a2b, #2a1a0d 75%)", opacity: billOut }}>
        {broll.relief ? (
          <BRoll src={broll.relief} dur={s(3)} dim={0} />
        ) : (
          <AbsoluteFill style={{ display: "grid", placeItems: "center", transform: `scale(${interpolate(f, [0, s(2.5)], [1.06, 1])}) rotate(-3deg)` }}>
            <Statement resolved f={f} />
          </AbsoluteFill>
        )}
        <AbsoluteFill style={{ boxShadow: "inset 0 0 300px rgba(0,0,0,0.75)" }} />
      </AbsoluteFill>

      <AbsoluteFill style={{ opacity: 1 - billOut }}>
      <LightBackdrop>
        <AbsoluteFill style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
          <div style={{ display: "flex", gap: 34, transform: `translateY(${-endCard * 120}px) scale(${1 - endCard * 0.3})` }}>
            {words.map((w, i) => {
              const p = enter(f, s(2.5) + i * 16);
              return (
                <div key={w} style={{ ...rise(p, 30), fontSize: 104, fontWeight: 700, letterSpacing: -3, color: i === 2 ? t.cyanAA : t.blue }}>
                  {w}
                </div>
              );
            })}
          </div>
          <div style={{ ...rise(endCard, 30), position: "absolute", top: 520, textAlign: "center" }}>
            <div style={{ display: "inline-flex", alignItems: "center", gap: 18 }}>
              <div style={{ width: 72, height: 72, borderRadius: 20, background: t.gradBrand, display: "grid", placeItems: "center" }}>
                <Sparkle size={40} color="#fff" />
              </div>
              <div style={{ textAlign: "left" }}>
                <div style={{ fontSize: 44, fontWeight: 700, color: t.text }}>Swiss health-insurance voicebot</div>
                <div style={{ fontSize: 24, color: t.text2 }}>Hack Apertus · CSS challenge · built on Apertus</div>
              </div>
            </div>
            <div style={{ fontSize: 18, color: t.muted, marginTop: 40 }}>
              Customer voices: CSS challenge test recordings. Narration, music and B-roll: open models.
            </div>
          </div>
        </AbsoluteFill>
      </LightBackdrop>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
