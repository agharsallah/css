"""One source of truth for the film's timing (v2, SCRIPT-v2.md).

Lays the audio clips on a time line (narration, customer recordings, bot answers, effects) and writes
film/timeline.js for the picture (film/scenes.js reads it) and cut/cues.json for the sound mix (mix.py).
Also writes the loudness envelope of the spoken clips that exist in cut/, which drives the on-screen waveforms.

Until the v2 narration is generated and cut, the new lines use STAND-IN durations (printed as a warning).

Run from demo-video/work:  python3 timeline.py
"""
import array
import json
import math
import wave
from pathlib import Path

HERE = Path(__file__).parent
CUT = HERE / "cut"
raw = json.loads((CUT / "durations.json").read_text()) if (CUT / "durations.json").exists() else {}

# Stand-in durations of the narration, used only when cut/durations.json has no v2 value for a line.
STAND_IN = {"vo01": 12.4, "vo02": 8.8, "vo03": 7.84, "vo05": 2.44, "vo06": 7.2, "vo07": 1.55, "vo08": 6.8,
            "vo09": 9.6, "vo10": 15.2, "vo11": 9.6, "vo12": 6.59}
# A v1 cut (13 narration lines, `vo13` present) holds other texts under vo01, vo02, vo06, vo08..vo12:
# ignore those and keep only the lines v2 reuses unchanged (vo03, vo05, vo07; v2's vo12 is v1's vo13).
if "vo13" in raw:
    v1 = raw
    raw = {k: v for k, v in v1.items() if not k.startswith("vo")}
    raw.update({k: v1[k] for k in ("vo03", "vo05", "vo07") if k in v1})
    if "vo13" in v1:
        raw["vo12"] = v1["vo13"]
stand_ins = sorted(k for k in STAND_IN if k not in raw)
dur = {**STAND_IN, **raw}

cues = {}   # clip name -> start time (s)
marks = {}  # named moments for the picture


def place(name, at):
    cues[name] = round(at, 2)
    return at + dur[name]


# ---- hook ----
t = place("vo01", 0.4)
v = cues["vo01"]
# Seconds into the opening line where each thing is said (re-tune once the real line is cut).
# From the word timings of take 5 (gen/vo/take5_words.json), divided by the tempo of cut_audio.py.
_k = 1.12
marks["pages"] = v + 4.3 / _k       # "Buried in thousands of pages"
marks["h_student"] = v + 6.9 / _k
marks["h_father"] = v + 8.35 / _k
marks["h_grand"] = v + 9.4 / _k
marks["h_sign"] = v + 11.15 / _k
marks["h_all"] = v + 12.3 / _k
marks["h_ask"] = v + 14.45 / _k
marks["callers"] = t + 0.2
# ---- a real caller ----
t = place("cust_basel_a", t + 0.3)
t = place("cust_basel_b", t + 0.2)
# ---- heard ----
marks["heard"] = t + 0.1
t = place("vo02", t + 0.3)
# ---- understood ----
marks["understood"] = t + 0.1
t = place("vo03", t + 0.25)
# ---- the answer ----
marks["bot_basel"] = t + 0.1
t = place("bot_basel", t + 0.25)
marks["land370"] = cues["bot_basel"] + 1.38
marks["land630"] = cues["bot_basel"] + 4.72
marks["source"] = marks["land630"] + 0.9
# ---- supported ----
marks["supported"] = t + 0.1
t = place("cust_wallis", t + 0.35)
t = place("vo05", t + 0.15)
t = place("bot_wallis", t + 0.15)
# ---- personal data ----
marks["mask"] = t + 0.05
t = place("vo06", t + 0.25)
# ---- emergency ----
marks["chest"] = t + 0.05
t = place("vo07", t + 0.25)
marks["red"] = t + 0.1
t = place("bot_emergency", t + 0.25)
marks["big144"] = cues["bot_emergency"] + 2.40
# ---- guardrails ----
marks["guard"] = t + 0.1
t = place("vo08", t + 0.3)
marks["guard_dash"] = marks["guard"] + 3.5
# ---- only official sources ----
marks["sources"] = t + 0.05
t = place("vo09", t + 0.25)
marks["pipeline"] = marks["sources"] + 3.0
# ---- the whole chain: one box per step named, evenly across the line ----
marks["chain"] = t + 0.05
t = place("vo10", t + 0.25)
b0, b1 = cues["vo10"] + 0.3, cues["vo10"] + dur["vo10"] - 1.5
for i in range(12):
    marks[f"chain_box_{i + 1:02d}"] = b0 + (b1 - b0) * i / 11
marks["avatar"] = marks["chain_box_12"] - 0.5
# ---- sign ----
marks["sign"] = t + 0.05
t = place("vo11", t + 0.25)
# ---- close ----
marks["close"] = t + 0.1
t = place("vo12", t + 0.3)
# The quote comes in under the last words of the closing line, so the film stays under two minutes.
marks["endcard"] = t - 0.6
marks["three"] = marks["endcard"] + 1.7
marks["end"] = marks["three"] + 1.4

effects = [("impact", marks["land370"] - 0.05, 0.9), ("impact", marks["red"], 0.8),
           ("impact", marks["chain_box_12"], 0.7)]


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
    peak = max(out) if out else 1
    return [round(min(1.0, (v / (peak or 1)) ** 0.6), 3) for v in out]


SPOKEN = ("cust_basel_a", "cust_basel_b", "cust_wallis", "bot_basel", "bot_wallis", "bot_emergency")
env = {n: envelope(n) for n in SPOKEN if (CUT / f"{n}.wav").exists()}

data = {"cues": cues, "dur": dur, "marks": {k: round(v, 2) for k, v in marks.items()}, "env": env, "envStep": 0.04}
(HERE / "film" / "timeline.js").write_text("window.T = " + json.dumps(data) + ";\n")
(CUT / "cues.json").write_text(json.dumps({"cues": cues, "effects": effects, "end": round(marks["end"], 2)}, indent=1))

for k, val in sorted(data["marks"].items(), key=lambda kv: kv[1]):
    print(f"{val:7.2f}  {k}")
print("total", round(marks["end"], 2), "s")
if stand_ins:
    print("WARNING: stand-in durations (no v2 cut yet):", ", ".join(f"{k}={STAND_IN[k]}" for k in stand_ins))
missing = [n for n in SPOKEN if n not in env]
if missing:
    print("WARNING: no waveform (clip missing in cut/):", ", ".join(missing))
if marks["end"] > 119.5:
    print("WARNING: total over 119.5 s")
