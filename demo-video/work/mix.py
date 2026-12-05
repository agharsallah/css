"""Build the final film: trim the screen recording at its sync flash, mix the sound, write the mp4.

Run from demo-video/work:  python3 mix.py rec/film_v8.mp4 ../heard-understood-supported.mp4 [crop w:h:x:y]
Sound: narration + customer recordings + bot answers at the times in cut/cues.json, music underneath
(lowered while anyone speaks), three impact effects.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
CUT = HERE / "cut"
plan = json.loads((CUT / "cues.json").read_text())
END = plan["end"]
MUSIC = HERE / "gen" / "music" / "music_a.mp3"
IMPACT = HERE / "gen" / "music" / "impact.mp3"


def run(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kw)


def film_start(rec):
    """Find the white sync flash; return the time of the film's first frame in the recording."""
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-t", "20", "-i", str(rec), "-vf",
         "scale=160:90,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-an", "-f", "null", "-"],
        capture_output=True, text=True, check=True).stdout
    t = flash = None
    for line in out.splitlines():
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"YAVG=([0-9.]+)", line)
        if m and float(m.group(1)) > 110:
            flash = t
            break
    if flash is None:
        raise SystemExit("sync flash not found in the recording")
    return flash + 0.65


def main():
    rec, out = Path(sys.argv[1]), Path(sys.argv[2])
    # The recorder does not always fill its frame with the page: the third argument is the page's area
    # in the recording (ffmpeg crop, w:h:x:y). Look at one frame of the recording to find it.
    crop = sys.argv[3] if len(sys.argv) > 3 else "1536:864:0:0"
    start = 0.0 if "render" in rec.name else film_start(rec)  # render.py output has exact timing, no flash
    print(f"film starts at {start:.2f}s in the recording; page area {crop}; length {END:.2f}s")

    inputs, filters, voices = [], [], []
    n = 0
    for name, at in plan["cues"].items():
        if not (CUT / f"{name}.wav").exists():
            print(f"missing {name}.wav: left silent (preview)")
            continue
        inputs += ["-i", str(CUT / f"{name}.wav")]
        gain = 1.0 if name.startswith("vo") else (1.25 if name.startswith("cust") else 1.1)
        filters.append(f"[{n}:a]loudnorm=I=-17:TP=-2:LRA=11,volume={gain},adelay={int(at * 1000)}:all=1[v{n}]")
        voices.append(f"[v{n}]")
        n += 1
    filters.append(f"{''.join(voices)}amix=inputs={len(voices)}:normalize=0,apad=whole_dur={END}[voice]")
    filters.append("[voice]asplit=2[voice1][voice2]")

    fx = []
    for name, at, vol in plan["effects"]:
        inputs += ["-i", str(IMPACT)]
        filters.append(f"[{n}:a]volume={vol},adelay={int(max(0, at) * 1000)}:all=1[f{n}]")
        fx.append(f"[f{n}]")
        n += 1

    inputs += ["-i", str(MUSIC)]
    fade_out = END - 2.5
    filters.append(
        f"[{n}:a]atrim=0:{END},volume=0.5,afade=t=in:d=1.5,afade=t=out:st={fade_out}:d=2.5[m0];"
        f"[m0][voice2]sidechaincompress=threshold=0.02:ratio=9:attack=60:release=700[music]")
    filters.append(f"[voice1][music]{''.join(fx)}amix=inputs={2 + len(fx)}:normalize=0,alimiter=limit=0.95,atrim=0:{END}[a]")

    vid = n + 1
    inputs += ["-ss", f"{start:.3f}", "-t", f"{END:.3f}", "-i", str(rec)]
    filters.append(f"[{vid}:v]crop={crop},fps=30,scale=1920:1080:flags=lanczos,format=yuv420p,fade=t=out:st={END - 0.6}:d=0.6[v]")

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", "-t", f"{END:.3f}", str(out)]
    subprocess.run(cmd, check=True)
    probe = run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "csv=p=0", str(out)]).stdout.strip()
    print("written", out, probe)


if __name__ == "__main__":
    main()
