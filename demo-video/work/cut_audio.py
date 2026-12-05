"""Cut the narration, the customer recordings and the bot's spoken answers into the clips the film uses.

Run from demo-video/work:  python3 cut_audio.py [--check]
--check also sends each clip to the local orchestrator's /v1/transcribe and prints what it hears.
"""
import json
import subprocess
import sys
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent.parent / "research" / "input-data" / "data"
OUT = HERE / "cut"
OUT.mkdir(exist_ok=True)

# Narration take 2, split at its long pauses (start, end in seconds).
VO = [
    (0.00, 9.69), (10.95, 19.98), (21.05, 28.89), (29.82, 31.91), (32.59, 35.03), (35.86, 41.93),
    (42.66, 44.21), (44.97, 48.23), (49.03, 57.84), (58.42, 64.19), (64.96, 71.54), (72.28, 78.16),
    (78.78, 85.12),
]
CLIPS = {
    # name: (source, start, end, language, dialect hint)
    "cust_basel_a": (DATA / "02_basel_frage02.wav", 5.85, 10.95, "de", "gsw-BS"),
    "cust_basel_b": (DATA / "02_basel_frage02.wav", 11.30, 13.45, "de", "gsw-BS"),
    "cust_wallis": (DATA / "08_wallis_frage08.wav", 13.50, 16.15, "de", "gsw-VS"),
    "bot_basel": (HERE / "audio" / "basel_answer.mp3", 0.0, 6.10, "de", None),
    "bot_wallis": (HERE / "audio" / "clarify_answer_wallis.mp3", 0.0, 4.25, "de", "gsw-VS"),
    "bot_emergency": (HERE / "audio" / "emergency_answer.mp3", 0.0, 3.60, "de", None),
}
for i, (a, b) in enumerate(VO, 1):
    CLIPS[f"vo{i:02d}"] = (HERE / "gen" / "vo" / "take2.mp3", a, b, "en", None)
# The opening and the closing line were re-recorded (same voice) so the film speaks of people of every age
# and of people who sign (opening: take 4, closing: take 3).
CLIPS["vo01"] = (HERE / "gen" / "vo" / "take4.mp3", 0.03, 14.8, "en", None)
CLIPS["vo13"] = (HERE / "gen" / "vo" / "take3.mp3", 14.45, 21.04, "en", None)


def cut(name, src, a, b):
    out = OUT / f"{name}.wav"
    fades = "afade=t=in:d=0.04,areverse,afade=t=in:d=0.08,areverse"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(a), "-to", str(b), "-i", str(src),
         "-af", fades, "-ar", "48000", "-ac", "2", str(out)],
        check=True,
    )
    return out


def hear(path, lang, dialect):
    boundary = uuid.uuid4().hex
    parts = []
    for key, value in (("lang", lang), ("dialect", dialect)):
        if value:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="audio"; filename="{path.name}"\r\n'
        f"Content-Type: audio/wav\r\n\r\n".encode() + path.read_bytes() + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        "http://localhost:8060/v1/transcribe", data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        return json.load(urllib.request.urlopen(req, timeout=90))
    except Exception as exc:  # the check is best effort
        return {"text": f"(check failed: {exc})", "words": []}


def main():
    check = "--check" in sys.argv
    durations = {}
    for name, (src, a, b, lang, dialect) in CLIPS.items():
        out = cut(name, src, a, b)
        durations[name] = round(b - a, 2)
        line = f"{name:14s} {b - a:5.2f}s"
        if check:
            r = hear(out, lang, dialect)
            line += "  | " + str(r.get("text"))
            if name.startswith("bot_"):
                line += "\n" + " " * 22 + " ".join(f"{w['word']}@{w['start']:.2f}" for w in r.get("words") or [])
        print(line)
    (OUT / "durations.json").write_text(json.dumps(durations, indent=1))


if __name__ == "__main__":
    main()
