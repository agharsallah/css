"""Transcribe the clips with one or more STT engines.

    uv run python transcribe.py                              # whisper-large-v3 on the synthetic clips
    uv run python transcribe.py --engine whisper-large-v3 scribe
    uv run python transcribe.py --set all                    # synthetic + the 10 real test clips
    uv run python transcribe.py --run runs/<ts> --engine scribe   # add an engine to an existing run

Engines:
    whisper-large-v3   openai/whisper-large-v3 on Hugging Face serverless (HF_API_KEY). The testing-stt winner.
    scribe             ElevenLabs Scribe speech-to-text (ELEVENLABS_API_KEY). Model set with --scribe-model.

Every run goes to runs/<UTC timestamp>/ with manifest.json and raw/<engine>.json.
Then: uv run python evaluate.py (and optionally correct.py first).

The real clips are recordings of real people. Hugging Face already received them in testing-stt.
Sending them to ElevenLabs is a new third party, so it needs --real-to-elevenlabs on purpose.
"""

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from common import (DATASETS, ELEVEN_API, RUNS, audio_path, dataset_file, git, load_clips, load_real, need,
                    read_json, sha256_file, write_json)

ENGINES = ("whisper-large-v3", "scribe")


def items_for(which: str, data: str = "questions") -> list[dict]:
    synth = []
    for c in load_clips(data):
        p = audio_path(c["id"], data)
        if p.exists():
            synth.append({**c, "audio": p, "source": "synthetic"})
    if which == "synthetic":
        return synth
    real = load_real()
    return real if which == "real" else synth + real


def whisper(items, _args):
    from huggingface_hub import InferenceClient
    from huggingface_hub.errors import HfHubHTTPError

    need("HF_TOKEN")
    client = InferenceClient(provider="hf-inference")
    model = "openai/whisper-large-v3"
    for item in items:
        params = {"generate_kwargs": {"language": item["lang"], "task": "transcribe"}}
        for attempt in range(4):
            try:
                text = client.automatic_speech_recognition(item["audio"], model=model, extra_body=params).text
                break
            except HfHubHTTPError as e:
                code = e.response.status_code if e.response is not None else None
                if code in (503, 504) and attempt < 3:
                    time.sleep(20)
                    continue
                raise
        yield item, text.strip()


def scribe(items, args):
    client = httpx.Client(base_url=ELEVEN_API, headers={"xi-api-key": need("ELEVENLABS_API_KEY")}, timeout=180)
    for item in items:
        with open(item["audio"], "rb") as f:
            r = client.post("/speech-to-text", data={"model_id": args.scribe_model, "language_code": item["lang"],
                                                     "tag_audio_events": "false"},
                            files={"file": (Path(item["audio"]).name, f, "audio/wav")})
        if r.status_code >= 400:
            raise SystemExit(f"Scribe {r.status_code}: {r.text[:400]}")
        yield item, r.json().get("text", "").strip()


RUNNERS = {"whisper-large-v3": whisper, "scribe": scribe}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", nargs="+", default=["whisper-large-v3"], choices=ENGINES)
    ap.add_argument("--set", default="synthetic", choices=["synthetic", "real", "all"])
    ap.add_argument("--run", help="existing run folder to add engines to")
    ap.add_argument("--scribe-model", default="scribe_v1")
    ap.add_argument("--data", choices=DATASETS, help="questions (default) or evals50; an existing run keeps its own")
    ap.add_argument("--real-to-elevenlabs", action="store_true",
                    help="allow sending the real recordings to ElevenLabs (check the speakers' consent first)")
    args = ap.parse_args()

    run_dir = Path(args.run) if args.run else RUNS / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    mpath = run_dir / "manifest.json"
    old = read_json(mpath) if mpath.exists() else None
    data = (old or {}).get("data", "questions") if args.data is None else args.data
    if old and old.get("data", "questions") != data:
        sys.exit(f"{run_dir} is a {old.get('data', 'questions')} run; start a new run for {data}.")
    items = items_for(args.set, data)
    if not items:
        sys.exit("No clips. Run generate.py first (or use --set real).")
    (run_dir / "raw").mkdir(parents=True, exist_ok=True)

    manifest = old or {
        "run_id": run_dir.name, "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--", "."))},
        "set": args.set, "data": data, "dataset_sha256": sha256_file(dataset_file(data)),
        "audio": {i["id"]: sha256_file(i["audio"]) for i in items}, "engines": {},
    }
    for engine in args.engine:
        out = run_dir / "raw" / f"{engine}.json"
        if out.exists():
            print(f"skip {engine} (already in this run)")
            continue
        todo = items
        if engine == "scribe" and not args.real_to_elevenlabs:
            todo = [i for i in items if i["source"] == "synthetic"]
            if len(todo) < len(items):
                print("scribe: skipping the real clips (add --real-to-elevenlabs if the consent covers it)")
        print(f"\n=== {engine} on {len(todo)} clips")
        rows = {}
        for item, text in RUNNERS[engine](todo, args):
            rows[item["id"]] = {"text": text, "source": item["source"]}
            print(f"  {item['id']:24} {text[:100]}")
        write_json(out, {"engine": engine, "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "clips": rows})
        manifest["engines"][engine] = {"scribe_model": args.scribe_model} if engine == "scribe" else {
            "model_id": "openai/whisper-large-v3", "provider": "hf-inference"}
        write_json(mpath, manifest)
    print(f"\nnext: uv run python evaluate.py --run {run_dir}")


if __name__ == "__main__":
    main()
