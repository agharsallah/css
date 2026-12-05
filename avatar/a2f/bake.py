"""Add an Audio2Face mouth animation to cached answers (avatar/cache/*.json), in place.

    uv run python bake.py              # every cached answer that has none yet
    uv run python bake.py FILE ...     # these files (server.py calls this for each new answer)
    uv run python bake.py --force      # redo all

Each file gets "a2f": {"fps": 30, "names": [...], "frames": [[...], ...]}: per frame the weights of the mouth
and jaw face shapes (ARKit names, as on the avatars). Eyes, brows and the smile are left out: TalkingHead
drives those (blinking, gaze, moods).
"""

import base64
import json
import sys
import time
from pathlib import Path

import numpy as np

from a2f import Audio2Face

CACHE = Path(__file__).resolve().parent.parent / "cache"


# Rocketbox's lip-roll shapes tear the lip texture when strong (pink patch above the lip): use half.
GAIN = {"mouthRollUpper": 0.5, "mouthRollLower": 0.5}
# mouthShrugLower and mouthClose both push the upper lip up; together above ~0.7 they fold it and show the same
# tear. Their sum is capped (both scaled down alike), which only touches ~1.5% of frames.
CAP = (("mouthShrugLower", "mouthClose"), 0.5)


def keep(name):
    return (name.startswith("jaw") or name.startswith("mouth") or name == "cheekPuff") and "Smile" not in name


def bake(a2f, path):
    data = json.loads(path.read_text(encoding="utf-8"))
    pcm = np.frombuffer(base64.b64decode(data["audio"]), dtype="<i2").astype(np.float32) / 32768
    names, w, fps = a2f.animate(pcm, data["sampleRate"])
    cols = [i for i, n in enumerate(names) if keep(n)]
    gain = np.array([GAIN.get(names[i], 1.0) for i in cols])
    out = w[:, cols] * gain
    kept = [names[i] for i in cols]
    pair, limit = CAP
    idx = [kept.index(n) for n in pair if n in kept]
    total = out[:, idx].sum(axis=1, keepdims=True)
    out[:, idx] *= np.minimum(1.0, limit / np.maximum(total, 1e-6))
    data["a2f"] = {"fps": fps, "names": kept, "frames": np.round(out, 3).tolist()}
    path.write_text(json.dumps(data), encoding="utf-8")
    return len(w)


def main():
    args = [a for a in sys.argv[1:] if a != "--force"]
    force = "--force" in sys.argv
    files = [Path(a) for a in args] or sorted(CACHE.glob("*.json"))
    todo = [f for f in files if force or args or '"a2f"' not in f.read_text(encoding="utf-8")]
    if not todo:
        print("nothing to do")
        return
    a2f = Audio2Face()
    for f in todo:
        t = time.time()
        n = bake(a2f, f)
        print(f"{f.name}: {n} frames in {time.time() - t:.1f} s", flush=True)


if __name__ == "__main__":
    main()
