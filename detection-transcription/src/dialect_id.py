"""Dialect ID: a pooled whisper encoder embedding -> a softmax (logistic regression) head -> region + confidence.

Two encoders feed the same kind of head, each with its own trained file:
  whisper-large-v3   Speech-in's own encoder (STT_BACKEND scribe / whisper / nemotron: a GPU box). Language ID
                     already runs it; its output, mean+std pooled over the voiced frames, is one 2560-d vector.
                     Head: models/dialect_classifier.npz (or the fine-tuned model's folder, STT_MODEL_DIR).
  whisper-small      the laptop encoder (STT_BACKEND=scribe-only, dialect_encoder.py): CPU, ~64 ms per 5 s clip,
                     1536-d. Head: models/dialect_classifier_whisper-small.npz plus its training card (.md).
                     No head file = no classifier: Speech-in answers gsw (region unknown) and the picker decides.

Why trained, not enrolled: with one speaker per region the classifier learns the speaker and the
microphone, not the dialect. Prototypes from the 10 CSS clips labelled 78 of 80 unseen Bernese
speakers as Innerschweiz, most of them with confidence > 0.7. So the classifier is trained on
many speakers per region and scored only on speakers it never saw (speaker-grouped
cross-validation). SwissDial (one speaker per dialect) cannot pass the gate below.

Tags are the repo-wide locale codes from config/locales.yaml (gsw-BS, gsw-BE, gsw-VS, gsw-LU, ...);
manifests and file names may use any spelling that file knows (BS, basel, IS, innerschweiz, ...).

The validation gate (thresholds fixed; only a person changes them). Speech-in reports a region only if
  1. the classifier is VALIDATED: every region has at least MIN_SPEAKERS speakers, and on held-out speakers
     the predictions above DIALECT_MIN_CONF are right at least MIN_PRECISION of the time (all regions together);
  2. the region itself passed: at least MIN_SPEAKERS speakers, at least MIN_CONFIDENT confident held-out
     predictions of that region, and at least MIN_PRECISION of them right (`validated_regions` in the head);
  3. this clip's confidence is above DIALECT_MIN_CONF.
Otherwise it answers gsw ("Swiss German, region unknown") and use_for_voice stays off. The UI picker always wins.
Confidences are temperature-calibrated on held-out speakers; the reported scores use a temperature fitted on the
other folds (cross-fitted), so the calibration numbers are not scored on the data they were fitted on.

Training data: a manifest from src/finetune/manifest.py (JSONL with audio, dialect, speaker),
e.g. STT4SG-350, which has 316 speakers over 7 regions:
  python src/finetune/manifest.py tsv --index <stt4sg>/train.tsv --audio-dir <stt4sg>/clips \\
      --audio-col path --text-col sentence --dialect-col dialect_region --speaker-col client_id \\
      --out work/dialect.jsonl

Usage:
  python src/dialect_id.py train work/dialect.jsonl --encoder whisper-small [--per-speaker 40]  # laptop head + card
  python src/dialect_id.py train work/dialect.jsonl [--per-speaker 40]   # whisper-large-v3 head (GPU box)
  python src/dialect_id.py check data --encoder whisper-small            # the CSS clips (named NN_<region>_*)
  python src/dialect_id.py check ../research/synthetic-dialects/audio/evals50 --encoder whisper-small  # synthetic
  python src/dialect_id.py bench --encoder whisper-small                 # ms per 5 s clip on this CPU
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from css_config import locales  # noqa: E402
from css_config.locales import get, resolve  # noqa: E402
from dialect_encoder import DEFAULT_ENCODER, ENCODERS, WINDOW_S, pool  # noqa: E402,F401  (pool: speech_in uses it)

ROOT = Path(__file__).resolve().parent.parent
CLASSIFIER = ROOT / "models" / "dialect_classifier.npz"  # for the base model
WORK = ROOT / "work"
LARGE_V3 = "whisper-large-v3"  # Speech-in's own encoder (GPU box)

UNKNOWN_DIALECT = locales.unknown_dialect()  # "gsw": Swiss German, region not known
DIALECT_MIN_CONF = 0.7  # archi-pt2 §4: dialect voice only if confidence > 0.7
MIN_SPEAKERS = 5        # per region, or the held-out score means nothing
MIN_PRECISION = 0.9     # held-out precision of the confident predictions
MIN_CONFIDENT = 20      # a region's precision on fewer confident predictions is reported, not trusted (E2E_PLAN)
FOLDS = 5


def classifier_path() -> Path:
    """A classifier belongs to the encoder that made its inputs: a fine-tuned model keeps its own."""
    d = os.environ.get("STT_MODEL_DIR")
    if d:
        p = Path(d) if Path(d).is_absolute() else ROOT / d
        if p.is_dir():
            return p / "dialect_classifier.npz"
    return CLASSIFIER


def head_path(encoder: str = LARGE_V3) -> Path:
    """The head trained on `encoder`'s embeddings. DIALECT_HEAD overrides the laptop head's path."""
    if encoder == LARGE_V3:
        return classifier_path()
    if os.environ.get("DIALECT_HEAD"):
        return Path(os.environ["DIALECT_HEAD"])
    return ROOT / "models" / f"dialect_classifier_{encoder}.npz"


def dialect_code(value: str | None) -> str | None:
    """Any spelling config/locales.yaml knows -> a Swiss German region code (gsw-BS, ...), else None."""
    code = resolve(value) if value else None
    return code if code and get(code).is_dialect and code != UNKNOWN_DIALECT else None


def tag_from_filename(path: Path) -> str | None:
    """NN_<region>_*.wav -> Swiss German locale code (gsw-BS, ...), None for other languages or no region."""
    parts = path.stem.split("_")
    return dialect_code(parts[1]) if len(parts) > 1 else None


def tag_from_any_filename(path: Path) -> str | None:
    """NN_<region>_*.wav (CSS clips) or <region>_<case>_<voice>.wav (research/synthetic-dialects)."""
    return tag_from_filename(path) or dialect_code(path.stem.split("_")[0])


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

    @property
    def encoder(self) -> str:
        return str(self.metrics.get("encoder") or LARGE_V3)

    @property
    def validated_regions(self) -> list[str]:
        """Regions Speech-in may report: the classifier passed the gate, and so did the region. A head trained before
        per-region checks existed has no list: all its regions count when it is validated."""
        if not self.validated:
            return []
        regions = self.metrics.get("validated_regions")
        return list(self.tags) if regions is None else [t for t in self.tags if t in regions]

    def usable(self, guess: DialectGuess) -> bool:
        """Speech-in reports this guess: a gate-validated region, confidence above DIALECT_MIN_CONF."""
        return guess.tag in self.validated_regions and guess.confidence > DIALECT_MIN_CONF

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
        path = path or head_path(self.encoder)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, tags=np.array(self.tags), W=self.W.astype(np.float32), b=self.b.astype(np.float32),
                 mu=self.mu.astype(np.float32), sigma=self.sigma.astype(np.float32),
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


def calibration(P: np.ndarray, idx: np.ndarray, bins: int = 10) -> dict:
    """Expected calibration error and a reliability table: per confidence bin, how often the top guess is right."""
    conf, right = P.max(1), (P.argmax(1) == idx)
    edges = np.linspace(0, 1, bins + 1)
    table, ece = [], 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        sel = (conf > lo) & (conf <= hi)
        if sel.any():
            gap = abs(float(conf[sel].mean()) - float(right[sel].mean()))
            ece += gap * sel.mean()
            table.append({"bin": f"{lo:.1f}-{hi:.1f}", "clips": int(sel.sum()),
                          "mean_confidence": round(float(conf[sel].mean()), 3),
                          "accuracy": round(float(right[sel].mean()), 3)})
    return {"ece": round(float(ece), 4), "reliability": table}


# -- data -------------------------------------------------------------------------------------
def load_rows(source: str, per_speaker: int | None, seed: int = 0) -> list[dict]:
    """A manifest JSONL (audio, dialect, speaker), or a folder of NN_<region>_*.wav / <region>_<case>_<voice>.wav."""
    p = Path(source)
    if p.is_dir():
        rows = []
        for w in sorted(p.glob("*.wav")):
            # speaker: the CSS clips are one recording each; synthetic clips: their ElevenLabs voice (m/f) per region
            tag = tag_from_any_filename(w)
            spk = w.stem if tag_from_filename(w) else f"{tag}-{w.stem.rsplit('_', 1)[-1]}"
            rows.append({"audio": str(w), "dialect": tag, "speaker": spk})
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


def _cache_file(encoder: str) -> Path:
    return WORK / ("dialect_embeddings.npz" if encoder == LARGE_V3 else f"dialect_embeddings_{encoder}.npz")


def embed(rows: list[dict], encoder: str = LARGE_V3) -> np.ndarray:
    """Encoder embeddings, cached in work/ (git-ignored) so re-training is instant."""
    from speech_in import load_audio

    cache: dict[str, np.ndarray] = {}
    key = str(classifier_path()) if encoder == LARGE_V3 else f"{encoder}:{ENCODERS[encoder]}:window={WINDOW_S}"
    cache_file = _cache_file(encoder)
    if cache_file.exists():
        c = np.load(cache_file, allow_pickle=False)
        if str(c["encoder"]) == key:
            cache = dict(zip([str(a) for a in c["audio"]], c["emb"]))
    todo = [r["audio"] for r in rows if r["audio"] not in cache]
    if todo:
        if encoder == LARGE_V3:
            from speech_in import SpeechIn

            speech = SpeechIn(dialect_classifier=False)
            fn = lambda audio: speech.analyze(audio)[2]  # noqa: E731
        else:
            from dialect_encoder import WhisperEncoder

            fn = WhisperEncoder(encoder).embed
        for i, a in enumerate(todo, 1):
            cache[a] = fn(load_audio(Path(a)))
            if i % 200 == 0 or i == len(todo):
                print(f"  embedded {i}/{len(todo)}", flush=True)
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                np.savez(cache_file, encoder=key, audio=np.array(list(cache)), emb=np.stack(list(cache.values())))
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


def report(tags: list[str], idx: np.ndarray, P: np.ndarray, title: str, echo=print) -> dict:
    """Accuracy, per-region precision/recall (all and confident), confusion matrix, calibration. Printed and returned."""
    pred, conf = P.argmax(1), P.max(1)
    confident = conf > DIALECT_MIN_CONF
    present = [i for i, _ in enumerate(tags) if (idx == i).any()]
    per_region, regions = {}, {}
    for i in present:
        t = tags[i]
        per_region[t] = float((pred[idx == i] == i).mean())
        said, said_conf = pred == i, (pred == i) & confident
        regions[t] = {
            "clips": int((idx == i).sum()),
            "recall": round(per_region[t], 4),
            "precision": round(float((idx[said] == i).mean()), 4) if said.any() else None,
            "confident": int(said_conf.sum()),
            "confident_precision": round(float((idx[said_conf] == i).mean()), 4) if said_conf.any() else None,
            "confident_recall": round(float(((pred == i) & confident)[idx == i].mean()), 4),
        }
    confusion = [[int(((idx == i) & (pred == j)).sum()) for j in range(len(tags))] for i in range(len(tags))]
    m = {
        "clips": int(len(idx)),
        "accuracy": float((pred == idx).mean()),
        "balanced_accuracy": float(np.mean(list(per_region.values()))) if per_region else None,
        "per_region_recall": per_region,
        "regions": regions,
        "confusion": {"tags": tags, "rows": confusion},
        "confident_share": float(confident.mean()),
        "confident_precision": float((pred[confident] == idx[confident]).mean()) if confident.any() else None,
        "calibration": calibration(P, idx),
    }
    echo(f"\n{title}: {m['clips']} clips, accuracy {m['accuracy']:.1%}, balanced {m['balanced_accuracy']:.1%}")
    echo(f"  confident (> {DIALECT_MIN_CONF}): {m['confident_share']:.1%} of clips, right "
         + (f"{m['confident_precision']:.1%}" if m["confident_precision"] is not None else "n/a") + " of those"
         + f"; calibration error (ECE) {m['calibration']['ece']:.3f}")
    echo("  true \\ predicted " + " ".join(f"{t:>7s}" for t in tags) + "  recall  precision  confident(prec)")
    for i in present:
        t, r = tags[i], regions[tags[i]]
        prec = f"{r['precision']:.0%}" if r["precision"] is not None else "n/a"
        cprec = f"{r['confident_precision']:.0%}" if r["confident_precision"] is not None else "n/a"
        echo(f"  {t:17s} " + " ".join(f"{n:7d}" for n in confusion[i])
             + f"  {r['recall']:6.0%}  {prec:>9s}  {r['confident']:5d} ({cprec})")
    return m


def region_gate(tags: list[str], speakers: dict[str, int], m: dict) -> dict[str, list[str]]:
    """Per region: which gate conditions failed (empty list = the region passed)."""
    out = {}
    for t in tags:
        r, why = m["regions"].get(t, {}), []
        if speakers.get(t, 0) < MIN_SPEAKERS:
            why.append(f"{speakers.get(t, 0)} speakers < {MIN_SPEAKERS}")
        if r.get("confident", 0) < MIN_CONFIDENT:
            why.append(f"{r.get('confident', 0)} confident held-out predictions < {MIN_CONFIDENT}")
        elif (r.get("confident_precision") or 0) < MIN_PRECISION:
            why.append(f"confident precision {r.get('confident_precision', 0):.1%} < {MIN_PRECISION:.0%}")
        out[t] = why
    return out


def cross_validate(X: np.ndarray, rows: list[dict], tags: list[str], l2: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Held-out logits per clip (speaker-grouped folds), the cross-fitted probabilities (each fold's temperature
    fitted on the other folds), and the temperature fitted on all held-out logits (saved with the head)."""
    idx = np.array([tags.index(r["dialect"]) for r in rows])
    folds = np.array(speaker_folds(rows, FOLDS))
    held = np.zeros((len(rows), len(tags)), np.float32)
    for f in range(FOLDS):
        tr, te = folds != f, folds == f
        if not te.any():
            continue
        clf = DialectClassifier.fit(X[tr], [rows[i]["dialect"] for i in np.where(tr)[0]], l2=l2, tags=tags)
        held[te] = clf.logits(X[te])
    P = np.zeros_like(held)
    for f in range(FOLDS):
        te = folds == f
        if te.any():
            T_f = _fit_temperature(held[~te], idx[~te]) if (~te).any() else 1.0
            P[te] = _softmax(held[te] / T_f)
    return held, P, _fit_temperature(held, idx)


def train(args) -> None:
    rows = load_rows(args.manifest, args.per_speaker)
    speakers = {t: len({r["speaker"] for r in rows if r["dialect"] == t}) for t in sorted({r["dialect"] for r in rows})}
    print(f"{len(rows)} clips; speakers per region: {speakers}")
    if len(speakers) < 2:
        sys.exit("need at least two regions")
    X = embed(rows, args.encoder)
    tags = sorted(speakers)
    idx = np.array([tags.index(r["dialect"]) for r in rows])

    held, P, T = cross_validate(X, rows, tags, args.l2)
    raw = calibration(_softmax(held), idx)
    m = report(tags, idx, P, f"held-out speakers ({FOLDS}-fold, cross-fitted temperature; final {T:.2f})")
    print(f"  calibration error before temperature scaling {raw['ece']:.3f}, after {m['calibration']['ece']:.3f}")

    few = {t: n for t, n in speakers.items() if n < MIN_SPEAKERS}
    ok_precision = m["confident_precision"] is not None and m["confident_precision"] >= MIN_PRECISION
    gate = region_gate(tags, speakers, m)
    validated = bool(not few and ok_precision)
    m.update(speakers=speakers, temperature=T, validated=validated, ece_uncalibrated=raw["ece"],
             validated_regions=[t for t in tags if not gate[t]] if validated else [], region_gate=gate,
             source=str(args.manifest), per_speaker=args.per_speaker, encoder=args.encoder,
             encoder_weights=ENCODERS.get(args.encoder, "Systran/faster-whisper-large-v3"),
             window_s=WINDOW_S if args.encoder != LARGE_V3 else 30.0, l2=args.l2,
             trained=datetime.now(UTC).strftime("%Y-%m-%d"),
             gate={"min_speakers": MIN_SPEAKERS, "min_precision": MIN_PRECISION, "min_conf": DIALECT_MIN_CONF,
                   "min_confident": MIN_CONFIDENT})
    if args.data_note:
        m["data_note"] = args.data_note
    final = DialectClassifier.fit(X, [r["dialect"] for r in rows], l2=args.l2, tags=tags)
    final.temperature, final.metrics = T, m
    path = final.save(head_path(args.encoder))
    card = write_card(path, m)
    print(f"\nwrote {path} ({path.stat().st_size // 1024} KB) and {card}")
    if validated:
        print(f"VALIDATED: Speech-in reports {', '.join(m['validated_regions']) or 'no region'}"
              + "".join(f"; {t} stays {UNKNOWN_DIALECT} ({'; '.join(w)})" for t, w in gate.items() if w))
    else:
        why = [f"regions with < {MIN_SPEAKERS} speakers: {few}"] if few else []
        if not ok_precision:
            why.append(f"confident predictions right < {MIN_PRECISION:.0%} on held-out speakers")
        print("NOT validated (" + "; ".join(why) + f"): Speech-in keeps answering {UNKNOWN_DIALECT}.")


def write_card(head: Path, m: dict) -> Path:
    """The training card next to the head: data, speakers, held-out scores, calibration, gate, date, encoder."""
    tags = m["confusion"]["tags"]
    lines = [
        f"# Dialect head `{head.name}`", "",
        f"Trained {m['trained']} by `python src/dialect_id.py train` (detection-transcription).", "",
        "| | |", "|---|---|",
        f"| Encoder | `{m['encoder']}` (`{m['encoder_weights']}`, first {m['window_s']:g} s of the clip, mean+std pooled) |",
        f"| Data | `{m['source']}`, at most {m['per_speaker'] or 'all'} clips per speaker"
        + (f"; {m['data_note']}" if m.get("data_note") else "") + " |",
        f"| Clips | {m['clips']} |",
        f"| Speakers per region | {', '.join(f'{t} {n}' for t, n in m['speakers'].items())} |",
        f"| Evaluation | {FOLDS}-fold cross-validation grouped by speaker (no speaker in train and test) |",
        f"| Temperature | {m['temperature']:.2f}; calibration error (ECE) {m['ece_uncalibrated']:.3f} raw, "
        f"{m['calibration']['ece']:.3f} calibrated (cross-fitted) |",
        f"| Gate | validated: **{m['validated']}**; regions Speech-in reports: "
        f"{', '.join(m['validated_regions']) or 'none'} |", "",
        "## Held-out speakers", "",
        f"Accuracy {m['accuracy']:.1%}, balanced {m['balanced_accuracy']:.1%}. Confident (> {DIALECT_MIN_CONF}): "
        f"{m['confident_share']:.1%} of clips, right {m['confident_precision'] or 0:.1%} of those.", "",
        "| Region | clips | recall | precision | confident | confident precision | gate |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for t in tags:
        r = m["regions"].get(t)
        if not r:
            continue
        pct = lambda v: f"{v:.1%}" if v is not None else "n/a"  # noqa: E731
        why = m["region_gate"].get(t) or []
        lines.append(f"| {t} | {r['clips']} | {pct(r['recall'])} | {pct(r['precision'])} | {r['confident']} | "
                     f"{pct(r['confident_precision'])} | {'pass' if not why else '; '.join(why)} |")
    lines += ["", "Confusion matrix (rows: true region, columns: predicted):", "",
              "| true \\ predicted | " + " | ".join(tags) + " |", "|---|" + "---:|" * len(tags)]
    for t, row in zip(tags, m["confusion"]["rows"]):
        lines.append(f"| {t} | " + " | ".join(str(n) for n in row) + " |")
    lines += ["", "Reliability (calibrated, held-out):", "", "| confidence | clips | mean confidence | accuracy |",
              "|---|---:|---:|---:|"]
    lines += [f"| {b['bin']} | {b['clips']} | {b['mean_confidence']:.2f} | {b['accuracy']:.2f} |"
              for b in m["calibration"]["reliability"]]
    card = head.with_suffix(".md")
    card.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return card


def check(args) -> None:
    path = head_path(args.encoder)
    clf = DialectClassifier.load(path)
    if clf is None:
        sys.exit(f"no classifier at {path}: run `train` first")
    rows = [r for r in load_rows(args.data, args.per_speaker) if r["dialect"] in clf.tags]
    if not rows:
        sys.exit(f"no clips with a region the classifier knows ({clf.tags})")
    P = clf.proba(embed(rows, clf.encoder))
    idx = np.array([clf.tags.index(r["dialect"]) for r in rows])
    report(clf.tags, idx, P, f"check on {args.data}")
    used = [clf.usable(DialectGuess(clf.tags[int(p.argmax())], float(p.max()), {})) for p in P]
    right = [u and clf.tags[int(p.argmax())] == r["dialect"] for u, p, r in zip(used, P, rows)]
    print(f"Speech-in would report a region for {sum(used)} of {len(rows)} clips, right {sum(right)} of those "
          f"(validated regions: {clf.validated_regions or 'none'})")


def bench(args) -> None:
    """ms per clip for the laptop encoder on this CPU (the classifier itself is one matrix product: < 1 ms)."""
    from dialect_encoder import WhisperEncoder
    from speech_in import load_audio

    wav = Path(args.wav) if args.wav else sorted((ROOT / "data").glob("*.wav"))[0]
    audio = load_audio(wav)[: int(args.seconds * 16000)]
    enc = WhisperEncoder(args.encoder)
    ms = enc.latency_ms(audio)
    print(f"{args.encoder} ({enc.repo}): {ms:.0f} ms for {len(audio) / 16000:.1f} s of audio "
          f"(embedding {enc.embed(audio).shape[0]}-d, {os.environ.get('DIALECT_CPU_THREADS', '4')} CPU threads)")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    encoders = [LARGE_V3, *ENCODERS]
    p = sub.add_parser("train")
    p.add_argument("manifest")
    p.add_argument("--encoder", choices=encoders, default=LARGE_V3)
    p.add_argument("--per-speaker", type=int, default=40, help="max clips per speaker (0 = all)")
    p.add_argument("--l2", type=float, default=1e-2)
    p.add_argument("--data-note", default="", help="one line for the training card (corpus, licence, subset)")
    p = sub.add_parser("check")
    p.add_argument("data", help="manifest JSONL or a folder of NN_<region>_*.wav / <region>_<case>_<voice>.wav")
    p.add_argument("--encoder", choices=encoders, default=LARGE_V3)
    p.add_argument("--per-speaker", type=int, default=0)
    p = sub.add_parser("bench")
    p.add_argument("--encoder", choices=list(ENCODERS), default=DEFAULT_ENCODER)
    p.add_argument("--wav", help="a clip (default: the first CSS clip)")
    p.add_argument("--seconds", type=float, default=5.0)
    args = ap.parse_args(argv)
    if hasattr(args, "per_speaker"):
        args.per_speaker = args.per_speaker or None
    sys.stdout.reconfigure(encoding="utf-8")
    {"train": train, "check": check, "bench": bench}[args.cmd](args)


if __name__ == "__main__":
    main(sys.argv[1:])
