"""Text dialect ID: the Swiss German region from the words of a transcript (no audio model, no LLM, ~1 ms).

Scribe writes Swiss German much as it is spoken ("Muess i die zerscht süber zahle", "U bis wenn"), so the words
carry the region: Bernese l-vocalisation (süber, aube), Basel k- (Kind) and -y- (Zyt), Valais endings (-u, gsii),
Central Swiss "esch"/"ond", Zurich "nöd"/"hät". This module scores those cues with a multinomial Naive Bayes over
character n-grams of each word plus the word itself, trained on region-labelled written Swiss German, with a
"Standard German" class as a sink (a transcript Scribe normalised to Hochdeutsch says nothing about the region).

Same contract and the same gate as the audio classifier (dialect_id.py; thresholds fixed, only a person changes
them). Speech-in reports a region from the text only if
  1. the region passed on held-out WRITERS (writer-grouped cross-validation, the text analogue of held-out
     speakers): at least MIN_SPEAKERS writers, at least MIN_CONFIDENT confident held-out predictions, and at least
     MIN_PRECISION of them right (`validated_regions` in the model file);
  2. this transcript's calibrated confidence is above DIALECT_MIN_CONF.
Otherwise the region is unknown (gsw) and the top guess is only a *suggestion* for the UI to preselect.

Data (`fetch`): the Alemannic Wikipedia (als.wikipedia.org, CC BY-SA 4.0: commercial use allowed with attribution and
share-alike), articles in the categories "Artikel uf <dialect>", grouped by the writer who created the article; and
leads of the German Wikipedia (CC BY-SA 4.0) for the Standard German class. Everything lands in work/ (git-ignored);
only the trained model (models/dialect_text.npz, weights and metrics, no text) and its card (.md) are committed.
Never trained on: the CSS clips, the synthetic clips of research/synthetic-dialects (test data), GDI/ArchiMob
(CC BY-NC-SA: scored with `check` only, never shipped).

Usage:
  python src/dialect_text.py fetch                          # dumps -> work/dialect_text/{als,dewiki}.jsonl
  python src/dialect_text.py train                          # writer-grouped CV + gate -> models/dialect_text.npz + .md
  python src/dialect_text.py check <labelled.jsonl> --name archimob   # rows {"text", "dialect"}; prints the report
  python src/dialect_text.py guess "Muess i die zerscht süber zahle?"
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import unicodedata
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from css_config import locales  # noqa: E402
from css_config.locales import resolve  # noqa: E402
from dialect_id import (  # noqa: E402
    DIALECT_MIN_CONF,
    FOLDS,
    MIN_CONFIDENT,
    MIN_PRECISION,
    MIN_SPEAKERS,
    DialectGuess,
    _fit_temperature,
    _softmax,
    calibration,
    region_gate,
    report,
)

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "dialect_text.npz"
WORK = ROOT / "work" / "dialect_text"
UNKNOWN_DIALECT = locales.unknown_dialect()  # "gsw"
STANDARD = locales.for_language("de") if locales.get(locales.for_language("de")).kind == "standard" else "de-CH"
CHUNK_WORDS = (12, 40)  # a training/test unit: about what one spoken question gives (Scribe: 15 to 40 words)
MAX_CHUNKS_PER_DOC = 8  # long articles would otherwise speak for their writer
PER_WRITER = 60  # chunks per writer: more writers, not more of one writer (as --per-speaker in dialect_id.py)
NGRAMS = (2, 3, 4, 5)
MAX_FEATURES = 40_000  # chosen by how much they tell the regions apart (chi-square); the rest are ignored
ALPHA = 0.1  # Laplace smoothing

# Wikipedia category (als.wikipedia.org "Kategorie:Artikel uf <name>") -> a spelling css_config resolves. Only the
# regions of config/locales.yaml; Alsatian, Swabian, Vorarlberg etc. are not Swiss German regions we speak.
ALS_CATEGORIES = {
    "Baseldytsch": "basel", "Baselbieterdütsch": "basel", "Baseldütsch": "basel",
    "Bärndütsch": "bern",
    "Wallisertiitsch": "wallis",
    "Lozärnerdütsch": "luzern", "Lozärntütsch": "luzern", "Lozäärntüütsch": "luzern",
    "Innerschwyzerisch": "luzern",
    "Nidwauderteytsch": "luzern", "Obwaldnerdytsch": "luzern", "Zentralschwizertütsch": "luzern",
    "Züritüütsch": "zurich",
    "Aargauerdüütsch": "aargau", "Aargauertütsch": "aargau", "Freiämtertütsch": "aargau",
    "Ostschwizertütsch": "ostschweiz", "St. Gallerdütsch": "ostschweiz", "Alttoggeburgerisch": "ostschweiz",
    "Pündnertütsch": "graubünden",
}
ARTICLES_PER_REGION = 400  # Baseldytsch alone has 1100: a sample keeps one region from drowning the others
USER_AGENT = "dialect-text-research/0.1 (offline corpus build; polite, cached)"


# -- text -> features ------------------------------------------------------------------------------------
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower().replace("’", "'")
    return _WORD.findall(text)


def _h(s: str) -> int:
    return zlib.crc32(s.encode("utf-8"))


def features(text: str) -> Counter[int]:
    """Hashed features: each word ("w:süber") and the character n-grams of " süber " (n = 2..5)."""
    out: Counter[int] = Counter()
    for w in words(text):
        out[_h("w:" + w)] += 1
        padded = f" {w} "
        for n in NGRAMS:
            for i in range(len(padded) - n + 1):
                out[_h(padded[i:i + n])] += 1
    return out


# -- the model ---------------------------------------------------------------------------------------------
@dataclass
class TextGuess(DialectGuess):
    """The top region (never the Standard German class) with its calibrated probability; `standard` = P(Hochdeutsch)."""

    standard: float = 0.0


class TextDialectModel:
    def __init__(self, tags: list[str], hashes: np.ndarray, logp: np.ndarray, temperature: float = 1.0,
                 metrics: dict | None = None):
        self.tags, self.hashes, self.logp = tags, hashes, logp  # hashes sorted (uint32), logp [features, tags]
        self.temperature, self.metrics = temperature, metrics or {}

    @property
    def regions(self) -> list[str]:
        return [t for t in self.tags if t != STANDARD]

    @property
    def validated_regions(self) -> list[str]:
        return [t for t in self.regions if t in (self.metrics.get("validated_regions") or [])]

    def usable(self, guess: DialectGuess) -> bool:
        """Speech-in reports this region: it passed the gate, and this transcript is confident."""
        return guess.tag in self.validated_regions and guess.confidence > DIALECT_MIN_CONF

    def logits(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), len(self.tags)), np.float64)
        for i, text in enumerate(texts):
            f = features(text)
            if not f:
                continue
            keys = np.fromiter(f.keys(), np.uint32, len(f))
            counts = np.fromiter(f.values(), np.float64, len(f))
            pos = np.searchsorted(self.hashes, keys)
            pos[pos >= len(self.hashes)] = 0
            hit = self.hashes[pos] == keys
            if hit.any():
                ll = (counts[hit, None] * self.logp[pos[hit]].astype(np.float64)).sum(0)
                # per matched feature, so a long transcript is not more certain only because it is long
                out[i] = ll / np.sqrt(counts[hit].sum())
        return out

    def proba(self, texts: list[str]) -> np.ndarray:
        return _softmax(self.logits(texts) / self.temperature)

    def predict(self, text: str) -> TextGuess:
        p = self.proba([text])[0]
        scores = {t: round(float(v), 4) for t, v in zip(self.tags, p)}
        region = max(self.regions, key=lambda t: scores[t])
        return TextGuess(region, float(scores[region]), scores, standard=float(scores.get(STANDARD, 0.0)))

    @classmethod
    def fit(cls, texts: list[str], labels: list[str], tags: list[str], max_features: int = MAX_FEATURES,
            alpha: float = ALPHA) -> TextDialectModel:
        idx = {t: i for i, t in enumerate(tags)}
        counts: dict[int, np.ndarray] = defaultdict(lambda: np.zeros(len(tags)))
        for text, label in zip(texts, labels):
            j = idx[label]
            for k, n in features(text).items():
                counts[k][j] += n
        keys = np.fromiter(counts.keys(), np.uint32, len(counts))
        C = np.stack([counts[int(k)] for k in keys]) if len(keys) else np.zeros((0, len(tags)))
        # chi-square of each feature against the classes (on class-normalised counts: no region wins by size)
        share = C / np.maximum(C.sum(0, keepdims=True), 1)
        expected = share.sum(1, keepdims=True) / len(tags)
        chi = ((share - expected) ** 2 / np.maximum(expected, 1e-12)).sum(1)
        keep = np.argsort(-chi)[:max_features]
        keys, C = keys[keep], C[keep]
        order = np.argsort(keys)
        keys, C = keys[order], C[order]
        logp = np.log((C + alpha) / (C.sum(0, keepdims=True) + alpha * len(keys)))
        logp -= logp.mean(1, keepdims=True)  # only the differences between classes matter
        return cls(tags, keys, logp.astype(np.float32))

    def save(self, path: Path = MODEL) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, tags=np.array(self.tags), hashes=self.hashes, logp=self.logp.astype(np.float16),
                            temperature=np.float64(self.temperature),
                            metrics=np.array(json.dumps(self.metrics, ensure_ascii=False)))
        return path

    @classmethod
    def load(cls, path: Path | None = None) -> TextDialectModel | None:
        path = path or MODEL
        if not path.exists():
            return None
        z = np.load(path, allow_pickle=False)
        return cls([str(t) for t in z["tags"]], z["hashes"], z["logp"].astype(np.float32),
                   float(z["temperature"]), json.loads(str(z["metrics"])))


# -- data ----------------------------------------------------------------------------------------------------
def _api(host: str, params: dict) -> dict | None:
    import urllib.parse
    import urllib.request

    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}),
                                        timeout=30) as r:
                return json.load(r)
        except Exception as exc:  # 429 / 5xx / network: back off, then skip this one
            wait = 5 + 10 * attempt
            print(f"  {type(exc).__name__}: retry in {wait} s", file=sys.stderr, flush=True)
            time.sleep(wait)
    return None


_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
_TABLE = re.compile(r"\{\|.*?\|\}", re.S)


def strip_wikitext(text: str) -> str:
    """Wikitext -> running text (good enough for word statistics)."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", " ", text, flags=re.S | re.I)
    for _ in range(4):  # nested templates
        text = _TEMPLATE.sub(" ", text)
    text = _TABLE.sub(" ", text)
    text = re.sub(r"\[\[(?:Datei|Bild|File|Image|Kategorie|Category)[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", " ",
                  text, flags=re.I)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s*([^\]]*)\]", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"^[=*#:;!|].*$", " ", text, flags=re.M)  # headings, lists of links, table rows
    text = re.sub(r"'{2,}", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


DUMPS = "https://dumps.wikimedia.org/alswiki/latest/"
_DIALECT_TEMPLATE = re.compile(r"\{\{\s*Dial(?:e|ä)kt\s*\|[^|}]*\|\s*([^|}]+?)\s*(?:\||\}\})")


def _download(name: str, folder: Path) -> Path:
    import urllib.request

    path = folder / name
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        print(f"downloading {DUMPS}{name}", flush=True)
        req = urllib.request.Request(DUMPS + name, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=600) as r, path.with_suffix(".part").open("wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        path.with_suffix(".part").rename(path)
    return path


def _pages(path: Path):
    """(page id, title, namespace, text) of every page in a pages-articles / stub-meta-history dump, streamed."""
    import bz2
    import gzip
    import xml.etree.ElementTree as ET

    opener = bz2.open if path.suffix == ".bz2" else gzip.open
    with opener(path, "rb") as f:
        for _, el in ET.iterparse(f, events=("end",)):
            if not el.tag.endswith("}page"):
                continue
            ns = el.tag[: -len("page")]
            yield el, ns
            el.clear()


def fetch(args) -> None:
    """The Alemannic Wikipedia from its dumps (one download each, no API rate limits): articles that carry the
    {{Dialekt|<German name>|<dialect>|<local name>}} template of a region we speak, with the user who created them
    (the first revision, from the stub history dump). Plus German Wikipedia leads for the Standard German class."""
    out_dir = Path(args.out)
    dumps = out_dir / "dumps"
    articles = _download("alswiki-latest-pages-articles.xml.bz2", dumps)
    history = _download("alswiki-latest-stub-meta-history.xml.gz", dumps)
    codes = {}
    for name, spelling in ALS_CATEGORIES.items():
        if (code := resolve(spelling)) is None:
            sys.exit(f"{spelling!r} is not a css_config locale spelling")
        codes[name] = code
    docs: dict[str, dict] = {}
    for el, ns in _pages(articles):
        if el.findtext(f"{ns}ns") != "0" or el.find(f"{ns}redirect") is not None:
            continue
        text = el.findtext(f"{ns}revision/{ns}text") or ""
        m = _DIALECT_TEMPLATE.search(text)
        if m and (code := codes.get(m.group(1).strip())):
            docs[el.findtext(f"{ns}id")] = {"dialect": code, "title": el.findtext(f"{ns}title"),
                                            "text": strip_wikitext(text), "source": "als-wikipedia"}
    print(f"{len(docs)} region-labelled articles: {dict(Counter(d['dialect'] for d in docs.values()))}", flush=True)
    rng = random.Random(0)
    keep: set[str] = set()
    for code in sorted({d["dialect"] for d in docs.values()}):
        ids = sorted(i for i, d in docs.items() if d["dialect"] == code)
        rng.shuffle(ids)
        keep |= set(ids[: args.per_region])
    for el, ns in _pages(history):
        pid = el.findtext(f"{ns}id")
        if pid in keep:
            first = el.find(f"{ns}revision/{ns}contributor")
            if first is not None:
                docs[pid]["writer"] = first.findtext(f"{ns}username") or first.findtext(f"{ns}ip") or ""
    with (out_dir / "als.jsonl").open("w", encoding="utf-8") as f:
        for pid in sorted(keep, key=int):
            d = docs[pid]
            f.write(json.dumps({**d, "writer": d.get("writer") or d["title"]}, ensure_ascii=False) + "\n")
    de = out_dir / "dewiki.jsonl"
    have = sum(1 for _ in de.open(encoding="utf-8")) if de.exists() else 0
    with de.open("a", encoding="utf-8") as f:
        while have < args.per_region:
            d = _api("de.wikipedia.org", {"action": "query", "generator": "random", "grnnamespace": 0,
                                          "grnlimit": 20, "prop": "extracts", "exintro": 1, "explaintext": 1,
                                          "exlimit": 20})
            for page in (d or {}).get("query", {}).get("pages", []):
                text = page.get("extract") or ""
                if len(text) > 300:
                    have += 1
                    f.write(json.dumps({"dialect": STANDARD, "title": page["title"], "writer": page["title"],
                                        "text": text, "source": "de-wikipedia"}, ensure_ascii=False) + "\n")
            time.sleep(args.pause)
    print(f"wrote {out_dir / 'als.jsonl'} and {de}")


def chunks(text: str, rng: random.Random, limit: int | None = MAX_CHUNKS_PER_DOC) -> list[str]:
    """Running text -> pieces of CHUNK_WORDS words along sentence ends (a sample of at most `limit` per document)."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(words(s)) >= 3]
    out, cur, n = [], [], 0
    for s in sentences:
        cur.append(s)
        n += len(words(s))
        if n >= CHUNK_WORDS[0]:
            out.append(" ".join(cur) if n <= CHUNK_WORDS[1] else " ".join(" ".join(cur).split()[:CHUNK_WORDS[1]]))
            cur, n = [], 0
    if limit and len(out) > limit:
        out = rng.sample(out, limit)
    return out


def load_corpus(work: Path, per_writer: int | None = None) -> list[dict]:
    """The chunks of every fetched document, with at most `per_writer` chunks per writer (a prolific writer would
    otherwise be the region: Basel German on Wikipedia is mostly one person)."""
    rng = random.Random(0)
    rows = []
    for name in ("als.jsonl", "dewiki.jsonl"):
        path = work / name
        if not path.exists():
            continue
        for line in path.open(encoding="utf-8"):
            doc = json.loads(line)
            for c in chunks(doc["text"], rng):
                rows.append({"text": c, "dialect": doc["dialect"], "writer": f"{doc['source']}:{doc['writer']}"})
    if per_writer:
        by: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            by[r["writer"]].append(r)
        rows = [r for rs in by.values() for r in (rng.sample(rs, per_writer) if len(rs) > per_writer else rs)]
    return rows


def writer_folds(rows: list[dict], k: int = FOLDS, seed: int = 0) -> list[int]:
    """Each writer in one fold (balanced per region by size), so a fold's test writers were never trained on."""
    rng = random.Random(seed)
    fold_of: dict[str, int] = {}
    for tag in sorted({r["dialect"] for r in rows}):
        sizes = Counter(r["writer"] for r in rows if r["dialect"] == tag)
        load = [0] * k
        writers = sorted(sizes, key=lambda w: (-sizes[w], rng.random()))
        for w in writers:
            f = min(range(k), key=lambda i: (load[i], rng.random()))
            fold_of[w], load[f] = f, load[f] + sizes[w]
    return [fold_of[r["writer"]] for r in rows]


def train(args) -> None:
    rows = load_corpus(Path(args.work), args.per_writer)
    if not rows:
        sys.exit(f"no corpus in {args.work}: run `fetch` first")
    tags = sorted({r["dialect"] for r in rows})
    writers = {t: len({r["writer"] for r in rows if r["dialect"] == t}) for t in tags}
    print(f"{len(rows)} chunks; writers per class: {writers}")
    texts, labels = [r["text"] for r in rows], [r["dialect"] for r in rows]
    idx = np.array([tags.index(lab) for lab in labels])
    folds = np.array(writer_folds(rows))
    held = np.zeros((len(rows), len(tags)))
    for f in range(FOLDS):
        test = folds == f
        m = TextDialectModel.fit([t for t, s in zip(texts, test) if not s], [lab for lab, s in zip(labels, test)
                                                                             if not s], tags, args.max_features)
        held[test] = m.logits([t for t, s in zip(texts, test) if s])
    # cross-fitted temperature: each fold's confidences use a temperature fitted on the other folds
    P = np.zeros_like(held)
    for f in range(FOLDS):
        test = folds == f
        P[test] = _softmax(held[test] / _fit_temperature(held[~test], idx[~test]))
    T = _fit_temperature(held, idx)
    m = report(tags, idx, P, f"held-out writers ({FOLDS}-fold, writer-grouped, cross-fitted temperature; "
                             f"final {T:.2f})")
    raw = calibration(_softmax(held), idx)
    regions = [t for t in tags if t != STANDARD]
    gate = {t: [w.replace(" speakers", " writers") for w in why] for t, why in region_gate(regions, writers, m).items()}
    m.update(writers=writers, temperature=T, per_writer=args.per_writer, ece_uncalibrated=raw["ece"],
             region_gate=gate,
             validated_regions=[t for t in regions if not gate[t]], max_features=args.max_features,
             ngrams=list(NGRAMS), chunk_words=list(CHUNK_WORDS), trained=datetime.now(UTC).strftime("%Y-%m-%d"),
             data="Alemannic Wikipedia (als.wikipedia.org, CC BY-SA 4.0), 'Artikel uf <dialect>' categories; "
                  "German Wikipedia leads (CC BY-SA 4.0) for the Standard German class",
             gate={"min_writers": MIN_SPEAKERS, "min_precision": MIN_PRECISION, "min_conf": DIALECT_MIN_CONF,
                   "min_confident": MIN_CONFIDENT})
    final = TextDialectModel.fit(texts, labels, tags, args.max_features)
    final.temperature, final.metrics = T, m
    path = final.save(Path(args.out))
    card = write_card(path, m)
    print(f"\nwrote {path} ({path.stat().st_size // 1024} KB) and {card}")
    print("regions Speech-in may report from the text: " + (", ".join(m["validated_regions"]) or "none")
          + "".join(f"\n  {t}: {'; '.join(w)}" for t, w in gate.items() if w))


def write_card(path: Path, m: dict) -> Path:
    tags = m["confusion"]["tags"]
    pct = lambda v: f"{v:.1%}" if v is not None else "n/a"  # noqa: E731
    lines = [
        f"# Text dialect model `{path.name}`", "",
        f"Trained {m['trained']} by `python src/dialect_text.py train` (detection-transcription). No text is stored "
        "in the model: hashed features and their weights.", "",
        "| | |", "|---|---|",
        f"| Data | {m['data']} |",
        f"| Units | {m['clips']} pieces of {m['chunk_words'][0]}–{m['chunk_words'][1]} words, at most "
        f"{m.get('per_writer') or 'all'} per writer |",
        f"| Writers per class | {', '.join(f'{t} {n}' for t, n in m['writers'].items())} |",
        f"| Features | words + character {m['ngrams'][0]}–{m['ngrams'][-1]}-grams, the {m['max_features']} most "
        "region-telling (chi-square) |",
        f"| Evaluation | {FOLDS}-fold cross-validation grouped by writer (no writer in train and test) |",
        f"| Temperature | {m['temperature']:.2f}; ECE {m['ece_uncalibrated']:.3f} raw, {m['calibration']['ece']:.3f} "
        "calibrated (cross-fitted) |",
        f"| Gate | regions Speech-in may report: **{', '.join(m['validated_regions']) or 'none'}** |", "",
        "## Held-out writers", "",
        f"Accuracy {m['accuracy']:.1%}, balanced {m['balanced_accuracy']:.1%}. Confident (> {DIALECT_MIN_CONF}): "
        f"{m['confident_share']:.1%} of pieces, right {pct(m['confident_precision'])} of those.", "",
        "| Class | pieces | recall | precision | confident | confident precision | gate |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for t in tags:
        r = m["regions"].get(t)
        if r:
            why = m["region_gate"].get(t)
            verdict = "Standard German class (not a region)" if why is None else ("pass" if not why else "; ".join(why))
            lines.append(f"| {t} | {r['clips']} | {pct(r['recall'])} | {pct(r['precision'])} | {r['confident']} | "
                         f"{pct(r['confident_precision'])} | {verdict} |")
    lines += ["", "Confusion matrix (rows: true, columns: predicted):", "",
              "| true \\ predicted | " + " | ".join(tags) + " |", "|---|" + "---:|" * len(tags)]
    lines += [f"| {t} | " + " | ".join(str(n) for n in row) + " |" for t, row in zip(tags, m["confusion"]["rows"])]
    lines += ["", "Reliability (calibrated, held-out):", "", "| confidence | pieces | mean confidence | accuracy |",
              "|---|---:|---:|---:|"]
    lines += [f"| {b['bin']} | {b['clips']} | {b['mean_confidence']:.2f} | {b['accuracy']:.2f} |"
              for b in m["calibration"]["reliability"]]
    for name, ext in (m.get("checks") or {}).items():
        lines += ["", f"## Check: {name}", "", ext]
    lines += ["", f"Regions Speech-in may report after all checks: **{', '.join(m['validated_regions']) or 'none'}**."]
    card = path.with_suffix(".md")
    card.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return card


def check(args) -> None:
    """Score a labelled set the model never saw (rows {"text", "dialect"}): per region, how often the top region
    (the suggestion) is right, how often a region would be reported (validated region, confidence > 0.7) and how
    often that is right, the confusion matrix and calibration. `--record`: written into the model's card.
    `--gate`: an external held-out set may also take regions away (a region with at least MIN_CONFIDENT confident
    predictions there and less than MIN_PRECISION of them right is no longer reported); it never adds one."""
    path = Path(args.model)
    model = TextDialectModel.load(path)
    if model is None:
        sys.exit(f"no model at {args.model}: run `train` first")
    rows = [json.loads(line) for line in Path(args.data).read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [{**r, "dialect": resolve(r.get("dialect"))} for r in rows]
    rows = [r for r in rows if r["dialect"] in model.regions]
    if not rows:
        sys.exit("no rows with a region the model knows")
    guesses = [model.predict(r["text"]) for r in rows]
    regions = sorted({r["dialect"] for r in rows})
    cols = model.regions
    # the suggestion is the top REGION (the Standard German class is a sink, never an answer)
    P = np.array([[g.scores[t] for t in cols] for g in guesses])
    P = P / P.sum(1, keepdims=True)
    idx = np.array([cols.index(r["dialect"]) for r in rows])
    cal = calibration(np.array([[g.scores[t] for t in model.tags] for g in guesses]),
                      np.array([model.tags.index(r["dialect"]) for r in rows]))
    pct = lambda a, b: f"{a / b:.0%}" if b else "n/a"  # noqa: E731
    table = ["| Region | n | suggestion right | confident (> 0.7) | confident right | reported | reported right |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    stats = {}
    for t in regions:
        mine = [(g, r) for g, r in zip(guesses, rows) if r["dialect"] == t]
        said_conf = [(g, r) for g, r in zip(guesses, rows) if g.tag == t and g.confidence > DIALECT_MIN_CONF]
        reported = [(g, r) for g, r in said_conf if model.usable(g)]
        sug = sum(g.tag == t for g, _ in mine)
        cr = sum(r["dialect"] == t for _, r in said_conf)
        rr = sum(r["dialect"] == t for _, r in reported)
        stats[t] = {"n": len(mine), "suggestion_right": sug, "confident": len(said_conf), "confident_right": cr,
                    "reported": len(reported), "reported_right": rr}
        table.append(f"| {t} | {len(mine)} | {sug} ({pct(sug, len(mine))}) | {len(said_conf)} | {cr} "
                     f"({pct(cr, len(said_conf))}) | {len(reported)} | {rr} ({pct(rr, len(reported))}) |")
    confusion = ["| true \\ top region | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for t in regions:
        confusion.append(f"| {t} | " + " | ".join(str(int(((idx == cols.index(t)) & (P.argmax(1) == j)).sum()))
                                                 for j in range(len(cols))) + " |")
    n, sug = len(rows), sum(v["suggestion_right"] for v in stats.values())
    rep, rr = sum(v["reported"] for v in stats.values()), sum(v["reported_right"] for v in stats.values())
    std = sum(g.standard > 0.5 for g in guesses)
    head = (f"{n} rows ({args.note}). Suggestion right {sug} of {n} ({pct(sug, n)}); a region reported for {rep}, "
            f"right {rr} ({pct(rr, rep)}); read as Standard German (P > 0.5) {std} ({pct(std, n)}); "
            f"ECE {cal['ece']:.3f}.")
    text = "\n".join([head, "", *table, "", *confusion])
    print(f"\ncheck {args.name}\n{text}")
    if args.gate:
        dropped = {t: v for t, v in stats.items() if t in model.validated_regions and v["confident"] >= MIN_CONFIDENT
                   and v["confident_right"] / v["confident"] < MIN_PRECISION}
        if dropped:
            model.metrics["validated_regions"] = [t for t in model.validated_regions if t not in dropped]
            for t, v in dropped.items():
                model.metrics["region_gate"][t] = [f"{args.name}: confident precision "
                                                   f"{v['confident_right'] / v['confident']:.1%} < {MIN_PRECISION:.0%}"]
            text += "\n\nGate: " + ", ".join(dropped) + " no longer reported (confident precision below " \
                    f"{MIN_PRECISION:.0%} on this held-out set)."
        print("gate: " + (f"dropped {', '.join(dropped)}" if dropped else "no region dropped"))
    if args.record or args.gate:
        model.metrics.setdefault("checks", {})[args.name] = text
        model.save(path)
        write_card(path, model.metrics)
        print(f"recorded in {path} and {path.with_suffix('.md')}")


def guess(args) -> None:
    model = TextDialectModel.load(Path(args.model))
    if model is None:
        sys.exit("no model")
    g = model.predict(args.text)
    print(json.dumps({"locale": g.tag, "confidence": round(g.confidence, 3), "usable": model.usable(g),
                      "standard": round(g.standard, 3), "scores": g.scores}, ensure_ascii=False))


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("--out", default=str(WORK))
    p.add_argument("--per-region", type=int, default=ARTICLES_PER_REGION)
    p.add_argument("--pause", type=float, default=5.0, help="seconds between German Wikipedia API calls")
    p = sub.add_parser("train")
    p.add_argument("--work", default=str(WORK))
    p.add_argument("--out", default=str(MODEL))
    p.add_argument("--max-features", type=int, default=MAX_FEATURES)
    p.add_argument("--per-writer", type=int, default=PER_WRITER, help="max chunks per writer (0 = all)")
    p = sub.add_parser("check")
    p.add_argument("data")
    p.add_argument("--name", default="external")
    p.add_argument("--model", default=str(MODEL))
    p.add_argument("--note", default="held-out, never trained on", help="what the set is (licence, how built)")
    p.add_argument("--record", action="store_true", help="write the result into the model's card")
    p.add_argument("--gate", action="store_true", help="also take away regions that fail the gate on this set")
    p = sub.add_parser("guess")
    p.add_argument("text")
    p.add_argument("--model", default=str(MODEL))
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    {"fetch": fetch, "train": train, "check": check, "guess": guess}[args.cmd](args)


if __name__ == "__main__":
    main(sys.argv[1:])
