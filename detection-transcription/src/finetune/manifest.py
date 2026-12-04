"""Build the training manifest: one JSONL line per clip, from any source, with a contamination guard.

    {"audio": "<path to audio>", "text": "<Standard German>", "dialect": "gsw-BS", "speaker": "...", "source": "..."}

Sources (each command appends to the manifest given with --out):
  tsv          any corpus with a TSV/CSV index, e.g. STT4SG-350 or generated clips
  spc          Swiss Parliaments Corpus from Hugging Face (Bernese parliament speech; for smoke tests)
  swissdial    SwissDial 1.1 (8 dialects, one speaker each; same sentences in every dialect)

Then `split` writes train.jsonl / dev.jsonl with no speaker in both (default), or with no sentence
in both (`--by sentence`, for corpora with one speaker per dialect such as SwissDial).

GUARD: the 10 CSS test clips are the held-out benchmark. Every clip is refused if its audio is
byte-identical to data/*.wav, or if its text is a near copy (similarity >= 0.85) of any sentence of
the CSS questions in data/data_description.md. Training on them would make the WER meaningless.

Usage:
  python src/finetune/manifest.py tsv --index D:/stt4sg/train.tsv --audio-dir D:/stt4sg/clips \\
      --audio-col path --text-col sentence --dialect-col dialect_region --speaker-col client_id --out work/all.jsonl
  python src/finetune/manifest.py spc --shards 1 --max-hours 2 --out work/all.jsonl
  python src/finetune/manifest.py swissdial --root C:/Users/<you>/Downloads/data1.1 --max-per-dialect 2000 --out work/all.jsonl
  python src/finetune/manifest.py split work/all.jsonl --dev-share 0.1 [--by sentence]
"""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from css_config import locales
from css_config.locales import get, resolve

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
WORK = ROOT / "work"
TEXT_SIMILARITY_LIMIT = 0.85

UNKNOWN_DIALECT = locales.unknown_dialect()

# Corpus quirk: a dialect column holding the canton "FR" means Fribourg German, which is Bernese. Every other
# spelling (region, canton, city, old short tag) is resolved by config/locales.yaml.
CORPUS_OVERRIDES = {"fr": "gsw-BE"}


def dialect_tag(value: str | None) -> str:
    """A corpus's dialect/region value -> Swiss German locale code (gsw-BS, ...); gsw when unknown."""
    v = (value or "").strip().lower()
    if v in CORPUS_OVERRIDES:
        return CORPUS_OVERRIDES[v]
    code = resolve(v)
    return code if code and get(code).is_dialect else UNKNOWN_DIALECT


class Guard:
    """Refuses anything that would leak the CSS test set into training."""

    def __init__(self, fingerprints: str | Path | None = None):
        """Build from data/ (the CSS clips), or from a fingerprint file when they are not here (remote jobs)."""
        fingerprints = fingerprints or os.environ.get("GUARD_FILE")
        if fingerprints:
            fp = json.loads(Path(fingerprints).read_text(encoding="utf-8"))
            self.hashes, self.sentences = set(fp["audio_sha256"]), fp["sentences"]
        else:
            self.hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in DATA.glob("*.wav")}
            text = (DATA / "data_description.md").read_text(encoding="utf-8")
            quotes = re.findall(r"„(.+?)“", text)
            self.sentences = [" ".join(_norm_words(s)) for q in quotes for s in re.split(r"(?<=[.?!])\s+", q)
                              if len(_norm_words(s)) >= 4]
        if not self.hashes or not self.sentences:
            raise RuntimeError("contamination guard has nothing to check against; refusing to continue")
        self.refused: Counter = Counter()

    def save(self, path: Path) -> None:
        """Fingerprints only (hashes + normalised question sentences); the clips themselves stay local."""
        path.write_text(json.dumps({"audio_sha256": sorted(self.hashes), "sentences": self.sentences},
                                   ensure_ascii=False, indent=1), encoding="utf-8")

    def ok(self, audio_path: Path | None, text: str, audio_bytes: bytes | None = None) -> bool:
        data = audio_bytes if audio_bytes is not None else (audio_path.read_bytes() if audio_path else None)
        if data is not None and hashlib.sha256(data).hexdigest() in self.hashes:
            self.refused["audio identical to a CSS test clip"] += 1
            return False
        t = " ".join(_norm_words(text))
        for s in self.sentences:
            if difflib.SequenceMatcher(a=t, b=s).ratio() >= TEXT_SIMILARITY_LIMIT:
                self.refused["text copies a CSS test question"] += 1
                return False
        return True

    def report(self) -> None:
        for reason, n in self.refused.items():
            print(f"  guard refused {n} clip(s): {reason}")


def _norm_words(s: str) -> list[str]:
    return re.sub(r"[^\w' ]+", " ", s.lower().replace("’", "'")).split()


def append(out: Path, rows: list[dict]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    by = Counter(r["dialect"] for r in rows)
    print(f"appended {len(rows)} clips to {out}: {dict(by)}")


def from_tsv(args, guard: Guard) -> list[dict]:
    index = Path(args.index)
    audio_dir = Path(args.audio_dir) if args.audio_dir else index.parent
    delim = "\t" if index.suffix.lower() == ".tsv" else ","
    rows = []
    with index.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        missing = [c for c in (args.audio_col, args.text_col) if c not in (reader.fieldnames or [])]
        if missing:
            sys.exit(f"columns {missing} not in {index.name}; it has {reader.fieldnames}")
        for r in reader:
            path = audio_dir / r[args.audio_col]
            if not path.exists():
                continue
            text = r[args.text_col].strip()
            dialect = dialect_tag(r.get(args.dialect_col)) if args.dialect_col else UNKNOWN_DIALECT
            if args.dialects and dialect not in {dialect_tag(d) for d in args.dialects}:
                continue
            if text and guard.ok(path, text):
                rows.append({"audio": str(path), "text": text, "dialect": dialect,
                             "speaker": f"{args.source}-{r.get(args.speaker_col, '') if args.speaker_col else ''}",
                             "source": args.source})
            if args.limit and len(rows) >= args.limit:
                break
    return rows


SWISSDIAL_DIRS = ("ag", "be", "bs", "gr", "lu", "sg", "vs", "zh")  # canton folders; config/locales.yaml maps them


def _to_flac(src: Path, dst: Path) -> float:
    """Any audio -> 16 kHz mono FLAC (a third of the 22 kHz wav). Returns the duration in seconds."""
    import av

    n = 0
    with av.open(str(src)) as ic, av.open(str(dst), "w", format="flac") as oc:
        st = oc.add_stream("flac", rate=16000, layout="mono")
        res = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for fr in list(ic.decode(audio=0)) + [None]:
            for f in res.resample(fr):
                n += f.samples
                for p in st.encode(f):
                    oc.mux(p)
        for p in st.encode(None):
            oc.mux(p)
    return n / 16000


def from_swissdial(args, guard: Guard) -> list[dict]:
    """SwissDial 1.1 (ETH Zürich, CC BY-NC 4.0): 8 dialects, ONE speaker each, the same sentences read
    in every dialect. Good for speech recognition, useless for dialect ID (one voice per region).

    Text is the Standard German source sentence with digits (sentences_ch_de_numerics.json), which
    is what Speech-in must output. Every clip gets group "swissdial-<sentence id>" so `split --by
    sentence` keeps all readings of a sentence on the same side.
    """
    from concurrent.futures import ThreadPoolExecutor

    root = Path(args.root)
    if not (root / "sentences_ch_de_numerics.json").exists() and (root / root.name).is_dir():
        root = root / root.name  # the tarball unpacks to data1.1/data1.1
    sentences = {s["id"]: s["de"] for s in json.loads((root / "sentences_ch_de_numerics.json").read_text(encoding="utf-8"))}
    out_dir = WORK / "swissdial"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    jobs = []
    for d in SWISSDIAL_DIRS:
        tag = dialect_tag(d)
        wavs = sorted((root / d).glob("*.wav"))
        rng.shuffle(wavs)
        kept = 0
        for w in wavs:
            sid = int(w.stem.rsplit("_", 1)[1])
            text = sentences.get(sid)
            if not text or not guard.ok(None, text):  # text guard here; audio cannot match a CSS clip
                continue
            jobs.append((w, out_dir / f"{w.stem}.flac", text, tag, d, sid))
            kept += 1
            if args.max_per_dialect and kept >= args.max_per_dialect:
                break

    def convert(job):
        src, dst, *_ = job
        if dst.exists() and dst.stat().st_size > 0:
            from av import open as av_open
            with av_open(str(dst)) as c:
                return float(c.duration or 0) / 1e6
        return _to_flac(src, dst)

    rows, seconds = [], 0.0
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        for i, (job, dur) in enumerate(zip(jobs, pool.map(convert, jobs)), 1):
            _, dst, text, tag, d, sid = job
            if 1.0 <= dur <= 30.0:
                rows.append({"audio": str(dst), "text": text, "dialect": tag, "speaker": f"swissdial-{d}",
                             "group": f"swissdial-{sid}", "source": "swissdial"})
                seconds += dur
            if i % 2000 == 0:
                print(f"  converted {i}/{len(jobs)}", flush=True)
    print(f"  {seconds / 3600:.1f} h of audio")
    return rows


def from_spc(args, guard: Guard) -> list[dict]:
    """Swiss Parliaments Corpus: decode clips from parquet shards to 16 kHz wav under work/spc/."""
    import io
    import wave

    import av
    import pyarrow.parquet as pq
    from huggingface_hub import HfApi, hf_hub_download

    repo = "yanickschraner/swiss_parliament_corpus"
    shards = sorted(f for f in HfApi().list_repo_files(repo, repo_type="dataset") if f.startswith("data/train-"))
    out_dir = WORK / "spc"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, seconds = [], 0.0
    for shard in shards[: args.shards]:
        table = pq.read_table(hf_hub_download(repo, shard, repo_type="dataset"),
                              columns=["client_id", "audio", "sentence", "iou_estimate"])
        for r in table.to_pylist():
            if r["iou_estimate"] is not None and r["iou_estimate"] < args.min_iou:
                continue  # weak audio-text alignment
            raw = r["audio"]["bytes"]
            if not guard.ok(None, r["sentence"], raw):
                continue
            with av.open(io.BytesIO(raw)) as c:
                res = av.AudioResampler(format="s16", layout="mono", rate=16000)
                pcm = b"".join(bytes(f.to_ndarray().tobytes()) for fr in c.decode(audio=0) for f in res.resample(fr))
            dur = len(pcm) / 32000
            if not 1.0 <= dur <= 30.0:
                continue
            path = out_dir / f"{len(rows):06d}.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(pcm)
            rows.append({"audio": str(path), "text": r["sentence"], "dialect": "gsw-BE",
                         "speaker": f"spc-{r['client_id']}", "source": "spc"})
            seconds += dur
            if seconds >= args.max_hours * 3600:
                print(f"  reached {args.max_hours} h")
                return rows
    return rows


def split(args) -> None:
    rows = [json.loads(line) for line in Path(args.manifest).read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.by == "sentence":
        return split_by_sentence(rows, args)
    by_speaker = defaultdict(list)
    for r in rows:
        by_speaker[r["speaker"]].append(r)
    speakers = sorted(by_speaker)
    random.Random(args.seed).shuffle(speakers)
    # Speaker-disjoint dev set, chosen per dialect so each dialect is represented when possible.
    dev_speakers: set[str] = set()
    by_dialect = defaultdict(list)
    for s in speakers:
        by_dialect[Counter(r["dialect"] for r in by_speaker[s]).most_common(1)[0][0]].append(s)
    for d, spk in by_dialect.items():
        n_clips = sum(len(by_speaker[s]) for s in spk)
        taken = 0
        for s in spk:
            if len(spk) > 1 and taken < args.dev_share * n_clips and len(dev_speakers & set(spk)) < len(spk) - 1:
                dev_speakers.add(s)
                taken += len(by_speaker[s])
    train = [r for r in rows if r["speaker"] not in dev_speakers]
    dev = [r for r in rows if r["speaker"] in dev_speakers]
    out = Path(args.manifest).parent
    for name, part in (("train", train), ("dev", dev)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part),
                                           encoding="utf-8")
        print(f"{name}: {len(part)} clips, {len({r['speaker'] for r in part})} speakers, "
              f"{dict(Counter(r['dialect'] for r in part))}")
    lonely = [d for d, spk in by_dialect.items() if len(spk) < 2]
    if lonely:
        print(f"note: {lonely} have a single speaker, so they are train-only; record a second speaker to evaluate them")


def split_by_sentence(rows: list[dict], args) -> None:
    """Dev = a random share of sentences (all their readings). Speakers are seen in training, so the
    dev WER is optimistic; the CSS clips (other speakers) stay the real test. Rows without a group
    (other corpora) are split by speaker as usual."""
    key = [r.get("group") or r["speaker"] for r in rows]
    groups = sorted(set(key))
    random.Random(args.seed).shuffle(groups)
    dev_groups = set(groups[: max(1, int(len(groups) * args.dev_share))])
    parts = {"train": [r for r, k in zip(rows, key) if k not in dev_groups],
             "dev": [r for r, k in zip(rows, key) if k in dev_groups]}
    out = Path(args.manifest).parent
    for name, part in parts.items():
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part),
                                           encoding="utf-8")
        print(f"{name}: {len(part)} clips, {dict(Counter(r['dialect'] for r in part))}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("tsv", "spc", "swissdial"):
        p = sub.add_parser(name)
        p.add_argument("--out", default=str(WORK / "all.jsonl"))
    sub.choices["tsv"].add_argument("--index", required=True)
    sub.choices["tsv"].add_argument("--audio-dir")
    sub.choices["tsv"].add_argument("--audio-col", default="path")
    sub.choices["tsv"].add_argument("--text-col", default="sentence")
    sub.choices["tsv"].add_argument("--dialect-col")
    sub.choices["tsv"].add_argument("--speaker-col")
    sub.choices["tsv"].add_argument("--source", default="corpus")
    sub.choices["tsv"].add_argument("--dialects", nargs="*",
                                    help="keep only these locales, e.g. gsw-BS gsw-VS (or basel wallis)")
    sub.choices["tsv"].add_argument("--limit", type=int)
    sub.choices["spc"].add_argument("--shards", type=int, default=1)
    sub.choices["spc"].add_argument("--max-hours", type=float, default=2.0)
    sub.choices["spc"].add_argument("--min-iou", type=float, default=0.7)
    sub.choices["swissdial"].add_argument("--root", required=True, help="the unpacked data1.1 folder")
    sub.choices["swissdial"].add_argument("--max-per-dialect", type=int, default=2000,
                                          help="balance the dialects (GR has 10k clips, most others 2.7k); 0 = all")
    sub.choices["swissdial"].add_argument("--seed", type=int, default=0)
    sp = sub.add_parser("split")
    sp.add_argument("manifest")
    sp.add_argument("--dev-share", type=float, default=0.1)
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--by", choices=["speaker", "sentence"], default="speaker")
    args = ap.parse_args()

    if args.cmd == "split":
        return split(args)
    guard = Guard()
    rows = {"tsv": from_tsv, "spc": from_spc, "swissdial": from_swissdial}[args.cmd](args, guard)
    guard.report()
    append(Path(args.out), rows)


if __name__ == "__main__":
    main()
