"""Dialect ID from whisper-large-v3 encoder embeddings (no second model).

The Speech-in module already runs the whisper-large-v3 encoder for language ID. We reuse that
encoder output: mean+std pooled over the voiced frames gives one 2560-d vector per clip. A
nearest-prototype classifier (cosine similarity to the mean vector of each dialect's enrollment
clips) turns it into a dialect tag + confidence.

Enrollment clips are labelled by file name: NN_<region>_*.wav (e.g. data/01_basel_frage01.wav). The region
is any spelling config/locales.yaml knows (basel, bs, innerschweiz, ...); tags are the canonical locale codes
(gsw-BS, gsw-BE, gsw-VS, gsw-LU, ...). Only Swiss German dialects are enrolled; French / Italian come straight
from language ID.

CAVEAT: the bundled test set has one speaker per dialect, so on it this classifier mostly learns
the speaker. Enroll recordings from several speakers per region before trusting the tag; until
then, the UI dialect picker (DialectHint) is the reliable source and wins over the classifier.

Usage:
  python src/dialect_id.py fit [wav ...]   # build models/dialect_prototypes.npz (default: data/*.wav)
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from locales import LOCALES, resolve

ROOT = Path(__file__).resolve().parent.parent
PROTOTYPES = ROOT / "models" / "dialect_prototypes.npz"  # for the base model


def prototypes_path() -> Path:
    """Prototypes belong to the encoder that made them: a fine-tuned model keeps its own in its folder."""
    d = os.environ.get("STT_MODEL_DIR")
    if d:
        p = Path(d) if Path(d).is_absolute() else ROOT / d
        if p.is_dir():
            return p / "dialect_prototypes.npz"
    return PROTOTYPES

# Softmax temperature over cosine similarities; similarities between clips are ~0.0-0.3.
TEMPERATURE = 0.05


def tag_from_filename(path: Path) -> str | None:
    """NN_<region>_*.wav -> Swiss German locale code (gsw-BS, ...), None for other languages or no region."""
    parts = path.stem.split("_")
    code = resolve(parts[1]) if len(parts) > 1 else None
    return code if code and LOCALES[code].kind == "dialect" else None


def pool(encoder_frames: np.ndarray) -> np.ndarray:
    """(frames, dim) encoder output -> (2*dim,) utterance embedding."""
    x = encoder_frames.astype(np.float32)
    return np.concatenate([x.mean(0), x.std(0)])


@dataclass
class DialectGuess:
    tag: str
    confidence: float
    scores: dict[str, float]


class DialectClassifier:
    def __init__(self, tags: list[str], centroids: np.ndarray, mu: np.ndarray, sigma: np.ndarray):
        self.tags, self.centroids, self.mu, self.sigma = tags, centroids, mu, sigma

    @classmethod
    def fit(cls, embeddings: np.ndarray, tags: list[str]) -> "DialectClassifier":
        mu, sigma = embeddings.mean(0), embeddings.std(0) + 1e-6
        z = cls._unit((embeddings - mu) / sigma)
        uniq = sorted(set(tags))
        centroids = np.stack([cls._unit(z[[t == u for t in tags]].mean(0, keepdims=True))[0] for u in uniq])
        return cls(uniq, centroids, mu, sigma)

    @staticmethod
    def _unit(x: np.ndarray) -> np.ndarray:
        return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-9)

    def predict(self, embedding: np.ndarray) -> DialectGuess:
        z = self._unit(((embedding - self.mu) / self.sigma)[None])[0]
        sims = self.centroids @ z
        p = np.exp((sims - sims.max()) / TEMPERATURE)
        p /= p.sum()
        best = int(p.argmax())
        return DialectGuess(self.tags[best], float(p[best]), {t: round(float(s), 4) for t, s in zip(self.tags, p)})

    def save(self, path: Path | None = None) -> None:
        path = path or prototypes_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, tags=np.array(self.tags), centroids=self.centroids, mu=self.mu, sigma=self.sigma)

    @classmethod
    def load(cls, path: Path | None = None) -> "DialectClassifier | None":
        path = path or prototypes_path()
        if not path.exists():
            return None
        d = np.load(path)
        tags = [resolve(str(t)) for t in d["tags"]]  # files fitted before config/locales.yaml hold BS, IS, ...
        if None in tags:
            raise ValueError(f"{path}: tags {list(d['tags'])} not all in config/locales.yaml")
        return cls(tags, d["centroids"], d["mu"], d["sigma"])


def main(argv: list[str]) -> None:
    if not argv or argv[0] != "fit":
        sys.exit(__doc__)
    from speech_in import DATA, SpeechIn, load_audio

    wavs = [Path(p) for p in argv[1:]] or sorted(DATA.glob("*.wav"))
    wavs = [w for w in wavs if tag_from_filename(w)]
    if not wavs:
        sys.exit("no enrollment clips named NN_<region>_*.wav")
    speech = SpeechIn(dialect_classifier=False)
    embs, tags = [], []
    for wav in wavs:
        lang, _, emb = speech.analyze(load_audio(wav))
        if lang != "de":
            print(f"skip {wav.name}: language {lang}")
            continue
        embs.append(emb)
        tags.append(tag_from_filename(wav))
        print(f"{wav.name:30s} -> {tags[-1]}")
    clf = DialectClassifier.fit(np.stack(embs), tags)
    clf.save()
    print(f"wrote {prototypes_path()} ({len(tags)} clips, tags {clf.tags})")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main(sys.argv[1:])
