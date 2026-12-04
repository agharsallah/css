"""Deploy, inspect and delete HF Inference Endpoints for the Swiss German fine-tunes.

No inference provider serves these models, so they need dedicated endpoints. THIS COSTS MONEY
(billed per minute while running; scale-to-zero after 15 min idle). Delete them when the run is done.

Usage:
    uv run python endpoints.py deploy            # all four, revision pinned to the current HF commit
    uv run python endpoints.py deploy --only flix
    uv run python endpoints.py status            # state + the export lines run.py needs
    uv run python endpoints.py delete            # delete all endpoints created here

Every action is appended to endpoints.log.jsonl (time, endpoint, model, revision, hardware, state, URL).
Hardware defaults to one NVIDIA T4 on AWS us-east-1. Check `hf endpoints catalog` and the pricing page
if that instance is unavailable in your account.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import env  # noqa: F401  (loads .env before huggingface_hub reads HF_TOKEN)
from huggingface_hub import create_inference_endpoint, get_inference_endpoint, model_info

ROOT = Path(__file__).parent
LOG = ROOT / "endpoints.log.jsonl"

# endpoint name -> (model id, env var read by run.py)
ENDPOINTS = {
    "css-stt-flurin17-whisper": ("Flurin17/whisper-large-v3-turbo-swiss-german", "ENDPOINT_FLURIN17_WHISPER"),
    "css-stt-flix": ("Flix-AI/flix-swissgerman-full", "ENDPOINT_FLIX"),
    "css-stt-matildecs": ("matildecs/whisper-large-stt4sg", "ENDPOINT_MATILDECS"),
    # Needs transformers>=5.4 (CohereAsrForConditionalGeneration). If the default container is older the
    # endpoint fails to start; it then needs a custom image or a handler.py. Kept here so the failure is logged.
    "css-stt-flurin17-cohere": ("Flurin17/cohere-transcribe-swiss-german", "ENDPOINT_FLURIN17_COHERE"),
}
HARDWARE = dict(vendor="aws", region="us-east-1", accelerator="gpu", instance_type="nvidia-t4", instance_size="x1")


def log(event, name, **fields):
    entry = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, "endpoint": name, **fields}
    with LOG.open("a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(json.dumps(entry, ensure_ascii=False))


def selected(only):
    return {k: v for k, v in ENDPOINTS.items() if not only or only in k}


def deploy(only):
    for name, (model_id, _) in selected(only).items():
        rev = model_info(model_id).sha
        try:
            ep = create_inference_endpoint(
                name, repository=model_id, revision=rev, framework="pytorch", task="automatic-speech-recognition",
                min_replica=0, max_replica=1, scale_to_zero_timeout=15, type="authenticated", **HARDWARE,
            )
            log("deploy", name, model_id=model_id, revision=rev, hardware=HARDWARE, state=ep.status)
        except Exception as e:
            log("deploy_failed", name, model_id=model_id, revision=rev, error=str(e))


def status(only):
    exports = []
    for name, (model_id, env) in selected(only).items():
        try:
            ep = get_inference_endpoint(name)
            log("status", name, model_id=model_id, revision=ep.revision, state=ep.status, url=ep.url)
            if ep.url:
                exports.append(f"export {env}={ep.url}")
        except Exception as e:
            print(f"{name}: not found ({type(e).__name__})")
    if exports:
        print("\n# paste into your shell, then run run.py:\n" + "\n".join(exports))


def delete(only):
    for name, (model_id, _) in selected(only).items():
        try:
            get_inference_endpoint(name).delete()
            log("delete", name, model_id=model_id)
        except Exception as e:
            print(f"{name}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["deploy", "status", "delete"])
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    {"deploy": deploy, "status": status, "delete": delete}[a.action](a.only)
