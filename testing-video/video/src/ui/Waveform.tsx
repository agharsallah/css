import React from "react";
import { useAudioData, visualizeAudio } from "@remotion/media-utils";
import { useCurrentFrame } from "remotion";
import { FPS } from "../timeline";

/**
 * Live bars from a real audio file (the CSS recordings). `offsetFrames` is where in the file playback started,
 * so the bars match what is heard. Falls back to a gentle idle pulse before the data has loaded or when no src.
 */
export const Waveform: React.FC<{
  src?: string;
  offsetFrames?: number;
  bars?: number;
  height?: number;
  width?: number;
  color?: string;
  active?: boolean;
}> = ({ src, offsetFrames = 0, bars = 48, height = 120, width = 520, color = "currentColor", active = true }) => {
  const frame = useCurrentFrame();
  const audio = useAudioData(src ?? "");
  let values: number[];
  if (src && audio && active) {
    const raw = visualizeAudio({ fps: FPS, frame: frame + offsetFrames, audioData: audio, numberOfSamples: 128, smoothing: true });
    // Mirror the low half of the spectrum so the shape is symmetric, like a voice meter.
    const half = raw.slice(2, 2 + bars / 2).map((v) => Math.min(1, Math.sqrt(v) * 2.2));
    values = [...half.slice().reverse(), ...half];
  } else {
    values = Array.from({ length: bars }, (_, i) => 0.08 + 0.05 * Math.sin(frame / 9 + i * 0.5));
  }
  const gap = 5;
  const w = (width - gap * (bars - 1)) / bars;
  return (
    <div style={{ display: "flex", alignItems: "center", gap, height, width }}>
      {values.map((v, i) => (
        <div
          key={i}
          style={{
            width: w,
            height: Math.max(w, v * height),
            borderRadius: w,
            background: color,
            opacity: 0.35 + 0.65 * Math.min(1, v * 1.4),
          }}
        />
      ))}
    </div>
  );
};
