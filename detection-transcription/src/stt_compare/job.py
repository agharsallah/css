"""Compare open-weight Swiss German speech models on the 10 CSS clips, on a Hugging Face GPU.

The models download in seconds there instead of minutes to hours here. The job only transcribes
(remote.py); scoring is done here with the same normalisation as every other WER in this project,
so whisper-large-v3 ("base") must come out at its known 18.3% Swiss German WER: a built-in check.

The CSS clips are already in the private eval repo made by `nemotron_job.py eval`.

  python src/stt_compare/job.py launch [--flavor a10g-large] [--models base flix ...]
  python src/stt_compare/job.py logs
  python src/stt_compare/job.py score            # newest results -> table (+ results/stt_compare.json)
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
STATE = ROOT / "work" / "stt_compare.json"
sys.path.insert(0, str(HERE.parent))


def state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def eval_repo(api) -> str:
    nem = ROOT / "work" / "nemotron.json"
    repo = json.loads(nem.read_text(encoding="utf-8")).get("eval_repo") if nem.exists() else None
    return repo or f"{api.whoami()['name']}/speech-in-nemotron-eval"


def launch(args) -> None:
    from huggingface_hub import HfApi, get_token

    api = HfApi()
    repo = eval_repo(api)
    script_args = ["--data-repo", repo] + (["--models", *args.models] if args.models else [])
    job = api.run_uv_job(str(HERE / "remote.py"), script_args=script_args, flavor=args.flavor,
                         timeout=args.timeout, secrets={"HF_TOKEN": get_token()},
                         name="stt-compare", labels={"project": "speech-in"})
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps({"job_id": job.id, "data_repo": repo}, indent=2), encoding="utf-8")
    print(f"job {job.id} on {args.flavor} (timeout {args.timeout}): https://huggingface.co/jobs/"
          f"{api.whoami()['name']}/{job.id}")


def logs(args) -> None:
    from huggingface_hub import HfApi

    api, job_id = HfApi(), state()["job_id"]
    for line in api.fetch_job_logs(job_id=job_id, follow=True):
        print(line, flush=True)
    print(api.inspect_job(job_id=job_id).status.stage)


def score(args) -> None:
    from huggingface_hub import HfApi, hf_hub_download

    from finetune.evaluate import corpus_wer, score as score_clip
    from speech_in import load_references
    from dialect_id import tag_from_filename

    api = HfApi()
    repo = state().get("data_repo") or eval_repo(api)
    files = sorted(f for f in api.list_repo_files(repo, repo_type="dataset") if f.startswith("results/compare-"))
    if not files:
        sys.exit("no comparison results yet")
    results: dict[str, dict] = {}
    for f in files:  # oldest first: a newer successful run of a model replaces an older one
        for name, r in json.loads(Path(hf_hub_download(repo, f, repo_type="dataset")).read_text(encoding="utf-8"))[
                "results"].items():
            if "texts" in r or name not in results:
                results[name] = r
    nem = ROOT / "results" / "nemotron_css.json"
    if nem.exists():  # earlier run, same clips (Swiss German only: it translates French)
        n = json.loads(nem.read_text(encoding="utf-8"))
        results["nemotron-sg"] = {"model": n["model"], "texts": {f["file"]: f["text"] for f in n["files"]}}

    refs = load_references()
    table = {}
    for name, r in results.items():
        if "texts" not in r:
            table[name] = {"model": r["model"], "error": r.get("error")}
            continue
        per = defaultdict(list)
        for wav, text in r["texts"].items():
            ref = refs[int(wav[:2])]
            per[tag_from_filename(Path(wav)) or "fr-CH"].append(score_clip(ref["ref"], text, ref["lang"]))
        row = {d: corpus_wer(v) for d, v in sorted(per.items())}
        row["Swiss German"] = corpus_wer([x for d, v in per.items() if d.startswith("gsw") for x in v])
        table[name] = {"model": r["model"], "wer": row, "seconds": r.get("seconds")}

    cols = ["Swiss German", "gsw-BS", "gsw-BE", "gsw-LU", "gsw-VS", "fr-CH"]
    pct = lambda v: f"{v:.1%}" if isinstance(v, float) else "–"  # noqa: E731
    print("| model | " + " | ".join(cols) + " |\n|---|" + "---:|" * len(cols))
    for name, t in sorted(table.items(), key=lambda kv: kv[1].get("wer", {}).get("Swiss German") or 9):
        if "error" in t:
            print(f"| {name} | failed: {t['error']} |")
        else:
            print(f"| {name} | " + " | ".join(pct(t["wer"].get(c)) for c in cols) + " |")
    out = ROOT / "results" / "stt_compare.json"
    out.write_text(json.dumps({"source": [f"{repo}/{f}" for f in files], "table": table}, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    print(f"\nwrote {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("launch")
    p.add_argument("--flavor", default="a10g-large")
    p.add_argument("--timeout", default="90m", help="hard stop, caps the cost")
    p.add_argument("--models", nargs="*", help="default: all (base flix gcoli matildecs cohere-sg parakeet-sg)")
    sub.add_parser("logs")
    sub.add_parser("score")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    {"launch": launch, "logs": logs, "score": score}[args.cmd](args)


if __name__ == "__main__":
    main()
