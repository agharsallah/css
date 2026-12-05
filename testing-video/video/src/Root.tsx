import React from "react";
import { Composition, continueRender, delayRender } from "remotion";
import "../../../ui-design-token/css/index.css";
import { Film } from "./Film";
import { FPS, HEIGHT, TOTAL_SECONDS, WIDTH, s } from "./timeline";

// Hold every frame until MuseoSans is loaded, so no frame renders in the fallback font.
const fontHandle = delayRender("MuseoSans");
Promise.all([100, 300, 500, 700].map((w) => document.fonts.load(`${w} 40px MuseoSans`))).finally(() =>
  continueRender(fontHandle),
);

export const Root: React.FC = () => (
  <Composition
    id="Film"
    component={Film}
    durationInFrames={s(TOTAL_SECONDS)}
    fps={FPS}
    width={WIDTH}
    height={HEIGHT}
    defaultProps={{ subtitles: true }}
  />
);
