"""Evaluate synthesized clips. Writes into the run folder:

  asr.json            round-trip transcripts (cached; re-running only transcribes new clips)
  metrics.json        per system/dialect: WER vs Standard German meaning, key-term recall, amounts correct, speed
  report.md           tables + every transcript
  listening_test.csv  blind sheet for native speakers (clip ids shuffled; key in listening_key.json)

Round trip: each clip is transcribed with openai/whisper-large-v3 (HF serverless, language=de), the STT
winner from ../testing-stt. Whisper turns Swiss German into Standard German, so the transcript is compared
with the Standard German sentence. This measures INTELLIGIBILITY, not dialect authenticity. Whether it
sounds like real Baseldytsch or Walliser Dialekt needs the listening test.

Usage: uv run python evaluate.py [--run runs/<ts>]
"""

import argparse
import csv
import json
import random
import re
import unicodedata
from pathlib import Path

import env  # noqa: F401
import jiwer
from huggingface_hub import InferenceClient

ROOT = Path(__file__).parent
RUNS = ROOT / "runs"
SPEC = json.loads((ROOT / "sentences.json").read_text())
ASR_MODEL = "openai/whisper-large-v3"
NUM_WORDS = {"zehn": "10", "dreihundert": "300", "tausend": "1000", "eintausend": "1000",
             "dreihundertsiebzig": "370"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).lower().replace("ß", "ss")
    s = re.sub(r"(?<=\d)['’ .](?=\d{3}\b)", "", s)
    s = re.sub(r"[^\w\s%-]", " ", s).replace("-", " ").replace("%", " prozent")
    return re.sub(r"\s+", " ", s).strip()


def numbers(s: str) -> set[str]:
    t = norm(s)
    found = set(re.findall(r"\d+", t))
    found |= {v for k, v in NUM_WORDS.items() if re.search(rf"\b{k}\b", t)}
    return found


def pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run")
    a = ap.parse_args()
    run_dir = Path(a.run) if a.run else sorted(d for d in RUNS.glob("*") if (d / "synth.json").exists())[-1]
    synth = json.loads((run_dir / "synth.json").read_text())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    asr_path = run_dir / "asr.json"
    asr = json.loads(asr_path.read_text()) if asr_path.exists() else {}

    client = InferenceClient(provider="hf-inference")
    for system, rows in synth.items():
        for clip, row in rows.items():
            k = f"{system}/{clip}"
            if k in asr:
                continue
            out = client.automatic_speech_recognition(
                run_dir / row["file"], model=ASR_MODEL,
                extra_body={"generate_kwargs": {"language": "de", "task": "transcribe"}})
            asr[k] = out.text.strip()
            print(f"  {k}: {asr[k]}")
            asr_path.write_text(json.dumps(asr, ensure_ascii=False, indent=2))

    metrics, per_clip = {}, {}
    for system, rows in synth.items():
        for d, dname in SPEC["dialects"].items():
            refs, hyps, terms, nums_ok, rtf = [], [], [], [], []
            for sid, s in SPEC["sentences"].items():
                clip = f"{d}/{sid}"
                if clip not in rows:
                    continue
                hyp = asr[f"{system}/{clip}"]
                refs.append(norm(s["de"]))
                hyps.append(norm(hyp))
                t = norm(hyp)
                terms.append(sum(norm(k) in t for k in s["key_terms"]) / len(s["key_terms"]))
                want = numbers(s["de"])
                if want:
                    nums_ok.append(want <= numbers(hyp))
                rtf.append(rows[clip]["seconds"] / rows[clip]["audio_seconds"])
                per_clip[f"{system}/{clip}"] = {"wer": jiwer.wer(norm(s["de"]), norm(hyp)), "asr": hyp,
                                                "input": rows[clip]["text"]}
            if refs:
                metrics.setdefault(system, {})[d] = {
                    "dialect": dname, "wer": jiwer.wer(refs, hyps), "key_terms": sum(terms) / len(terms),
                    "amounts_correct": sum(nums_ok) / len(nums_ok) if nums_ok else None,
                    "rtf": sum(rtf) / len(rtf), "n": len(refs)}

    (run_dir / "metrics.json").write_text(json.dumps({"summary": metrics, "per_clip": per_clip},
                                                     ensure_ascii=False, indent=2))

    L = [f"# TTS round-trip evaluation — run {run_dir.name}", "",
         f"Git commit `{(manifest['git']['commit'] or '?')[:7]}`{' (uncommitted changes)' if manifest['git']['dirty'] else ''}. "
         f"Each clip was transcribed by `{ASR_MODEL}` and compared with the Standard German meaning. "
         "This measures intelligibility, not dialect authenticity. For that, use `listening_test.csv`.", "",
         "| System | Dialect | Round-trip WER ↓ | Key terms ↑ | Amounts correct ↑ | Synthesis speed (× real time) |",
         "|---|---|---:|---:|---:|---:|"]
    for system, ds in metrics.items():
        for d, m in ds.items():
            L.append(f"| {system} | {m['dialect']} | {pct(m['wer'])} | {pct(m['key_terms'])} | "
                     f"{pct(m['amounts_correct'])} | {1 / m['rtf']:.0f}× |")
    L += ["", "## Transcripts", ""]
    for sid, s in SPEC["sentences"].items():
        L += [f"### {sid}: {s['intent']}", "", f"- **Meaning (de):** {s['de']}"]
        for system in synth:
            for d in SPEC["dialects"]:
                pc = per_clip.get(f"{system}/{d}/{sid}")
                if pc:
                    L.append(f"- **{system}/{d}** ({pct(pc['wer'])}): input «{pc['input']}» → heard «{pc['asr']}»")
        L.append("")
    sysinfo = manifest["systems"]
    L += ["## Systems", ""] + [f"- **{k}:** `{json.dumps({x: y for x, y in v.items() if x != 'voices'}, ensure_ascii=False)}`"
                               for k, v in sysinfo.items()]
    (run_dir / "report.md").write_text("\n".join(L) + "\n")

    # Blind listening sheet: fixed seed so the sheet is reproducible for a run.
    clips = [(system, clip) for system, rows in synth.items() for clip in rows]
    random.Random(run_dir.name).shuffle(clips)
    key, sheet = {}, []
    for i, (system, clip) in enumerate(clips, 1):
        cid = f"c{i:02d}"
        key[cid] = {"system": system, "clip": clip, "file": synth[system][clip]["file"]}
        sheet.append({"clip_id": cid, "file": f"listening/{cid}.wav",
                      "which_dialect (bs/be/vs/lu/other)": "", "naturalness 1-5": "",
                      "dialect_authenticity 1-5": "", "understandable 1-5": "", "comment": ""})
    (run_dir / "listening_key.json").write_text(json.dumps(key, indent=2))
    lst = run_dir / "listening"
    lst.mkdir(exist_ok=True)
    for cid, k in key.items():
        dst = lst / f"{cid}.wav"
        if not dst.exists():
            dst.write_bytes((run_dir / k["file"]).read_bytes())
    with (run_dir / "listening_test.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)

    print("\n".join(L[:6 + sum(len(v) for v in metrics.values())]))
    print(f"\nreport: {run_dir / 'report.md'}")


if __name__ == "__main__":
    main()
