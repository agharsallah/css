"""How faithfully do the synthetic dialect voices speak the question texts the demo shows? Compares ElevenLabs
Scribe's raw transcript (it writes Swiss German as spoken) of each question clip with the clip's dialect text.
Low similarity = the voice mumbled, swallowed words or read it differently. No new transcription: uses the run
research/synthetic-dialects/runs/20261204T193936Z. Standard library only.

    python research/demo-audio-review/questions_check.py > research/demo-audio-review/questions.md
"""
import difflib
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "avatar"))
from server import load_cases  # noqa: E402

RUN = ROOT / "research/synthetic-dialects/runs/20261204T193936Z/raw/scribe.json"
heard = {k: v["text"] for k, v in json.loads(RUN.read_text(encoding="utf-8"))["clips"].items()}


def words(s):
    s = s.lower().replace("’", "'")
    s = re.sub(r"(\d)'(\d)", r"\1\2", s)
    return re.sub(r"[^\w\s]", " ", s).split()


rows = []
for c in load_cases():
    if c["dialect"] == "romandie":
        continue
    for g in ("f", "m"):
        clip = f"{c['dialect']}_{c['id']}_{g}"
        if clip not in heard:
            continue
        a, b = words(c["question"]), words(heard[clip])
        sim = difflib.SequenceMatcher(a=a, b=b, autojunk=False).ratio()
        rows.append((sim, clip, c["question"], heard[clip]))

rows.sort()
print("| Clip | Word match | Text shown | Scribe heard |\n|---|---:|---|---|")
for sim, clip, q, h in rows:
    print(f"| {clip} | {100 * sim:.0f}% | {q} | {h} |")
by = {}
for sim, clip, *_ in rows:
    d, g = clip.split("_")[0], clip.split("_")[-1]
    by.setdefault(d, []).append(sim)
    by.setdefault("voice " + g, []).append(sim)
print("\n| Group | Mean word match |\n|---|---:|")
for k, v in sorted(by.items()):
    print(f"| {k} | {100 * sum(v) / len(v):.0f}% |")
