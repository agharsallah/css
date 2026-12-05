"""One source of truth for the film's timing.

Lays the audio clips on a time line (narration, customer recordings, bot answers, effects) and writes
film/timeline.js for the picture (film/scenes.js reads it) and cut/cues.json for the sound mix (mix.py).
Also writes the loudness envelope of the spoken clips, which drives the on-screen waveforms.

Run from demo-video/work:  python3 timeline.py
"""
import array
import json
import math
import wave
from pathlib import Path

HERE = Path(__file__).parent
CUT = HERE / "cut"
dur = json.loads((CUT / "durations.json").read_text())

cues = {}   # clip name -> start time (s)
marks = {}  # named moments for the picture


def place(name, at):
    cues[name] = round(at, 2)
    return at + dur[name]


t = place("vo01", 0.4)                    # hook
# The three people named in the hook: seconds into the opening line where each is named.
marks["h_student"] = cues["vo01"] + 6.3
marks["h_father"] = cues["vo01"] + 7.42
marks["h_grand"] = cues["vo01"] + 8.7
marks["h_sign"] = cues["vo01"] + 9.95
marks["h_all"] = cues["vo01"] + 11.6
marks["h_ask"] = cues["vo01"] + 13.45
marks["callers"] = t + 0.3
t = place("cust_basel_a", t + 0.4)
t = place("cust_basel_b", t + 0.3)
marks["heard"] = t + 0.3
t = place("vo02", t + 0.5)
marks["understood"] = t + 0.4
t = place("vo03", t + 0.5)
marks["bot_basel"] = t + 0.35
t = place("bot_basel", t + 0.35)
marks["land370"] = cues["bot_basel"] + 1.38
marks["land630"] = cues["bot_basel"] + 4.72
marks["source"] = marks["land630"] + 0.9
t += 0.7
marks["supported"] = t
t = place("vo04", t + 0.3)
t = place("cust_wallis", t + 0.2)
t = place("vo05", t + 0.25)
t = place("bot_wallis", t + 0.25)
marks["mask"] = t + 0.3
t = place("vo06", t + 0.45)
marks["chest"] = t + 0.3
t = place("vo07", t + 0.5)
marks["red"] = t + 0.25
t = place("bot_emergency", t + 0.35)
marks["big144"] = cues["bot_emergency"] + 2.40
marks["zero"] = t + 0.4
place("vo08", marks["zero"] + 0.2)
t = marks["zero"] + 3.5
marks["proof"] = t
t = place("vo09", t + 0.2)
marks["chart"] = t + 0.2
t = place("vo10", t + 0.4)
marks["stamp"] = t - 0.15
t += 0.75
marks["blocks"] = t
t = place("vo11", t + 0.2)
marks["sign"] = t + 0.2
t = place("vo12", t + 0.35)
marks["close"] = t + 0.25
t = place("vo13", marks["close"] + 0.6)
marks["endcard"] = t + 0.7
marks["three"] = marks["endcard"] + 2.3
marks["end"] = marks["three"] + 2.0

effects = [("impact", marks["land370"] - 0.05, 0.9), ("impact", marks["red"], 0.8), ("impact", marks["stamp"], 0.7)]


def envelope(name, step=0.04):
    """Loudness (0..1) of a clip every `step` seconds."""
    with wave.open(str(CUT / f"{name}.wav")) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        a = array.array("h")
        a.frombytes(w.readframes(w.getnframes()))
    n = int(sr * step) * ch
    out = []
    for i in range(0, len(a) - n, n):
        chunk = a[i:i + n:8]
        out.append(math.sqrt(sum(v * v for v in chunk) / len(chunk)))
    peak = max(out) or 1
    return [round(min(1.0, (v / peak) ** 0.6), 3) for v in out]


env = {n: envelope(n) for n in ("cust_basel_a", "cust_basel_b", "cust_wallis", "bot_basel", "bot_wallis", "bot_emergency")}

data = {"cues": cues, "dur": dur, "marks": {k: round(v, 2) for k, v in marks.items()}, "env": env, "envStep": 0.04}
(HERE / "film" / "timeline.js").write_text("window.T = " + json.dumps(data) + ";\n")
(CUT / "cues.json").write_text(json.dumps({"cues": cues, "effects": effects, "end": round(marks["end"], 2)}, indent=1))

for k, v in sorted(data["marks"].items(), key=lambda kv: kv[1]):
    print(f"{v:7.2f}  {k}")
print("total", round(marks["end"], 2), "s")
