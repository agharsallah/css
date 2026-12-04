"""Compare speech models on three sets, the way a fine-tune must be judged:

  dev   held-out speakers from your training sources, WER per dialect. The target dialect should
        improve and the others must not get worse.
  CSS   the 10 challenge clips (never trained on). WER per dialect plus language ID: a fine-tune that
        forgets French or mislabels the language is rejected.

It evaluates the model Speech-in is configured with (STT_MODEL_DIR, default the base model), saves
results/<name>.json, and prints a table with every earlier result so base vs. fine-tune sit side by side.

Usage (runtime venv):
  python src/finetune/evaluate.py --dev work/dev.jsonl                      # base model
  $env:STT_MODEL_DIR="models/whisper-large-v3-ch"; python src/finetune/evaluate.py --dev work/dev.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import jiwer  # noqa: E402
from dialect_id import tag_from_filename  # noqa: E402
from css_config.locales import for_language  # noqa: E402
from speech_in import DATA, MODEL_CT2, ROOT, SpeechIn, load_audio, load_references, normalize  # noqa: E402

RESULTS = ROOT / "results"


def corpus_wer(rows: list[dict]) -> float | None:
    n = sum(r["ref_words"] for r in rows)
    return round(sum(r["errors"] for r in rows) / n, 4) if n else None


def score(ref: str, hyp: str, lang: str) -> dict:
    m = jiwer.process_words(normalize(ref, lang), normalize(hyp, lang))
    return {"errors": m.substitutions + m.deletions + m.insertions, "ref_words": m.hits + m.substitutions + m.deletions}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dev", help="dev.jsonl from manifest.py split")
    ap.add_argument("--max-dev", type=int, default=400, help="cap on dev clips (they are transcribed one by one)")
    ap.add_argument("--name", default=Path(MODEL_CT2).name, help="label for this model in the table")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    speech = SpeechIn()
    result = {"model": args.name, "model_dir": MODEL_CT2}

    if args.dev:
        rows = [json.loads(x) for x in Path(args.dev).read_text(encoding="utf-8").splitlines() if x.strip()]
        per = defaultdict(list)
        rows = random.Random(0).sample(rows, min(args.max_dev, len(rows)))  # every dialect, same clips each run
        for i, r in enumerate(rows):
            text, _, _ = speech.transcribe(load_audio(r["audio"]), "de")
            per[r["dialect"]].append(score(r["text"], text, "de"))
            if i % 50 == 0:
                print(f"dev {i}/{min(len(rows), args.max_dev)}", flush=True)
        result["dev_wer"] = {d: corpus_wer(v) for d, v in sorted(per.items())}
        result["dev_wer"]["ALL"] = corpus_wer([x for v in per.values() for x in v])

    refs = load_references()
    css, lid_ok = defaultdict(list), 0
    for wav in sorted(DATA.glob("*.wav")):
        ref = refs[int(wav.name[:2])]
        res = speech.process(wav)
        lid_ok += res.language == ref["lang"]
        tag = tag_from_filename(wav) or for_language(ref["lang"])
        css[tag].append(score(ref["ref"], res.transcript, ref["lang"]))
    result["css_wer"] = {d: corpus_wer(v) for d, v in sorted(css.items())}
    result["css_wer"]["DE"] = corpus_wer([x for d, v in css.items() if d.startswith("gsw") for x in v])
    result["css_wer"]["ALL"] = corpus_wer([x for v in css.values() for x in v])
    result["css_lid_accuracy"] = lid_ok / sum(len(v) for v in css.values())

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{args.name}.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"wrote {out}\n")

    table = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RESULTS.glob("*.json"))]
    table = [t for t in table if "css_wer" in t]  # other result files (e.g. nemotron_css.json) have their own format
    keys = sorted({f"dev {k}" for t in table for k in t.get("dev_wer", {})} | {f"CSS {k}" for t in table for k in t["css_wer"]})
    pct = lambda v: f"{v:.1%}" if isinstance(v, float) else "–"  # noqa: E731
    print("| WER | " + " | ".join(t["model"] for t in table) + " |")
    print("|---|" + "---:|" * len(table))
    for k in keys:
        part, name = k.split(" ", 1)
        src = "dev_wer" if part == "dev" else "css_wer"
        print(f"| {k} | " + " | ".join(pct(t.get(src, {}).get(name)) for t in table) + " |")
    print("| CSS language ID | " + " | ".join(f"{t['css_lid_accuracy']:.0%}" for t in table) + " |")


if __name__ == "__main__":
    main()
