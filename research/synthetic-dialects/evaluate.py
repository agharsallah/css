"""Score every raw/*.json in a run and write report.md, metrics.json and a line in runs/INDEX.md.

    uv run python evaluate.py                    # latest run
    uv run python evaluate.py --run runs/<ts>

Metrics, per engine and per dialect, synthetic and real clips kept apart:
  * WER / CER after the same normalization as testing-stt (so numbers are comparable)
  * key-term recall: share of the words the bot needs (Franchise, Selbstbehalt, ...) found in the transcript
  * numbers right: share of clips where every number in the reference appears in the transcript
    and no other number does. This is the metric that matters for the calculator.
A synthetic score only counts if the real clips do not get worse: a fix tuned to TTS voices can hurt real callers.
"""

import argparse
from collections import defaultdict
from pathlib import Path

import jiwer

from common import RUNS, load_clips, load_real, norm, numbers, read_json, write_json


def references(data: str = "questions") -> dict:
    refs = {c["id"]: {**c, "source": "synthetic"} for c in load_clips(data)}
    for r in load_real():
        r = dict(r)
        r["dialect"] = "romandie" if r["lang"] == "fr" else r["dialect"]
        refs[r["id"]] = r
    return refs


def clip_scores(ref: dict, hyp: str) -> dict:
    r, h = norm(ref["reference"]), norm(hyp)
    ref_nums, hyp_nums = numbers(ref["reference"]), numbers(hyp)
    return {
        "wer": jiwer.wer(r, h) if h else 1.0,
        "cer": jiwer.cer(r, h) if h else 1.0,
        "terms": sum(norm(t) in h for t in ref["key_terms"]) / len(ref["key_terms"]) if ref["key_terms"] else None,
        "numbers_ok": sorted(ref_nums) == sorted(hyp_nums),
        "ref_numbers": ref_nums, "hyp_numbers": hyp_nums,
    }


def aggregate(ids, refs, texts, per) -> dict | None:
    if not ids:
        return None
    with_terms = [per[i]["terms"] for i in ids if per[i]["terms"] is not None]
    return {
        "n": len(ids),
        "wer": jiwer.wer([norm(refs[i]["reference"]) for i in ids], [norm(texts[i]) for i in ids]),
        "cer": jiwer.cer([norm(refs[i]["reference"]) for i in ids], [norm(texts[i]) for i in ids]),
        "terms": sum(with_terms) / len(with_terms) if with_terms else None,
        "numbers_ok": sum(per[i]["numbers_ok"] for i in ids) / len(ids),
    }


def pct(x, key="wer"):
    return "–" if not x or x.get(key) is None else f"{100 * x[key]:.1f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run")
    args = ap.parse_args()
    if args.run:
        run_dir = Path(args.run)
    else:
        runs = sorted(d for d in RUNS.glob("*") if (d / "raw").is_dir())
        if not runs:
            raise SystemExit("No runs yet. Run transcribe.py first.")
        run_dir = runs[-1]
    files = sorted((run_dir / "raw").glob("*.json"))
    if not files:
        raise SystemExit(f"No transcripts in {run_dir / 'raw'}. Run transcribe.py first.")
    mpath = run_dir / "manifest.json"
    data = read_json(mpath).get("data", "questions") if mpath.exists() else "questions"
    refs = references(data)
    results = {}
    for f in files:
        res = read_json(f)
        texts = {cid: row["text"] for cid, row in res["clips"].items() if cid in refs}
        per = {cid: clip_scores(refs[cid], t) for cid, t in texts.items()}
        groups = defaultdict(list)
        for cid in texts:
            src, lang, dia = refs[cid]["source"], refs[cid]["lang"], refs[cid]["dialect"]
            groups[f"{src}_{lang}"].append(cid)
            groups[f"{src}:{dia}"].append(cid)
            if refs[cid].get("gender"):
                groups[f"{src}_{lang}_{refs[cid]['gender']}"].append(cid)
        results[f.stem] = {"texts": texts, "per": per,
                           "groups": {g: aggregate(ids, refs, texts, per) for g, ids in groups.items()}}

    order = sorted(results, key=lambda k: (results[k]["groups"].get("synthetic_de") or {}).get("wer", 9))
    L = [f"# Synthetic dialect STT run {run_dir.name} ({data})", "",
         "Lower WER is better. *Numbers right* = share of clips where the transcript has exactly the reference's "
         "numbers. Synthetic clips are ElevenLabs voices reading dialect text; *real* are the 10 recorded test clips.",
         "", "| Engine | Synth DE WER | Synth DE numbers right | Synth DE key terms | Synth FR WER | "
         "Real DE WER | Real DE numbers right | Real FR WER |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k in order:
        g = results[k]["groups"]
        L.append(f"| {k} | {pct(g.get('synthetic_de'))} | {pct(g.get('synthetic_de'), 'numbers_ok')} | "
                 f"{pct(g.get('synthetic_de'), 'terms')} | {pct(g.get('synthetic_fr'))} | {pct(g.get('real_de'))} | "
                 f"{pct(g.get('real_de'), 'numbers_ok')} | {pct(g.get('real_fr'))} |")

    synth = [c for c in refs.values() if c["source"] == "synthetic"]
    dialects = list(dict.fromkeys(c["dialect"] for c in synth))
    langs = list(dict.fromkeys(c["lang"] for c in synth))
    L += ["", "## WER per dialect (synthetic)", "", "| Engine | " + " | ".join(dialects) + " |",
          "|---|" + "---:|" * len(dialects)]
    for k in order:
        g = results[k]["groups"]
        L.append(f"| {k} | " + " | ".join(pct(g.get(f"synthetic:{d}")) for d in dialects) + " |")
    if len(langs) > 2:
        L += ["", "## Per language (synthetic): WER / numbers right", "", "| Engine | " + " | ".join(langs) + " |",
              "|---|" + "---:|" * len(langs)]
        for k in order:
            g = results[k]["groups"]
            L.append(f"| {k} | " + " | ".join(f"{pct(g.get(f'synthetic_{x}'))} / "
                                              f"{pct(g.get(f'synthetic_{x}'), 'numbers_ok')}" for x in langs) + " |")

    L += ["", "## Male vs female voices (synthetic)", "",
          "| Engine | DE male WER | DE female WER | DE male numbers right | DE female numbers right | FR male WER | FR female WER |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for k in order:
        g = results[k]["groups"]
        L.append(f"| {k} | {pct(g.get('synthetic_de_m'))} | {pct(g.get('synthetic_de_f'))} | "
                 f"{pct(g.get('synthetic_de_m'), 'numbers_ok')} | {pct(g.get('synthetic_de_f'), 'numbers_ok')} | "
                 f"{pct(g.get('synthetic_fr_m'))} | {pct(g.get('synthetic_fr_f'))} |")

    L += ["", "## Clips with wrong numbers", ""]
    for k in order:
        bad = [(cid, p) for cid, p in results[k]["per"].items() if not p["numbers_ok"]]
        if not bad:
            continue
        L.append(f"**{k}**")
        L.append("")
        for cid, p in bad:
            L.append(f"- `{cid}`: expected {p['ref_numbers']}, got {p['hyp_numbers']}. "
                     f"Transcript: {results[k]['texts'][cid]}")
        L.append("")

    L += ["## All transcripts", ""]
    for cid in sorted({c for r in results.values() for c in r["texts"]}):
        L += [f"### {cid}", "", f"- **Reference:** {refs[cid]['reference']}"]
        for k in order:
            if cid in results[k]["texts"]:
                L.append(f"- **{k}** (WER {100 * results[k]['per'][cid]['wer']:.0f}%): {results[k]['texts'][cid]}")
        L.append("")

    (run_dir / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(run_dir / "metrics.json", {k: {"groups": v["groups"], "per_clip": v["per"]} for k, v in results.items()})
    RUNS.mkdir(exist_ok=True)
    index = RUNS / "INDEX.md"
    head = "# Run index\n\n| Run | Engines | Best synthetic DE WER |\n|---|---|---|\n"
    old = index.read_text(encoding="utf-8").splitlines(keepends=True) if index.exists() else [head]
    best = order[0]
    entry = (f"| [{run_dir.name}]({run_dir.name}/report.md) | {', '.join(order)} | "
             f"{best} {pct(results[best]['groups'].get('synthetic_de'))} |\n")
    index.write_text("".join(l for l in old if f"[{run_dir.name}]" not in l) + entry, encoding="utf-8")
    print("\n".join(L[:6 + len(order)]))
    print(f"\nreport: {run_dir / 'report.md'}")


if __name__ == "__main__":
    main()
