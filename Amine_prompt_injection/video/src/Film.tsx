import React from "react";
import { AbsoluteFill, Audio, Sequence, interpolate, staticFile } from "remotion";
import { CUSTOMER_AUDIO, MUSIC, SCENES, SceneId, TOTAL_SECONDS, VO, s } from "./timeline";
import { Answer, Bill, ColdOpen, FollowUp, Listen, PhoneIntro, Speak } from "./scenes/act1";
import { Limit, Recommend } from "./scenes/act2";
import { Hood } from "./scenes/act3";
import { Close, Montage } from "./scenes/close";
import { VoSubtitles } from "./ui/text";

const REGISTRY: Record<SceneId, React.FC<{ dur: number }>> = {
  coldOpen: ColdOpen,
  bill: Bill,
  phone: PhoneIntro,
  listen: Listen,
  answer: Answer,
  speak: Speak,
  followUp: FollowUp,
  recommend: Recommend,
  limit: Limit,
  hood: Hood,
  montage: Montage,
  close: Close,
};

// Music level: low under narration and customer voices, up in the gaps, out at the end.
const musicVolume = (frame: number) => {
  const sec = frame / 30;
  const speaking =
    VO.some((v) => sec > v.at - 0.3 && sec < v.at + v.text.length / 13 + 0.4) ||
    CUSTOMER_AUDIO.some(([a, b]) => sec > a - 0.3 && sec < b + 0.3);
  const base = speaking ? 0.14 : 0.32;
  const fadeOut = interpolate(sec, [TOTAL_SECONDS - 4, TOTAL_SECONDS], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeIn = interpolate(sec, [0, 2], [0, 1], { extrapolateRight: "clamp" });
  return base * fadeOut * fadeIn;
};

export const Film: React.FC<{ subtitles: boolean; narration?: boolean }> = ({ subtitles, narration = true }) => (
  <AbsoluteFill style={{ background: "#000" }}>
    {narration
      ? VO.map((v) => (
          <Sequence key={v.file} name={`vo ${v.text.slice(0, 24)}`} from={s(v.at)} durationInFrames={s(8)}>
            <Audio src={staticFile(v.file)} volume={1} />
          </Sequence>
        ))
      : null}
    {MUSIC ? <Audio src={staticFile(MUSIC)} volume={musicVolume} /> : null}
    {SCENES.map(([id, start, end]) => {
      const Scene = REGISTRY[id];
      const dur = s(end - start);
      return (
        <Sequence key={id} name={id} from={s(start)} durationInFrames={dur}>
          <Scene dur={dur} />
        </Sequence>
      );
    })}
    {subtitles ? <VoSubtitles /> : null}
  </AbsoluteFill>
);
