"""Run Flurin17/nemotron-3.5-transcribe-swiss-german on a Hugging Face GPU (Jobs, paid from HF credits).

The model needs an 80 GB+ GPU and vLLM with NVIDIA's NeMo Speech plugin (Linux), so it cannot run on
this laptop. It only transcribes Swiss German, so whisper-large-v3 keeps language ID, dialect ID and
French in Speech-in. Licence: CC-BY-NC-4.0, so not for commercial or production use.

  eval     upload the CSS clips (and optionally dev clips) to a PRIVATE dataset repo, transcribe them
           once on the GPU. Inference only, nothing is trained on them.
  results  fetch the transcripts and score them like speech_in.py --eval, next to whisper-large-v3
  serve    start a private live endpoint for Speech-in (https://<job>--8000.hf.jobs, needs your HF token)
  stop     cancel the running job;  status  list jobs;  logs  follow the last job

Usage (runtime venv, after `hf auth login`):
  python src/nemotron_job.py eval                     # about 20-40 min incl. setup, then:
  python src/nemotron_job.py results
  python src/nemotron_job.py serve --timeout 2h --wait   # then (re)start python src/server.py
  python src/nemotron_job.py stop
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from pathlib import Path

from huggingface_hub import HfApi, get_token, snapshot_download

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STATE = ROOT / "work" / "nemotron.json"
REMOTE = Path(__file__).resolve().parent / "nemotron" / "remote.py"
IMAGE = "nvidia/cuda:12.8.1-cudnn-devel-ubuntu24.04"
NEMO_COMMIT = "7b05f096d54db47078fd1569a54d1f3ba4a4c51f"  # the revision the model card was tested with

# The model card's tested install path (NeMo Speech + vLLM plugin), then our remote.py.
SETUP = f"""set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq git curl ca-certificates libsndfile1 ffmpeg python3-dev build-essential ninja-build >/dev/null
# python3-dev: Triton builds a C helper against Python.h at start-up.
# ninja + CUDA_HOME: FlashInfer compiles kernels on first use (the image ships nvcc in /usr/local/cuda).
export CUDA_HOME=/usr/local/cuda PATH="/usr/local/cuda/bin:$PATH"
# Greedy decoding needs no FlashInfer top-k/top-p sampler; skip it so nothing is compiled for it.
export VLLM_USE_FLASHINFER_SAMPLER=0
curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null && export PATH="$HOME/.local/bin:$PATH"
echo "== installing NeMo Speech + vLLM ($(date +%T))"
git clone -q https://github.com/NVIDIA-NeMo/Speech.git /opt/nemo-speech && cd /opt/nemo-speech && git checkout -q {NEMO_COMMIT}
uv venv -q --python 3.13 .venv
UV_PROJECT_ENVIRONMENT=$PWD/.venv uv sync -q --extra asr --extra vllm --locked --no-install-project
uv pip install -q --python .venv/bin/python --no-deps -e .
uv pip install -q --python .venv/bin/python --no-deps av==19.0.2
echo "$REMOTE_PY" | base64 -d > /opt/remote.py
echo "== setup done ($(date +%T))"
exec .venv/bin/python /opt/remote.py"""


def state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(**kw) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({**state(), **kw}, indent=2), encoding="utf-8")


def api_user() -> tuple[HfApi, str]:
    if not get_token():
        sys.exit("not logged in to Hugging Face: run `hf auth login` first")
    api = HfApi()
    return api, api.whoami()["name"]


def start(api: HfApi, mode_args: list[str], flavor: str, timeout: str, expose: list[int] | None) -> str:
    job = api.run_job(
        image=IMAGE, command=["bash", "-c", SETUP + " " + " ".join(mode_args)],
        env={"REMOTE_PY": base64.b64encode(REMOTE.read_bytes()).decode(), "HF_HUB_ENABLE_HF_TRANSFER": "0"},
        secrets={"HF_TOKEN": get_token()}, flavor=flavor, timeout=timeout, expose=expose,
        name=f"nemotron-{mode_args[0]}", labels={"project": "speech-in"},
    )
    save_state(job_id=job.id, mode=mode_args[0], flavor=flavor)
    print(f"job {job.id} started on {flavor} (timeout {timeout}); follow with: python src/nemotron_job.py logs")
    return job.id


def eval_(args) -> None:
    api, user = api_user()
    repo = args.repo or f"{user}/speech-in-nemotron-eval"
    api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
    if not api.repo_info(repo, repo_type="dataset").private:
        sys.exit(f"{repo} is PUBLIC; refusing to upload the test clips to it")
    api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=str(DATA), path_in_repo="css",
                      allow_patterns=["*.wav"], commit_message="CSS test clips (inference only)")
    if args.dev:
        rows = [json.loads(x) for x in Path(args.dev).read_text(encoding="utf-8").splitlines() if x.strip()]
        rows = rows[: args.max_dev]
        for i, r in enumerate(rows):
            api.upload_file(repo_id=repo, repo_type="dataset", path_or_fileobj=r["audio"],
                            path_in_repo=f"dev/{i:05d}.wav")
        (ROOT / "work").mkdir(exist_ok=True)
        (ROOT / "work" / "nemotron_dev_index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        print(f"uploaded {len(rows)} dev clips")
    save_state(eval_repo=repo)
    start(api, ["batch", "--data-repo", repo], args.flavor, args.timeout, None)


def results(args) -> None:
    import jiwer
    from dialect_id import tag_from_filename
    from speech_in import load_references, normalize

    api, user = api_user()
    repo = state().get("eval_repo") or f"{user}/speech-in-nemotron-eval"
    files = sorted(f for f in api.list_repo_files(repo, repo_type="dataset") if f.startswith("results/"))
    if not files:
        sys.exit("no results yet: is the eval job finished? (python src/nemotron_job.py logs)")
    local = Path(snapshot_download(repo, repo_type="dataset", allow_patterns=[files[-1]]))
    res = json.loads((local / files[-1]).read_text(encoding="utf-8"))["files"]

    refs = load_references()
    whisper = {}
    wfile = ROOT / "wer_results_speech_in.json"
    if wfile.exists():
        whisper = {r["file"]: r for r in json.loads(wfile.read_text(encoding="utf-8"))["files"]}

    def acc(rows, key):
        n = sum(r[key + "_n"] for r in rows)
        return sum(r[key + "_e"] for r in rows) / n if n else None

    rows = []
    print(f"{'clip':28s} {'whisper':>8s} {'nemotron':>9s}")
    for name, out in sorted(res.items()):
        if not name.startswith("css/"):
            continue
        f = name.split("/", 1)[1]
        ref = refs[int(f[:2])]
        if ref["lang"] != "de":
            continue  # Nemotron is Swiss German only; French stays with whisper
        m = jiwer.process_words(normalize(ref["ref"], "de"), normalize(out["text"], "de"))
        row = {"file": f, "dialect": tag_from_filename(Path(f)), "text": out["text"],
               "n_e": m.substitutions + m.deletions + m.insertions, "n_n": m.hits + m.substitutions + m.deletions}
        w = whisper.get(f)
        if w:
            row.update(w_e=w["errors"], w_n=w["ref_words"])
        rows.append(row)
        ws = f"{w['wer']:.1%}" if w else "–"
        print(f"{f:28s} {ws:>8s} {row['n_e'] / row['n_n']:>9.1%}\n    {out['text']}")
    print()
    for d in sorted({r["dialect"] for r in rows}) + ["ALL"]:
        sel = [r for r in rows if d == "ALL" or r["dialect"] == d]
        w = acc([r for r in sel if "w_n" in r], "w")
        print(f"{d:4s} Swiss German WER  whisper {w:.1%}  nemotron {acc(sel, 'n'):.1%}" if w is not None
              else f"{d:4s} nemotron {acc(sel, 'n'):.1%}")

    dev_index = ROOT / "work" / "nemotron_dev_index.json"
    if dev_index.exists():
        dev = json.loads(dev_index.read_text(encoding="utf-8"))
        e = n = 0
        for i, r in enumerate(dev):
            out = res.get(f"dev/{i:05d}.wav")
            if out:
                m = jiwer.process_words(normalize(r["text"], "de"), normalize(out["text"], "de"))
                e += m.substitutions + m.deletions + m.insertions
                n += m.hits + m.substitutions + m.deletions
        if n:
            print(f"dev  nemotron WER {e / n:.1%} on {len(dev)} clips (compare: python src/finetune/evaluate.py)")
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "nemotron_css.json").write_text(json.dumps(
        {"model": "Flurin17/nemotron-3.5-transcribe-swiss-german", "css_de_wer": acc(rows, "n"),
         "files": [{k: v for k, v in r.items() if not k.startswith("w_")} for r in rows]},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote results/nemotron_css.json")


def serve(args) -> None:
    api, _ = api_user()
    job_id = start(api, ["serve", "--port", "8000"], args.flavor, args.timeout, [8000])
    url = f"https://{job_id}--8000.hf.jobs"
    save_state(url=url)
    print(f"endpoint (private, HF token): {url}")
    if not args.wait:
        return
    import urllib.request

    print("waiting for the model to load (setup + 67 GB download, often 15-30 min) ...")
    while True:
        stage = api.inspect_job(job_id=job_id).status.stage
        if stage in ("ERROR", "CANCELED", "COMPLETED", "DELETED"):
            sys.exit(f"job ended: {stage}; see python src/nemotron_job.py logs")
        try:
            req = urllib.request.Request(url + "/health", headers={"Authorization": f"Bearer {get_token()}"})
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status == 200:
                    print("READY: (re)start python src/server.py; Swiss German now goes to Nemotron")
                    return
        except Exception:
            pass
        time.sleep(30)


def stop(args) -> None:
    api, _ = api_user()
    job_id = args.job_id or state().get("job_id")
    api.cancel_job(job_id=job_id)
    st = state()
    if st.get("job_id") == job_id and st.pop("url", None):
        STATE.write_text(json.dumps(st, indent=2), encoding="utf-8")  # Speech-in falls back to whisper
    print(f"cancelled {job_id}; Swiss German now uses whisper until the next `serve`")


def status(args) -> None:
    api, _ = api_user()
    for j in api.list_jobs():
        print(f"{j.id}  {j.status.stage:10s}  {j.flavor or '':10s}  {j.created_at:%Y-%m-%d %H:%M}  "
              f"{(j.labels or {}).get('project', '')}")


def logs(args) -> None:
    api, _ = api_user()
    job_id = args.job_id or state().get("job_id")
    for line in api.fetch_job_logs(job_id=job_id, follow=True):
        print(line, flush=True)
    print(f"job {job_id}: {api.inspect_job(job_id=job_id).status.stage}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("eval")
    p.add_argument("--repo", help="private dataset repo (default <you>/speech-in-nemotron-eval)")
    p.add_argument("--dev", help="also transcribe clips from a dev.jsonl (finetune/manifest.py split)")
    p.add_argument("--max-dev", type=int, default=200)
    p.add_argument("--flavor", default="h200", help="needs 80 GB+: h200 (141 GB), a100-large (80 GB, untested)")
    p.add_argument("--timeout", default="1h")
    p = sub.add_parser("serve")
    p.add_argument("--flavor", default="h200")
    p.add_argument("--timeout", default="2h", help="hard stop: the GPU is billed while it runs")
    p.add_argument("--wait", action="store_true", help="wait until the endpoint answers")
    sub.add_parser("results")
    sub.add_parser("status")
    for name in ("stop", "logs"):
        p = sub.add_parser(name)
        p.add_argument("job_id", nargs="?")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    {"eval": eval_, "results": results, "serve": serve, "stop": stop, "status": status, "logs": logs}[args.cmd](args)


if __name__ == "__main__":
    main()
