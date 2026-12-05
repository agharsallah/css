"""Find the long pauses in a narration take, to cut it into lines. Usage: python3 split_vo.py gen/vo/take5.mp3 [min_pause]"""
import re, subprocess, sys
src = sys.argv[1]; gap = float(sys.argv[2]) if len(sys.argv) > 2 else 0.55
out = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-af", f"silencedetect=noise=-38dB:d={gap}", "-f", "null", "-"],
                     capture_output=True, text=True).stderr
starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
dur = float(re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).group(3)) + 60 * int(re.search(r"Duration: (\d+):(\d+)", out).group(2))
cuts, t0 = [], 0.0
for s, e in zip(starts, ends):
    cuts.append((round(max(0, t0 - 0.05), 2), round(s + 0.12, 2))); t0 = e
cuts.append((round(t0 - 0.05, 2), round(dur, 2)))
for i, c in enumerate(cuts, 1): print(i, c, round(c[1] - c[0], 2))
