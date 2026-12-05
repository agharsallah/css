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

# v2 narration. Lines kept from v1 come from take 2 (lines 3, 5, 7) and take 3 (the closing line); the seven new
# lines (1, 2, 6, 8, 9, 10, 11) come from take 5, one generation, split at its long pauses (python3 split_vo.py).
TAKE2 = {  # v1 line -> (start, end) in gen/vo/take2.mp3
    3: (21.05, 28.89), 5: (32.59, 35.03), 7: (42.66, 44.21),
}
TAKE5 = {  # v2 line -> (start, end) in gen/vo/take5.mp3 (word timings: gen/vo/take5_words.json)
    1: (0.00, 15.15), 2: (15.40, 23.10), 6: (23.30, 29.25), 8: (29.45, 39.05), 9: (39.25, 51.50),
    10: (51.70, 69.50), 11: (69.60, 79.52),
}
TEMPO5 = 1.12  # speed of the take-5 lines (atempo), to fit the two-minute limit
CLIPS = {
    # name: (source, start, end, language, dialect hint)
    "cust_basel_a": (DATA / "02_basel_frage02.wav", 5.85, 10.95, "de", "gsw-BS"),
    "cust_basel_b": (DATA / "02_basel_frage02.wav", 11.30, 13.45, "de", "gsw-BS"),
    "cust_wallis": (DATA / "08_wallis_frage08.wav", 13.50, 16.15, "de", "gsw-VS"),
    "bot_basel": (HERE / "audio" / "basel_answer.mp3", 0.0, 6.10, "de", None),
    "bot_wallis": (HERE / "audio" / "clarify_answer_wallis.mp3", 0.0, 4.25, "de", "gsw-VS"),
    "bot_emergency": (HERE / "audio" / "emergency_answer.mp3", 0.0, 3.60, "de", None),
}
for i, (a, b) in TAKE2.items():
    CLIPS[f"vo{i:02d}"] = (HERE / "gen" / "vo" / "take2.mp3", a, b, "en", None)
CLIPS["vo12"] = (HERE / "gen" / "vo" / "take3.mp3", 14.45, 21.04, "en", None)
if (HERE / "gen" / "vo" / "take5.mp3").exists():
    for i, (a, b) in TAKE5.items():
        CLIPS[f"vo{i:02d}"] = (HERE / "gen" / "vo" / "take5.mp3", a, b, "en", None)
else:
    print("gen/vo/take5.mp3 missing: the seven new narration lines are not cut (timeline.py uses stand-ins)")


def cut(name, src, a, b, tempo=1.0):
    out = OUT / f"{name}.wav"
    fades = "afade=t=in:d=0.04,areverse,afade=t=in:d=0.08,areverse"
    if tempo != 1.0:
        fades = f"atempo={tempo}," + fades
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
        tempo = TEMPO5 if src.name == "take5.mp3" else 1.0
        out = cut(name, src, a, b, tempo)
        durations[name] = round((b - a) / tempo, 2)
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
