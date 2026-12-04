"""Nearest recorded samples by dynamic time warping (DTW). Works from ~3-5 samples per sign, trains instantly.

A segment is resampled to a fixed length and compared frame by frame with every sample of the same kind; DTW
lets one be a little faster or slower than the other. Each sign scores the mean distance of its k closest samples
(k=1 by default: a sign's regional variants look different, so only the closest one should count).
Confidence is a softmax over how much farther each other gloss is than the best one, so it says "clearly this
one" vs "could be either".

Good enough for a few hundred signs and a handful of signers. Past that, train a neural model (a GRU or
transformer over the same features) as another recognizer.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

import numpy as np

from ..features import FEATURE_SIZE, LEFT_HAND, RIGHT_HAND, resample
from ..models import Candidate
from .base import Example, Prediction, Recognizer

# Per-feature weights: hand presence flags count more (a one-hand sign is not a two-hand sign).
WEIGHTS = np.ones(FEATURE_SIZE)
WEIGHTS[RIGHT_HAND.start] = WEIGHTS[LEFT_HAND.start] = 3.0

PREFILTER = 40  # DTW only against this many nearest samples by plain distance


def dtw(a: np.ndarray, b: np.ndarray, band: int) -> float:
    """DTW distance of two (L, d) sequences with a Sakoe-Chiba band, normalised per step."""
    n, m = len(a), len(b)
    cost = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(-1))
    acc = np.full((n + 1, m + 1), np.inf)
    acc[0, 0] = 0.0
    for i in range(1, n + 1):
        lo, hi = max(1, i - band), min(m, i + band)
        for j in range(lo, hi + 1):
            acc[i, j] = cost[i - 1, j - 1] + min(acc[i - 1, j], acc[i, j - 1], acc[i - 1, j - 1])
    return float(acc[n, m] / (n + m))


class DtwKnn(Recognizer):
    name = "dtw_knn"

    def __init__(self, cfg):
        super().__init__(cfg)
        self._glosses: list[str] = []
        self._templates = np.zeros((0, cfg.resample_frames, FEATURE_SIZE))

    def _prepare(self, features: np.ndarray) -> np.ndarray:
        return resample(features, self.cfg.resample_frames) * WEIGHTS

    def fit(self, examples: Iterable[Example]) -> None:
        examples = [e for e in examples if len(e.features)]
        self._glosses = [e.gloss for e in examples]
        self._templates = (np.stack([self._prepare(e.features) for e in examples]) if examples
                           else np.zeros((0, self.cfg.resample_frames, FEATURE_SIZE)))

    @property
    def glosses(self) -> set[str]:
        return set(self._glosses)

    def predict(self, features: np.ndarray, allowed: set[str] | None = None) -> Prediction:
        idx = [i for i, g in enumerate(self._glosses) if allowed is None or g in allowed]
        if not idx or not len(features):
            return Prediction(candidates=[])
        query = self._prepare(features)
        L = self.cfg.resample_frames
        flat = np.sqrt(((self._templates[idx] - query) ** 2).sum(-1)).mean(-1)
        nearest = [idx[i] for i in np.argsort(flat)[:PREFILTER]]
        band = max(1, int(round(self.cfg.band * L)))
        dists = sorted((dtw(query, self._templates[i], band), self._glosses[i]) for i in nearest)

        # each gloss scores the mean of its (up to k) closest samples among the k*glosses nearest
        per_gloss: dict[str, list[float]] = defaultdict(list)
        for d, g in dists:
            if len(per_gloss[g]) < self.cfg.k:
                per_gloss[g].append(d)
        scores = {g: float(np.mean(ds)) for g, ds in per_gloss.items()}
        best = min(scores.values())
        ratio = np.array([best / max(s, 1e-9) for s in scores.values()])  # 1 for the best, <1 for the others
        logits = (ratio - 1.0) / max(self.cfg.temperature, 1e-6)
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        ranked = sorted(zip(scores, probs, strict=True), key=lambda x: -x[1])
        return Prediction(
            candidates=[Candidate(gloss=g, confidence=round(float(p), 4)) for g, p in ranked],
            distance=round(best, 4),
        )

    def info(self) -> dict:
        return {**super().info(), "samples": len(self._glosses), "resample_frames": self.cfg.resample_frames}
