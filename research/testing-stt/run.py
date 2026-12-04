"""Transcribe the 10 test clips with each candidate STT model on Hugging Face (remote, nothing downloaded).

Two kinds of models:
  * serverless: base Whisper models served by HF inference providers. Only needs a token.
  * endpoint:   Swiss German fine-tunes, which no provider serves. Deploy them as Inference
                Endpoints first (see endpoints.py), then put each URL in the env var listed below.

Auth: `hf auth login` once, or export HF_TOKEN=...

Every run gets its own folder, runs/<UTC timestamp>/, holding:
    manifest.json   git commit, exact HF model revisions, request parameters, library versions,
                    SHA-256 of every audio file and of references.json
    raw/<model>.json  every transcript with timing and whether the language was forced
    run.log         console output
evaluate.py then adds report.md and metrics.json to the same folder and a line to runs/INDEX.md.

Usage:
    uv run python run.py                          # new run, every reachable model
    uv run python run.py --only flix              # new run, models whose key contains "flix"
    uv run python run.py --run runs/<ts>          # add missing models to an existing run
"""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import env  # noqa: F401  (loads .env before huggingface_hub reads HF_TOKEN)
from huggingface_hub import InferenceClient, model_info
from huggingface_hub.errors import HfHubHTTPError

ROOT = Path(__file__).parent
DATA = ROOT.parent / "input-data" / "data"
RUNS = ROOT / "runs"
REFS = json.loads((ROOT / "references.json").read_text())
CLIPS = sorted(k for k in REFS if not k.startswith("_"))

# key -> (hf model id, "serverless" or the env var holding the endpoint URL)
MODELS = {
    "whisper-large-v3": ("openai/whisper-large-v3", "serverless"),
    "whisper-large-v3-turbo": ("openai/whisper-large-v3-turbo", "serverless"),
    "flurin17-whisper-turbo-sg": ("Flurin17/whisper-large-v3-turbo-swiss-german", "ENDPOINT_FLURIN17_WHISPER"),
    "flix-swissgerman-full": ("Flix-AI/flix-swissgerman-full", "ENDPOINT_FLIX"),
    "matildecs-whisper-large-stt4sg": ("matildecs/whisper-large-stt4sg", "ENDPOINT_MATILDECS"),
    "flurin17-cohere-transcribe-sg": ("Flurin17/cohere-transcribe-swiss-german", "ENDPOINT_FLURIN17_COHERE"),
}


def client_for(model_id, target):
    if target == "serverless":
        # hf-inference runs the transformers pipeline, so generate_kwargs (language) are honoured.
        return InferenceClient(provider="hf-inference"), model_id
    url = os.environ.get(target)
    if not url:
        return None, None
    return InferenceClient(), url


def request_params(lang):
    # Force the language and the transcribe task. Without this, Whisper may translate or guess the language.
    # The client nests extra_body under "parameters" itself, and needs a file path to set the content type.
    return {"generate_kwargs": {"language": lang, "task": "transcribe"}}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def write_manifest(run_dir: Path, selected):
    revisions = {}
    for key, (model_id, target) in selected.items():
        try:
            info = model_info(model_id)  # metadata only, no weights
            revisions[key] = {"model_id": model_id, "revision": info.sha, "backend": target,
                              "endpoint_url": os.environ.get(target) if target != "serverless" else None}
        except Exception as e:
            revisions[key] = {"model_id": model_id, "revision": None, "backend": target, "error": str(e)}
    manifest = {
        "run_id": run_dir.name,
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": " ".join(sys.argv),
        "git": {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--", "."))},
        "env": {"python": platform.python_version(), "platform": platform.platform(),
                "huggingface_hub": version("huggingface_hub"), "jiwer": version("jiwer")},
        "models": revisions,
        "request_params_template": request_params("<lang from references.json>"),
        "references": {"file": "references.json", "sha256": sha256(ROOT / "references.json")},
        "audio": {c: {"file": f"input-data/data/{c}.wav", "sha256": sha256(DATA / f"{c}.wav")} for c in CLIPS},
    }
    path = run_dir / "manifest.json"
    if path.exists():  # resuming: keep the original manifest, record the extra invocation
        old = json.loads(path.read_text())
        old.setdefault("resumed", []).append({k: manifest[k] for k in ("started_utc", "command", "git", "models")})
        manifest = old
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))


def transcribe(client, model, clip, lang):
    audio = DATA / f"{clip}.wav"
    params = request_params(lang)
    try:
        return client.automatic_speech_recognition(audio, model=model, extra_body=params).text.strip(), True
    except HfHubHTTPError as e:
        # Some servers reject generate_kwargs; fall back to the model's defaults and record that.
        if e.response is not None and e.response.status_code in (400, 422):
            return client.automatic_speech_recognition(audio, model=model).text.strip(), False
        raise


def run_model(key, model_id, target):
    client, model = client_for(model_id, target)
    if client is None:
        print(f"skip {key}: set {target} to its Inference Endpoint URL (see endpoints.py)")
        return None
    print(f"\n=== {key} ({model_id}) via {'serverless' if target == 'serverless' else 'endpoint'}")
    rows = {}
    for clip in CLIPS:
        lang = REFS[clip]["lang"]  # language given, as if the UI or a language-ID step set it
        t = time.time()
        for attempt in range(4):  # cold starts on scale-to-zero endpoints return 503 for a while
            try:
                text, forced = transcribe(client, model, clip, lang)
                break
            except HfHubHTTPError as e:
                code = e.response.status_code if e.response is not None else None
                if code in (503, 504) and attempt < 3:
                    print(f"  {clip}: {code}, model warming up, retrying in 30 s")
                    time.sleep(30)
                    continue
                raise
        secs = time.time() - t
        rows[clip] = {"text": text, "seconds": round(secs, 2), "language_forced": forced}
        print(f"  {clip}: {secs:5.1f}s  {text[:110]}")
    return {"model_id": model_id, "backend": target, "clips": rows}


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
            st.flush()

    def flush(self):
        for st in self.streams:
            st.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--run", help="existing run folder to add missing models to")
    args = ap.parse_args()
    run_dir = Path(args.run) if args.run else RUNS / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (run_dir / "raw").mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(sys.__stdout__, open(run_dir / "run.log", "a"))
    print(f"run folder: {run_dir}")
    selected = {k: v for k, v in MODELS.items() if not args.only or args.only in k}
    write_manifest(run_dir, selected)
    for key, (model_id, target) in selected.items():
        out = run_dir / "raw" / f"{key}.json"
        if out.exists():
            print(f"skip {key} (already in this run)")
            continue
        try:
            res = run_model(key, model_id, target)
        except Exception as e:  # keep going so one broken model doesn't block the rest
            print(f"  FAILED {key}: {type(e).__name__}: {e}")
            continue
        if res:
            res["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            out.write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(f"\nnext: uv run python evaluate.py --run {run_dir}")


if __name__ == "__main__":
    main()
