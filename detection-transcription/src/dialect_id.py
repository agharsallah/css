"""Dialect ID from whisper-large-v3 encoder embeddings (no second model).

Speech-in already runs the whisper encoder for language ID. Its output, mean+std pooled over the
voiced frames, gives one 2560-d vector per clip. A softmax (logistic regression) classifier on
that vector gives the region tag and a calibrated confidence.

Why trained, not enrolled: with one speaker per region the classifier learns the speaker and the
microphone, not the dialect. Prototypes from the 10 CSS clips labelled 78 of 80 unseen Bernese
speakers as Innerschweiz, most of them with confidence > 0.7. So the classifier is trained on
many speakers per region and scored only on speakers it never saw (speaker-grouped
cross-validation).

Tags are the repo-wide locale codes from config/locales.yaml (gsw-BS, gsw-BE, gsw-VS, gsw-LU, ...);
manifests and file names may use any spelling that file knows (BS, basel, IS, innerschweiz, ...).

Speech-in uses the tag only if the classifier is VALIDATED: every region has at least
MIN_SPEAKERS speakers, and on held-out speakers the predictions above DIALECT_MIN_CONF are right
at least MIN_PRECISION of the time. Otherwise it answers gsw ("Swiss German, region unknown")
and use_for_voice stays off. The UI picker always wins.

Training data: a manifest from src/finetune/manifest.py (JSONL with audio, dialect, speaker),
e.g. STT4SG-350, which has 316 speakers over 7 regions:
  python src/finetune/manifest.py tsv --index <stt4sg>/train.tsv --audio-dir <stt4sg>/clips \\
      --audio-col path --text-col sentence --dialect-col dialect_region --speaker-col client_id \\
      --out work/dialect.jsonl

Usage:
  python src/dialect_id.py train work/dialect.jsonl [--per-speaker 40]   # -> models/dialect_classifier.npz
  python src/dialect_id.py check work/spc.jsonl                          # score the saved classifier on other data
  python src/dialect_id.py check data                                    # ... or on the CSS clips (named NN_<region>_*)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from css_config import locales
from css_config.locales import get, resolve

ROOT = Path(__file__).resolve().parent.parent
CLASSIFIER = ROOT / "models" / "dialect_classifier.npz"  # for the base model
CACHE = ROOT / "work" / "dialect_embeddings.npz"

UNKNOWN_DIALECT = locales.unknown_dialect()  # "gsw": Swiss German, region not known
DIALECT_MIN_CONF = 0.7  # archi-pt2 §4: dialect voice only if confidence > 0.7
MIN_SPEAKERS = 5        # per region, or the held-out score means nothing
MIN_PRECISION = 0.9     # held-out precision of the confident predictions
FOLDS = 5


def classifier_path() -> Path:
    """A classifier belongs to the encoder that made its inputs: a fine-tuned model keeps its own."""
    d = os.environ.get("STT_MODEL_DIR")
    if d:
        p = Path(d) if Path(d).is_absolute() else ROOT / d
        if p.is_dir():
            return p / "dialect_classifier.npz"
    return CLASSIFIER


def dialect_code(value: str | None) -> str | None:
    """Any spelling config/locales.yaml knows -> a Swiss German region code (gsw-BS, ...), else None."""
    code = resolve(value) if value else None
    return code if code and get(code).is_dialect and code != UNKNOWN_DIALECT else None


def tag_from_filename(path: Path) -> str | None:
    """NN_<region>_*.wav -> Swiss German locale code (gsw-BS, ...), None for other languages or no region."""
    parts = path.stem.split("_")
    return dialect_code(parts[1]) if len(parts) > 1 else None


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
    """Standardize -> linear softmax -> temperature-calibrated probabilities."""

    def __init__(self, tags: list[str], W: np.ndarray, b: np.ndarray, mu: np.ndarray, sigma: np.ndarray,
                 temperature: float = 1.0, metrics: dict | None = None):
        self.tags, self.W, self.b, self.mu, self.sigma = tags, W, b, mu, sigma
        self.temperature, self.metrics = temperature, metrics or {}

    @property
    def validated(self) -> bool:
        return bool(self.metrics.get("validated"))

    @classmethod
    def fit(cls, X: np.ndarray, y: list[str], l2: float = 1e-2, steps: int = 400, lr: float = 0.05,
            tags: list[str] | None = None) -> "DialectClassifier":
        tags = tags or sorted(set(y))
        idx = np.array([tags.index(t) for t in y])
        mu, sigma = X.mean(0), X.std(0) + 1e-6
        Z = ((X - mu) / sigma).astype(np.float32)
        n, d, k = Z.shape[0], Z.shape[1], len(tags)
        # Balanced classes: each region counts the same, however many clips it has.
        counts = np.bincount(idx, minlength=k).astype(np.float32)
        w_row = (n / (k * np.maximum(counts, 1)))[idx][:, None]
        Y = np.eye(k, dtype=np.float32)[idx]
        W, b = np.zeros((d, k), np.float32), np.zeros(k, np.float32)
        mW, vW, mb, vb = (np.zeros_like(W), np.zeros_like(W), np.zeros_like(b), np.zeros_like(b))
        for t in range(1, steps + 1):  # full-batch Adam
            P = _softmax(Z @ W + b)
            G = (P - Y) * w_row / n
            gW, gb = Z.T @ G + l2 * W, G.sum(0)
            for p, g, m, v in ((W, gW, mW, vW), (b, gb, mb, vb)):
                m *= 0.9
                m += 0.1 * g
                v *= 0.999
                v += 0.001 * g * g
                p -= lr * (m / (1 - 0.9 ** t)) / (np.sqrt(v / (1 - 0.999 ** t)) + 1e-8)
        return cls(tags, W, b, mu, sigma)

    def logits(self, X: np.ndarray) -> np.ndarray:
        return ((np.atleast_2d(X) - self.mu) / self.sigma) @ self.W + self.b

    def proba(self, X: np.ndarray) -> np.ndarray:
        return _softmax(self.logits(X) / self.temperature)

    def predict(self, embedding: np.ndarray) -> DialectGuess:
        p = self.proba(embedding)[0]
        best = int(p.argmax())
        return DialectGuess(self.tags[best], float(p[best]), {t: round(float(s), 4) for t, s in zip(self.tags, p)})

    def save(self, path: Path | None = None) -> Path:
        path = path or classifier_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, tags=np.array(self.tags), W=self.W, b=self.b, mu=self.mu, sigma=self.sigma,
                 temperature=np.float32(self.temperature), metrics=json.dumps(self.metrics))
        return path

    @classmethod
    def load(cls, path: Path | None = None) -> "DialectClassifier | None":
        path = path or classifier_path()
        if not path.exists():
            return None
        d = np.load(path)
        tags = [dialect_code(str(t)) for t in d["tags"]]
        if None in tags:
            raise ValueError(f"{path}: tags {list(d['tags'])} are not all dialects in config/locales.yaml")
        return cls(tags, d["W"], d["b"], d["mu"], d["sigma"],
                   float(d["temperature"]), json.loads(str(d["metrics"])))


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


def _fit_temperature(logits: np.ndarray, idx: np.ndarray) -> float:
    """The temperature that makes held-out confidences honest (lowest negative log-likelihood)."""
    grid = np.exp(np.linspace(np.log(0.25), np.log(20), 60))
    nll = [-np.log(_softmax(logits / T)[np.arange(len(idx)), idx] + 1e-12).mean() for T in grid]
    return float(grid[int(np.argmin(nll))])


# -- data -------------------------------------------------------------------------------------
def load_rows(source: str, per_speaker: int | None, seed: int = 0) -> list[dict]:
    """A manifest JSONL (audio, dialect, speaker), or a folder of NN_<region>_*.wav clips."""
    p = Path(source)
    if p.is_dir():
        rows = [{"audio": str(w), "dialect": tag_from_filename(w), "speaker": w.stem} for w in sorted(p.glob("*.wav"))]
        return [r for r in rows if r["dialect"]]
    rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [{**r, "dialect": dialect_code(r.get("dialect"))} for r in rows]
    rows = [r for r in rows if r["dialect"]]
    if per_speaker:  # many short clips per speaker add little: cap them, keep more speakers
        rng, by = random.Random(seed), defaultdict(list)
        for r in rows:
            by[r["speaker"]].append(r)
        rows = [r for rs in by.values() for r in rng.sample(rs, min(per_speaker, len(rs)))]
    return rows


def embed(rows: list[dict]) -> np.ndarray:
    """Encoder embeddings, cached in work/ so re-training is instant."""
    from speech_in import SpeechIn, load_audio

    cache: dict[str, np.ndarray] = {}
    key = str(classifier_path())  # embeddings depend on the encoder
    if CACHE.exists():
        c = np.load(CACHE, allow_pickle=False)
        if str(c["encoder"]) == key:
            cache = dict(zip([str(a) for a in c["audio"]], c["emb"]))
    todo = [r["audio"] for r in rows if r["audio"] not in cache]
    if todo:
        speech = SpeechIn(dialect_classifier=False)
        for i, a in enumerate(todo, 1):
            cache[a] = speech.analyze(load_audio(Path(a)))[2]
            if i % 200 == 0 or i == len(todo):
                print(f"  embedded {i}/{len(todo)}", flush=True)
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                np.savez(CACHE, encoder=key, audio=np.array(list(cache)), emb=np.stack(list(cache.values())))
    return np.stack([cache[r["audio"]] for r in rows])


def speaker_folds(rows: list[dict], k: int, seed: int = 0) -> list[int]:
    """Fold per clip; all clips of a speaker in the same fold, each region's speakers spread over folds."""
    rng = random.Random(seed)
    by_region = defaultdict(set)
    for r in rows:
        by_region[r["dialect"]].add(r["speaker"])
    fold_of = {}
    for region in sorted(by_region):
        spk = sorted(by_region[region])
        rng.shuffle(spk)
        for i, s in enumerate(spk):
            fold_of[s] = i % k
    return [fold_of[r["speaker"]] for r in rows]


def report(tags: list[str], idx: np.ndarray, P: np.ndarray, title: str) -> dict:
    pred, conf = P.argmax(1), P.max(1)
    confident = conf > DIALECT_MIN_CONF
    per_region = {t: float((pred[idx == i] == i).mean()) for i, t in enumerate(tags) if (idx == i).any()}
    m = {
        "clips": int(len(idx)),
        "accuracy": float((pred == idx).mean()),
        "balanced_accuracy": float(np.mean(list(per_region.values()))),
        "per_region_recall": per_region,
        "confident_share": float(confident.mean()),
        "confident_precision": float((pred[confident] == idx[confident]).mean()) if confident.any() else None,
    }
    print(f"\n{title}: {m['clips']} clips, accuracy {m['accuracy']:.1%}, balanced {m['balanced_accuracy']:.1%}")
    print(f"  confident (> {DIALECT_MIN_CONF}): {m['confident_share']:.1%} of clips, right "
          + (f"{m['confident_precision']:.1%}" if m["confident_precision"] is not None else "n/a") + " of those")
    print("  true \\ predicted " + " ".join(f"{t:>7s}" for t in tags) + "  recall")
    for i, t in enumerate(tags):
        if (idx == i).any():
            row = [int(((idx == i) & (pred == j)).sum()) for j in range(len(tags))]
            print(f"  {t:17s} " + " ".join(f"{n:7d}" for n in row) + f"  {per_region[t]:.0%}")
    return m


def train(args) -> None:
    rows = load_rows(args.manifest, args.per_speaker)
    speakers = {t: len({r["speaker"] for r in rows if r["dialect"] == t}) for t in sorted({r["dialect"] for r in rows})}
    print(f"{len(rows)} clips; speakers per region: {speakers}")
    if len(speakers) < 2:
        sys.exit("need at least two regions")
    X = embed(rows)
    tags = sorted(speakers)
    idx = np.array([tags.index(r["dialect"]) for r in rows])

    folds = np.array(speaker_folds(rows, FOLDS))
    held_logits = np.zeros((len(rows), len(tags)), np.float32)
    for f in range(FOLDS):
        tr, te = folds != f, folds == f
        if not te.any():
            continue
        clf = DialectClassifier.fit(X[tr], [rows[i]["dialect"] for i in np.where(tr)[0]], l2=args.l2, tags=tags)
        held_logits[te] = clf.logits(X[te])
    T = _fit_temperature(held_logits, idx)
    m = report(tags, idx, _softmax(held_logits / T), f"held-out speakers ({FOLDS}-fold, temperature {T:.2f})")

    few = {t: n for t, n in speakers.items() if n < MIN_SPEAKERS}
    ok_precision = m["confident_precision"] is not None and m["confident_precision"] >= MIN_PRECISION
    m.update(speakers=speakers, temperature=T, validated=bool(not few and ok_precision),
             source=str(args.manifest), per_speaker=args.per_speaker)
    final = DialectClassifier.fit(X, [r["dialect"] for r in rows], l2=args.l2, tags=tags)
    final.temperature, final.metrics = T, m
    path = final.save()
    print(f"\nwrote {path}")
    if m["validated"]:
        print(f"VALIDATED: Speech-in will report these regions ({', '.join(tags)}).")
    else:
        why = [f"regions with < {MIN_SPEAKERS} speakers: {few}"] if few else []
        if not ok_precision:
            why.append(f"confident predictions right < {MIN_PRECISION:.0%} on held-out speakers")
        print("NOT validated (" + "; ".join(why) + f"): Speech-in keeps answering {UNKNOWN_DIALECT}.")


def check(args) -> None:
    clf = DialectClassifier.load()
    if clf is None:
        sys.exit(f"no classifier at {classifier_path()}: run `train` first")
    rows = [r for r in load_rows(args.data, args.per_speaker) if r["dialect"] in clf.tags]
    if not rows:
        sys.exit(f"no clips with a region the classifier knows ({clf.tags})")
    P = clf.proba(embed(rows))
    report(clf.tags, np.array([clf.tags.index(r["dialect"]) for r in rows]), P, f"check on {args.data}")
    print(f"(classifier validated: {clf.validated})")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("train")
    p.add_argument("manifest")
    p.add_argument("--per-speaker", type=int, default=40, help="max clips per speaker (0 = all)")
    p.add_argument("--l2", type=float, default=1e-2)
    p = sub.add_parser("check")
    p.add_argument("data", help="manifest JSONL or a folder of NN_<region>_*.wav")
    p.add_argument("--per-speaker", type=int, default=0)
    args = ap.parse_args(argv)
    args.per_speaker = args.per_speaker or None
    sys.stdout.reconfigure(encoding="utf-8")
    {"train": train, "check": check}[args.cmd](args)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main(sys.argv[1:])
