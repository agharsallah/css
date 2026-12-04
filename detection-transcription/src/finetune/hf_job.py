"""Run the fine-tune on a Hugging Face GPU (Jobs, paid from your HF credits) instead of this laptop.

  upload   train/dev clips + training code -> PRIVATE dataset repo. The CSS clips never leave this
           machine: only their fingerprints (hashes + question sentences) go up, for the guard.
  launch   start a GPU job: train -> merge -> convert -> PRIVATE model repo. --timeout caps the cost.
  status   list your jobs;  logs JOB_ID  follow one;  cancel JOB_ID  stop one
  fetch    download the finished model to models/whisper-large-v3-ch (+ adapter and log to work/)

Needs `hf auth login` once (a token with write access). Usage (training venv):
  python src/finetune/hf_job.py upload --train work/train.jsonl --dev work/dev.jsonl
  python src/finetune/hf_job.py launch --flavor a10g-large --timeout 3h
  python src/finetune/hf_job.py logs            # last launched job
  python src/finetune/hf_job.py fetch
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from huggingface_hub import HfApi, get_token, snapshot_download

sys.path.insert(0, str(Path(__file__).resolve().parent))
from manifest import ROOT, WORK, Guard  # noqa: E402

HERE = Path(__file__).resolve().parent
STATE = WORK / "hf_job.json"
STAGE = WORK / "hf_upload"
# Per-GPU defaults for train_lora.py (effective batch 16 everywhere).
FLAVOR_ARGS = {"a10g": ["--batch", "8", "--accum", "2"], "l4": ["--batch", "8", "--accum", "2"],
               "l40s": ["--batch", "16", "--accum", "1"], "a100": ["--batch", "16", "--accum", "1"],
               "h200": ["--batch", "16", "--accum", "1"], "rtx-pro": ["--batch", "16", "--accum", "1"]}


def state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(**kw) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({**state(), **kw}, indent=2), encoding="utf-8")


def api_user() -> tuple[HfApi, str]:
    if not get_token():
        sys.exit("not logged in to Hugging Face: run `hf auth login` (token with write access) first")
    api = HfApi()
    return api, api.whoami()["name"]


def upload(args) -> None:
    guard = Guard()
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "audio").mkdir(parents=True)
    (STAGE / "code").mkdir()
    total = 0
    for split in ("train", "dev"):
        src = Path(getattr(args, split))
        out = []
        for line in src.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            path = Path(r["audio"]) if Path(r["audio"]).is_absolute() else src.resolve().parent / r["audio"]
            if not guard.ok(path, r["text"]):
                continue
            name = hashlib.sha1(str(path).encode()).hexdigest()[:16] + path.suffix
            dest = STAGE / "audio" / name[0] / name  # 16 subfolders: HF allows 10k files per folder
            dest.parent.mkdir(exist_ok=True)
            try:
                os.link(path, dest)  # no copy when on the same drive
            except OSError:
                shutil.copy2(path, dest)
            total += dest.stat().st_size
            out.append({"audio": f"audio/{name[0]}/{name}", "text": r["text"], "dialect": r["dialect"],
                        "speaker": r["speaker"], "source": r.get("source", "")})
        (STAGE / f"{split}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out),
                                              encoding="utf-8")
        print(f"{split}: {len(out)} clips")
    guard.report()
    guard.save(STAGE / "guard.json")
    for f in ("train_lora.py", "manifest.py", "export.py"):
        shutil.copy2(HERE / f, STAGE / "code" / f)
    (STAGE / "README.md").write_text(
        "---\nlicense: other\n---\n# Private training data for the Speech-in fine-tune\n\n"
        "Contains recordings made with speaker consent. Do not make this repository public.\n",
        encoding="utf-8")
    print(f"staged {total / 1e6:.0f} MB in {STAGE}")
    if args.dry_run:
        return

    api, user = api_user()
    repo = args.repo or f"{user}/swiss-german-asr-data"
    api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
    if not api.repo_info(repo, repo_type="dataset").private:
        sys.exit(f"{repo} exists and is PUBLIC; refusing to upload voices to it. Use another --repo.")
    # One commit per audio subfolder (a few hundred MB each), then the lists and code.
    for sub in sorted(p for p in (STAGE / "audio").iterdir() if p.is_dir()):
        print(f"  uploading audio/{sub.name}/ ({len(list(sub.iterdir()))} files)", flush=True)
        api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=str(sub), path_in_repo=f"audio/{sub.name}",
                          commit_message=f"audio/{sub.name}")
    api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=str(STAGE), ignore_patterns=["audio/**"],
                      commit_message="train/dev lists, code and guard fingerprints")
    save_state(data_repo=repo)
    print(f"uploaded to https://huggingface.co/datasets/{repo} (private)")


def launch(args) -> None:
    api, user = api_user()
    data_repo = args.data_repo or state().get("data_repo")
    if not data_repo:
        sys.exit("no dataset repo: run `upload` first or pass --data-repo")
    model_repo = args.model_repo or f"{user}/whisper-large-v3-ch-lora"
    family = next((k for k in FLAVOR_ARGS if args.flavor.startswith(k)), None)
    train_args = (FLAVOR_ARGS.get(family, []) if not args.train_args else []) + [a for a in args.train_args if a != "--"]
    job = api.run_uv_job(
        str(HERE / "remote_train.py"),
        script_args=["--data-repo", data_repo, "--model-repo", model_repo, "--", *train_args],
        flavor=args.flavor, timeout=args.timeout, secrets={"HF_TOKEN": get_token()},
        name="whisper-ch-lora", labels={"project": "speech-in"},
    )
    save_state(job_id=job.id, model_repo=model_repo, flavor=args.flavor)
    print(f"job {job.id} started on {args.flavor} (timeout {args.timeout})")
    print(f"  follow: python src/finetune/hf_job.py logs     web: {getattr(job, 'url', '')}")
    print(f"  result: https://huggingface.co/{model_repo} (private)")


def logs(args) -> None:
    api, _ = api_user()
    job_id = args.job_id or state().get("job_id")
    for line in api.fetch_job_logs(job_id=job_id, follow=True):
        print(line, flush=True)
    print(f"job {job_id}: {api.inspect_job(job_id=job_id).status.stage}")


def status(args) -> None:
    api, _ = api_user()
    for j in api.list_jobs():
        print(f"{j.id}  {j.status.stage:10s}  {j.flavor or '':12s}  {j.created_at:%Y-%m-%d %H:%M}  "
              f"{(j.labels or {}).get('project', '')}")


def cancel(args) -> None:
    api, _ = api_user()
    job_id = args.job_id or state().get("job_id")
    api.cancel_job(job_id=job_id)
    print(f"cancelled {job_id}")


def fetch(args) -> None:
    api_user()
    repo = args.model_repo or state().get("model_repo")
    tmp = Path(snapshot_download(repo, local_dir=str(WORK / "hf_model")))
    out = ROOT / args.out
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(tmp / "ct2", out)
    print(f"model -> {out}\nadapter + train_log -> {tmp}")
    print(f'next: $env:STT_MODEL_DIR="{args.out}"; python src/dialect_id.py train work/dialect.jsonl; '
          f"python src/finetune/evaluate.py --dev work/dev.jsonl --name finetuned")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("upload")
    p.add_argument("--train", default=str(WORK / "train.jsonl"))
    p.add_argument("--dev", default=str(WORK / "dev.jsonl"))
    p.add_argument("--repo", help="dataset repo (default <you>/swiss-german-asr-data, private)")
    p.add_argument("--dry-run", action="store_true", help="stage only, upload nothing")
    p = sub.add_parser("launch")
    p.add_argument("--flavor", default="a10g-large", help="a10g-large (24 GB), l40sx1 (48 GB), a100-large (80 GB) ...")
    p.add_argument("--timeout", default="3h", help="hard stop, caps the cost")
    p.add_argument("--data-repo")
    p.add_argument("--model-repo", help="default <you>/whisper-large-v3-ch-lora (private)")
    p.add_argument("train_args", nargs=argparse.REMAINDER, help="after --: extra train_lora.py arguments")
    for name in ("logs", "cancel"):
        p = sub.add_parser(name)
        p.add_argument("job_id", nargs="?")
    sub.add_parser("status")
    p = sub.add_parser("fetch")
    p.add_argument("--model-repo")
    p.add_argument("--out", default="models/whisper-large-v3-ch")
    args = ap.parse_args()
    {"upload": upload, "launch": launch, "logs": logs, "status": status, "cancel": cancel, "fetch": fetch}[args.cmd](args)


if __name__ == "__main__":
    main()
