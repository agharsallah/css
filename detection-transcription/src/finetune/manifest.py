"""Build the training manifest: one JSONL line per clip, from any source, with a contamination guard.

    {"audio": "<path to audio>", "text": "<Standard German>", "dialect": "BS", "speaker": "...", "source": "..."}

Sources (each command appends to the manifest given with --out):
  recordings   team recordings made on the test page (/record), read from recordings/manifest.jsonl
  tsv          any corpus with a TSV/CSV index, e.g. STT4SG-350 after you download it
  spc          Swiss Parliaments Corpus from Hugging Face (Bernese parliament speech; for smoke tests)

Then `split` writes train.jsonl / dev.jsonl with no speaker in both.

GUARD: the 10 CSS test clips are the held-out benchmark. Every clip is refused if its audio is
byte-identical to data/*.wav, or if its text is a near copy (similarity >= 0.85) of any sentence of
the CSS questions in data/data_description.md. Training on them would make the WER meaningless.

Usage:
  python src/finetune/manifest.py recordings --out work/all.jsonl
  python src/finetune/manifest.py tsv --index D:/stt4sg/train.tsv --audio-dir D:/stt4sg/clips \\
      --audio-col path --text-col sentence --dialect-col dialect_region --speaker-col client_id --out work/all.jsonl
  python src/finetune/manifest.py spc --shards 1 --max-hours 2 --out work/all.jsonl
  python src/finetune/manifest.py split work/all.jsonl --dev-share 0.1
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

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RECORDINGS = ROOT / "recordings"
WORK = ROOT / "work"
TEXT_SIMILARITY_LIMIT = 0.85

# Region names as corpora write them -> our dialect tags (dialect_id.py).
DIALECT_ALIASES = {
    "bs": "BS", "basel": "BS", "baselstadt": "BS", "basellandschaft": "BS", "bl": "BS", "nordwestschweiz": "BS",
    "be": "BE", "bern": "BE", "fr": "BE",
    "vs": "VS", "wallis": "VS", "valais": "VS",
    "is": "IS", "innerschweiz": "IS", "zentralschweiz": "IS", "lu": "IS", "zg": "IS", "sz": "IS", "ur": "IS",
    "ow": "IS", "nw": "IS",
    "zh": "ZH", "zurich": "ZH", "zürich": "ZH",
    "ag": "AG", "aargau": "AG", "sg": "OST", "ostschweiz": "OST", "tg": "OST", "ar": "OST", "ai": "OST",
    "gr": "GR", "graubünden": "GR", "graubunden": "GR",
}


def dialect_tag(value: str | None) -> str:
    v = (value or "").strip().lower().replace(" ", "").replace("-", "")
    return DIALECT_ALIASES.get(v, v.upper() or "CH-DE")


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


def from_recordings(args, guard: Guard) -> list[dict]:
    index = RECORDINGS / "manifest.jsonl"
    if not index.exists():
        sys.exit(f"no recordings yet ({index}); record some on http://127.0.0.1:8001/record")
    rows = []
    for line in index.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        path = RECORDINGS / r["audio"]
        if path.exists() and r.get("consent") and guard.ok(path, r["text"]):
            rows.append({"audio": str(path), "text": r["text"], "dialect": r["dialect"],
                         "speaker": f"team-{r['speaker']}", "source": "team"})
    return rows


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
            dialect = dialect_tag(r.get(args.dialect_col)) if args.dialect_col else "CH-DE"
            if args.dialects and dialect not in args.dialects:
                continue
            if text and guard.ok(path, text):
                rows.append({"audio": str(path), "text": text, "dialect": dialect,
                             "speaker": f"{args.source}-{r.get(args.speaker_col, '') if args.speaker_col else ''}",
                             "source": args.source})
            if args.limit and len(rows) >= args.limit:
                break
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
            rows.append({"audio": str(path), "text": r["sentence"], "dialect": "BE",
                         "speaker": f"spc-{r['client_id']}", "source": "spc"})
            seconds += dur
            if seconds >= args.max_hours * 3600:
                print(f"  reached {args.max_hours} h")
                return rows
    return rows


def split(args) -> None:
    rows = [json.loads(line) for line in Path(args.manifest).read_text(encoding="utf-8").splitlines() if line.strip()]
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("recordings", "tsv", "spc"):
        p = sub.add_parser(name)
        p.add_argument("--out", default=str(WORK / "all.jsonl"))
    sub.choices["tsv"].add_argument("--index", required=True)
    sub.choices["tsv"].add_argument("--audio-dir")
    sub.choices["tsv"].add_argument("--audio-col", default="path")
    sub.choices["tsv"].add_argument("--text-col", default="sentence")
    sub.choices["tsv"].add_argument("--dialect-col")
    sub.choices["tsv"].add_argument("--speaker-col")
    sub.choices["tsv"].add_argument("--source", default="corpus")
    sub.choices["tsv"].add_argument("--dialects", nargs="*", help="keep only these tags, e.g. BS VS")
    sub.choices["tsv"].add_argument("--limit", type=int)
    sub.choices["spc"].add_argument("--shards", type=int, default=1)
    sub.choices["spc"].add_argument("--max-hours", type=float, default=2.0)
    sub.choices["spc"].add_argument("--min-iou", type=float, default=0.7)
    sp = sub.add_parser("split")
    sp.add_argument("manifest")
    sp.add_argument("--dev-share", type=float, default=0.1)
    sp.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    if args.cmd == "split":
        return split(args)
    guard = Guard()
    rows = {"recordings": from_recordings, "tsv": from_tsv, "spc": from_spc}[args.cmd](args, guard)
    guard.report()
    append(Path(args.out), rows)


if __name__ == "__main__":
    main()
