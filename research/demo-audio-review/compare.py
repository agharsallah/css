"""Compare each answer's text with what Whisper heard (answers.json), after normalising what is written
differently but sounds the same (CHF / Franken, 1'200 / 1200, % / Prozent, punctuation, case). Prints, per clip,
the word error rate and every difference. Standard library only.

    python research/demo-audio-review/compare.py > research/demo-audio-review/differences.md
"""
import difflib
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).parent

SAME = {"chf": "franken", "francs": "franken", "fr": "franken", "%": "prozent", "pour": "pour", "cent": "cent"}


def norm(s: str, lang: str) -> list[str]:
    s = s.lower().replace("’", "'").replace("ß", "ss")
    s = re.sub(r"(\d)'(\d)", r"\1\2", s)            # 1'200 -> 1200
    s = re.sub(r"(\d)[ .](\d{3})\b", r"\1\2", s)     # 1 200 / 1.200 -> 1200
    s = s.replace("%", " prozent " if lang == "de" else " pour cent ")
    s = re.sub(r"[^\w\s]", " ", s)
    return [SAME.get(w, w) for w in s.split()]


rows = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
print("| Clip | Voice | WER | Differences (text → heard) |\n|---|---|---:|---|")
for r in rows:
    a, b = norm(r["text"], r["lang"]), norm(r["heard"], r["lang"])
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    diffs, errors = [], 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        errors += max(i2 - i1, j2 - j1)
        diffs.append(f"{' '.join(a[i1:i2]) or '∅'} → {' '.join(b[j1:j2]) or '∅'}")
    print(f"| {r['id']} | {r['voice']} | {100 * errors / max(1, len(a)):.0f}% | {'; '.join(diffs) or '—'} |")
