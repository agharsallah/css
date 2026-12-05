"""Sanity checks for a2f.py on one cached answer: speed, silence, and how jawOpen follows the voice."""

import base64
import json
import sys
import time
from pathlib import Path

import numpy as np

from a2f import Audio2Face, FPS

cache = Path(__file__).parent.parent / "cache"
path = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted(cache.glob("*.json"))[0]
data = json.loads(path.read_text(encoding="utf-8"))
pcm = np.frombuffer(base64.b64decode(data["audio"]), dtype="<i2").astype(np.float32) / 32768
rate = data["sampleRate"]

a2f = Audio2Face()
mean, _ = a2f.pca
z = np.load(a2f.dir / "bs_skin.npz")
print(f"PCA mean |max| {np.abs(mean).max():.3f}   neutral face |max| {np.abs(z['neutral']).max():.1f}")

t = time.time()
names, w, fps = a2f.animate(pcm, rate)
print(f"{path.name}: {len(pcm) / rate:.1f} s audio -> {len(w)} frames in {time.time() - t:.1f} s")

# loudness per frame
hop = rate / FPS
loud = np.array([np.sqrt(np.mean(pcm[min(int(i * hop), len(pcm) - 10):][:int(hop)] ** 2) + 1e-12) for i in range(len(w))])
jaw = w[:, names.index("jawOpen")]
silent = loud < 0.01
print(f"silent frames {silent.mean():.0%}: jawOpen mean {jaw[silent].mean():.3f}  | voiced: {jaw[~silent].mean():.3f}")
for lag in (-6, -3, 0, 3, 6):
    a, b = (jaw[lag:], loud[:len(loud) - lag]) if lag >= 0 else (jaw[:lag], loud[-lag:])
    print(f"  corr(jawOpen, loudness) at lag {lag * 1000 // FPS:+5d} ms: {np.corrcoef(a, b)[0, 1]:.2f}")
top = np.argsort(-w.mean(0))[:12]
print("busiest shapes:", ", ".join(f"{names[i]} {w[:, i].mean():.2f}/{w[:, i].max():.2f}" for i in top))
