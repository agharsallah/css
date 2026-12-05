"""Talking loops for the voicebot app's photoreal figure ("Darstellung: Video"), from the videos rendered in advance
with LongCat-Video-Avatar (research/longcat-avatar). No GPU, no model: ffmpeg only.

For each figure: the first SECONDS of its A-038 answer video, played forward and then backward (a boomerang: the loop
point is seamless, and reversed talking reads as talking), muted -> web/videos/talk_<id>.mp4; its first frame (hands
clasped, mouth closed) -> web/videos/still_<id>.jpg. The app plays the loop under the voice of any answer: the mouth
moves with speech, but not word by word.

Waiting: once research/longcat-avatar has rendered the figure listening in silence (inputs/idle_<id>.json, see its
README), its video becomes web/videos/idle_<id>.mp4 (forward, then backward), the loop the app shows between answers.
Without it the app breathes the still.

    python make_video_loops.py            # needs ffmpeg on PATH
"""

import shutil
import subprocess
import sys
from pathlib import Path

VIDEOS = Path(__file__).parent / "web" / "videos"
RENDERS = Path(__file__).parents[1] / "research" / "longcat-avatar" / "outputs"
# figure id -> its A-038 video (avatar/server.py names videos by the answer's cache key)
SOURCES = {"f": "d0114438ba279ea2e7e02c04.mp4", "m": "010f91a951e1476e5d281598.mp4"}
SECONDS = 10       # forward part; the loop is twice as long
SIZE = "624:816"   # 3/4 of the 832x1088 render: plenty for the Hören pane, a third of the bytes
IDLE_SKIP = 0.5    # the first moment of a render settles from the portrait


def boomerang(src: Path, out: Path, start: float = 0, seconds: float | None = None) -> None:
    """src from `start` (for `seconds`, or to its end), forward then backward, muted, scaled -> out."""
    span = ["-t", str(seconds)] if seconds else []
    run("-ss", str(start), *span, "-i", str(src), "-an",
        "-filter_complex", f"[0:v]scale={SIZE},split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0[v]",
        "-map", "[v]", "-c:v", "libx264", "-crf", "24", "-preset", "slow", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(out))


def run(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def main() -> int:
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found", file=sys.stderr)
        return 1
    for fid, name in SOURCES.items():
        src = VIDEOS / name
        if not src.exists():
            print(f"skip {fid}: {src} missing", file=sys.stderr)
            continue
        loop, still = VIDEOS / f"talk_{fid}.mp4", VIDEOS / f"still_{fid}.jpg"
        boomerang(src, loop, seconds=SECONDS)
        run("-i", str(src), "-vf", f"scale={SIZE}", "-frames:v", "1", "-q:v", "3", str(still))
        print(f"{fid}: {loop.name} ({loop.stat().st_size // 1024} KB), {still.name}")
        renders = sorted(RENDERS.glob(f"idle_{fid}_*/*.mp4"))
        if renders:
            idle = VIDEOS / f"idle_{fid}.mp4"
            boomerang(renders[-1], idle, start=IDLE_SKIP)
            print(f"{fid}: {idle.name} ({idle.stat().st_size // 1024} KB) from {renders[-1].relative_to(RENDERS)}")
        else:
            print(f"{fid}: no waiting render yet (research/longcat-avatar/outputs/idle_{fid}_*)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
