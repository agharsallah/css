# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "torch==2.11.0",
#   "transformers==5.26.0",
#   "peft==0.22.0",
#   "accelerate==1.16.0",
#   "av==19.0.2",
#   "numpy",
#   "ctranslate2==4.9.1",
#   "huggingface_hub>=1.0",
# ]
# ///
"""Runs inside a Hugging Face Job (started by hf_job.py launch): train, export, upload.

1. download the private dataset repo made by `hf_job.py upload` (audio, train/dev lists, code,
   CSS fingerprints for the contamination guard; never the CSS clips)
2. train_lora.py   LoRA on openai/whisper-large-v3
3. export.py       merge + CTranslate2 float16
4. upload          adapter, training log and ct2 model to a private model repo
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download


def run(cmd: list[str], env: dict) -> None:
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-repo", required=True)
    ap.add_argument("--model-repo", required=True)
    ap.add_argument("train_args", nargs=argparse.REMAINDER, help="extra arguments for train_lora.py")
    args = ap.parse_args()

    t0 = time.time()
    api = HfApi()
    data = Path(snapshot_download(args.data_repo, repo_type="dataset", local_dir="/tmp/data"))
    print(f"data ready in {time.time() - t0:.0f}s: {data}", flush=True)
    env = {**os.environ, "GUARD_FILE": str(data / "guard.json"), "PYTHONUNBUFFERED": "1"}
    work = Path("/tmp/work")

    extra = [a for a in args.train_args if a != "--"]
    run([sys.executable, str(data / "code/train_lora.py"), "--train", str(data / "train.jsonl"),
         "--dev", str(data / "dev.jsonl"), "--out", str(work / "lora"), *extra], env)

    # Save the adapter first: if the export fails, the training is not lost (export.py runs anywhere).
    api.create_repo(args.model_repo, private=True, exist_ok=True)
    api.upload_folder(repo_id=args.model_repo, folder_path=str(work / "lora/best"), path_in_repo="adapter",
                      commit_message="LoRA adapter (best dev loss)")
    api.upload_file(repo_id=args.model_repo, path_or_fileobj=str(work / "lora/train_log.jsonl"),
                    path_in_repo="train_log.jsonl")
    print("adapter uploaded", flush=True)

    run([sys.executable, str(data / "code/export.py"), "--adapter", str(work / "lora/best"),
         "--out", str(work / "ct2")], env)
    api.upload_folder(repo_id=args.model_repo, folder_path=str(work / "ct2"), path_in_repo="ct2",
                      commit_message="merged model for faster-whisper (CTranslate2 float16)")
    print(f"uploaded to https://huggingface.co/{args.model_repo} in {time.time() - t0:.0f}s total", flush=True)


if __name__ == "__main__":
    main()
