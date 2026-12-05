#!/usr/bin/env python3
"""Grade every clip in gen/video/ into film/media/ with one shared look.

Each gen/video/<name>.mp4 -> film/media/<name>.mp4 (1920x1080, source fps, no audio).
open.mp4 and close.mp4 also get slowed copies open_slow.mp4 / close_slow.mp4 (v1 convention:
stretched to a fixed length, motion-interpolated to 30 fps).

Usage: python3 grade.py [name ...]   (no names = all clips)
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "gen" / "video"
OUT = HERE / "film" / "media"

GRADE = (
    "curves=preset=medium_contrast,"
    "colorbalance=bs=-0.03:rh=0.04,"
    "eq=saturation=0.92:gamma=1.1,"
    "vignette=PI/5"
)
SCALE = "scale=1920:1080:flags=lanczos,setsar=1"
ENC = ["-an", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
       "-g", "30", "-movflags", "+faststart"]

# v1 slowed clips: target length in seconds at 30 fps (durations of the v1 files).
SLOW = {"open": 10.8333, "close": 8.8}


def duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
         "-of", "csv=p=0", str(path)], text=True)
    return float(out.strip())


def run(src: Path, dst: Path, vf: str, extra=()) -> None:
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", vf, *extra, *ENC, str(dst)]
    print(dst.name, flush=True)
    subprocess.run(cmd, check=True)


def main(names) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    clips = sorted(p for p in SRC.glob("*.mp4") if not names or p.stem in names)
    for src in clips:
        run(src, OUT / f"{src.stem}.mp4", f"{SCALE},{GRADE}")
        if src.stem in SLOW:
            target = SLOW[src.stem]
            k = target / duration(src)
            vf = (f"setpts={k:.5f}*PTS,minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1,"
                  f"{SCALE},{GRADE},tpad=stop_mode=clone:stop_duration=0.5")
            run(src, OUT / f"{src.stem}_slow.mp4", vf, ["-r", "30", "-frames:v", str(round(target * 30))])


if __name__ == "__main__":
    main(set(sys.argv[1:]))
