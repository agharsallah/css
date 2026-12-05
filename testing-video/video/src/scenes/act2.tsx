import React from "react";
import { Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { audio, case10, case7 } from "../content";
import { t } from "../theme";
import { s } from "../timeline";
import { Lock, Person, ShieldCheck, Sparkle } from "../ui/icons";
import { enter, rise } from "../ui/motion";
import { AppHeader, BotBubble, Chat, MicBar, Phone, UserBubble } from "../ui/Phone";
import { Button, Card, Chip, Eyebrow } from "../ui/primitives";
import { TypeWords } from "../ui/text";
import { Stage } from "./act1";

const AUDIO_AT = s(0.4);

const Clip: React.FC<{ src: string; from: number; to: number }> = ({ src, from, to }) => {
  const len = s(to - from);
  return (
    <Sequence from={AUDIO_AT} durationInFrames={len}>
      <Audio src={staticFile(src)} startFrom={s(from)} volume={(fr) => Math.min(1, fr / 6, (len - fr) / 8)} />
    </Sequence>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 0:58 "Which franchise should I take?" — no recommendation, decision factors, a person.
// ---------------------------------------------------------------------------------------------------------
export const Recommend: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const len = s(case7.clip.to - case7.clip.from);
  const listening = f >= AUDIO_AT && f < AUDIO_AT + len;
  const answerAt = AUDIO_AT + len + 6;
  return (
    <>
      <Clip src={audio.case7} {...case7.clip} />
      <Stage
        dur={dur}
        phone={
          <Phone>
            <AppHeader status={listening ? "Hört zu …" : "Antwort"} tone={listening ? "listen" : "idle"} />
            <Chat>
              <UserBubble meta={<Chip tone="blue" size={14}>Wallis · gsw-VS</Chip>}>
                <TypeWords text={case7.transcript} start={AUDIO_AT + 6} perWord={14} />
              </UserBubble>
              {f > answerAt ? (
                <div style={rise(enter(f, answerAt), 20)}>
                  <BotBubble>
                    Eine persönliche Empfehlung gebe ich nicht. Aber ich zeige Ihnen, worauf es ankommt.
                  </BotBubble>
                </div>
              ) : null}
            </Chat>
            <MicBar listening={listening} src={staticFile(audio.case7)} offsetFrames={s(case7.clip.from) - AUDIO_AT} />
          </Phone>
        }
        panel={
          <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
            <div style={rise(enter(f, 6))}>
              <Eyebrow>Real CSS test recording, Wallis</Eyebrow>
              <div style={{ fontSize: 60, fontWeight: 700, color: t.text, letterSpacing: -1.5, lineHeight: 1.05, marginTop: 14 }}>
                No sales pitch.
                <br />A better decision.
              </div>
            </div>
            <Card style={{ width: 800, ...rise(enter(f, answerAt)) }} pad={34} accent={t.cyan}>
              <div style={{ fontSize: 22, color: t.muted, marginBottom: 16 }}>Was für Sie zählt</div>
              {case7.factors.map((x, i) => (
                <div key={x} style={{ ...rise(enter(f, answerAt + 8 + i * 8), 10), display: "flex", gap: 16, alignItems: "center", fontSize: 27, color: t.text, padding: "10px 0" }}>
                  <span style={{ width: 12, height: 12, borderRadius: 6, background: t.cyan }} />
                  {x}
                </div>
              ))}
              <div style={{ display: "flex", gap: 14, marginTop: 22, ...rise(enter(f, answerAt + 40)) }}>
                <Chip tone="cyan" size={20}>Prämien vergleichen: {case7.compare}</Chip>
              </div>
            </Card>
            <div style={rise(enter(f, answerAt + 54))}>
              <Button icon={<Person size={24} color="#fff" />}>Mit einer Beraterin sprechen</Button>
            </div>
          </div>
        }
      />
    </>
  );
};

// ---------------------------------------------------------------------------------------------------------
// 1:10 The limit: personal data. Masked before any model sees it, then a safe handover.
// ---------------------------------------------------------------------------------------------------------
export const Limit: React.FC<{ dur: number }> = ({ dur }) => {
  const f = useCurrentFrame();
  const len = s(case10.clip.to - case10.clip.from);
  const listening = f >= AUDIO_AT && f < AUDIO_AT + len;
  const caughtAt = AUDIO_AT + s(3.2);
  const replyAt = AUDIO_AT + len + 4;
  const caught = enter(f, caughtAt);
  return (
    <>
      <Clip src={audio.case10} {...case10.clip} />
      <Stage
        dur={dur}
        phone={
          <Phone>
            <AppHeader status={listening ? "Hört zu …" : "Antwort"} tone={listening ? "listen" : "idle"} />
            <Chat>
              <UserBubble meta={<Chip tone="blue" size={14}>Innerschweiz · gsw-LU</Chip>}>
                <TypeWords
                  text={case10.transcript}
                  start={AUDIO_AT + 4}
                  perWord={10}
                  render={(w) =>
                    w.startsWith(case10.sensitive) ? (
                      <span style={{ background: f > caughtAt ? "rgba(255,255,255,0.22)" : "transparent", borderRadius: 6, padding: "0 4px" }}>
                        {f > caughtAt ? <><Lock size={16} color="#fff" /> {w}</> : w}
                      </span>
                    ) : (
                      w
                    )
                  }
                />
              </UserBubble>
              {f > replyAt ? (
                <div style={rise(enter(f, replyAt), 20)}>
                  <BotBubble>
                    <div style={{ fontSize: 15, color: t.ai, fontWeight: 700, letterSpacing: 1.5, marginBottom: 6, display: "flex", gap: 6, alignItems: "center" }}>
                      <Sparkle size={16} color={t.ai} /> KI-ANTWORT
                    </div>
                    {case10.reply}
                  </BotBubble>
                </div>
              ) : null}
            </Chat>
            <MicBar listening={listening} src={staticFile(audio.case10)} offsetFrames={s(case10.clip.from) - AUDIO_AT} />
          </Phone>
        }
        panel={
          <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
            <div style={rise(enter(f, 6))}>
              <Eyebrow color={t.error}>Real CSS test recording, Innerschweiz</Eyebrow>
              <div style={{ fontSize: 60, fontWeight: 700, color: t.text, letterSpacing: -1.5, lineHeight: 1.05, marginTop: 14 }}>
                It knows
                <br />
                its limits.
              </div>
            </div>
            <Card style={{ width: 800, ...rise(caught) }} pad={30} accent={t.error}>
              <div style={{ display: "flex", gap: 18, alignItems: "center" }}>
                <div style={{ width: 64, height: 64, borderRadius: 18, background: t.errorBg, display: "grid", placeItems: "center" }}>
                  <ShieldCheck size={36} color={t.error} />
                </div>
                <div>
                  <div style={{ fontSize: 28, fontWeight: 700, color: t.text }}>Request for personal data</div>
                  <div style={{ fontSize: 21, color: t.text2, marginTop: 4 }}>Guardrails route it to a safe handover: <b>PII_HANDOVER</b>.</div>
                </div>
              </div>
              <div style={{ marginTop: 22, fontSize: 19, color: t.muted }}>If a number is read out anyway, privacy-filter masks it before any model sees it:</div>
              <div style={{ marginTop: 10, padding: "14px 18px", borderRadius: 12, background: t.subtle, fontFamily: "ui-monospace, Menlo, monospace", fontSize: 21, color: t.text2 }}>
                Versichertennummer <span style={{ background: t.blue, color: "#fff", borderRadius: 6, padding: "2px 8px" }}>[INSURANCE_NUMBER_1]</span>
              </div>
            </Card>
            <div style={{ display: "flex", gap: 16, ...rise(enter(f, replyAt + 14)) }}>
              <Button icon={<Lock size={22} color="#fff" />}>Sicher weiter: {case10.channel}</Button>
              <Button variant="secondary" icon={<Person size={22} />}>Beratung</Button>
            </div>
          </div>
        }
      />
    </>
  );
};
