"""Synthesize the test sentences in each dialect with each TTS system.

Systems:
  piper       d41k4n/piper-swissdial, one voice per dialect, runs locally on CPU (voices cached in voices/)
  piper-lex   same voices, with the pronunciation lexicon LEXICON applied to the text first
  elevenlabs-v2/v3/v4  ElevenLabs API (multilingual_v2, v3, v4), voice 'Mia Swiss' unless ELEVENLABS_VOICE_ID
              is set; skipped unless ELEVENLABS_API_KEY is set in .env

Every run gets runs/<UTC timestamp>/ with:
  manifest.json   git commit, voice revisions and file checksums, ElevenLabs model/voice, sentences.json checksum
  audio/<system>/<dialect>/<sentence>.wav
  synth.json      per clip: input text, seconds to synthesize, audio length
  run.log

Usage:
  uv run python synth.py                      # all systems that are configured
  uv run python synth.py --only piper
  uv run python synth.py --run runs/<ts>      # add a system to an existing run
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import wave
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import env  # noqa: F401  (loads .env)
import requests
from huggingface_hub import hf_hub_download, model_info

ROOT = Path(__file__).parent
RUNS = ROOT / "runs"
VOICES = ROOT / "voices"
SPEC = json.loads((ROOT / "sentences.json").read_text())
DIALECTS = SPEC["dialects"]
SENTENCES = SPEC["sentences"]

PIPER_REPO = "d41k4n/piper-swissdial"
# Respellings so Piper's German phonemizer says loanwords the Swiss way. Recorded in the manifest.
LEXICON = {"Franchise": "Franschiise"}

ELEVEN_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_22050"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*a):
    try:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def wav_seconds(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


# ---------- systems ----------

def piper_system(manifest, name="piper", lexicon=None):
    from piper import PiperVoice

    rev = model_info(PIPER_REPO).sha
    voices, meta = {}, {}
    for d in DIALECTS:
        base = f"de/de_CH/swissdial_{d}/medium/de_CH-swissdial_{d}-medium"
        onnx = Path(hf_hub_download(PIPER_REPO, f"{base}.onnx", revision=rev, local_dir=VOICES))
        cfg = Path(hf_hub_download(PIPER_REPO, f"{base}.onnx.json", revision=rev, local_dir=VOICES))
        voices[d] = PiperVoice.load(str(onnx), config_path=str(cfg))
        meta[d] = {"file": f"{base}.onnx", "sha256": sha256(onnx)}
    manifest["systems"][name] = {"repo": PIPER_REPO, "revision": rev, "voices": meta, "lexicon": lexicon,
                                 "piper_tts": version("piper-tts"), "licence": "CC-BY-NC-4.0"}

    def synth(dialect, text, out: Path):
        for word, spoken in (lexicon or {}).items():
            text = text.replace(word, spoken)
        with wave.open(str(out), "wb") as wf:
            voices[dialect].synthesize_wav(text, wf)

    return synth


ELEVEN_DEFAULT_VOICE = "rf6om1hG105SScFBBLVW"  # "Mia Swiss", shared library voice, de / Swiss, female


def elevenlabs_system(manifest, name="elevenlabs", model=None):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        return None
    voice = os.environ.get("ELEVENLABS_VOICE_ID") or ELEVEN_DEFAULT_VOICE
    model = model or os.environ.get("ELEVENLABS_MODEL") or "eleven_multilingual_v2"
    manifest["systems"][name] = {"voice_id": voice, "model_id": model, "output_format": "pcm_22050",
                                         "note": "same voice for every dialect; the dialect comes only from the text"}

    def synth(dialect, text, out: Path):
        r = requests.post(ELEVEN_URL.format(voice=voice), headers={"xi-api-key": key},
                          json={"text": text, "model_id": model}, timeout=120)
        r.raise_for_status()
        with wave.open(str(out), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(r.content)

    return synth


SYSTEMS = {
    "piper": piper_system,
    "piper-lex": lambda m: piper_system(m, "piper-lex", LEXICON),
    "elevenlabs-v2": lambda m: elevenlabs_system(m, "elevenlabs-v2", "eleven_multilingual_v2"),
    "elevenlabs-v3": lambda m: elevenlabs_system(m, "elevenlabs-v3", "eleven_v3"),
    "elevenlabs-v4": lambda m: elevenlabs_system(m, "elevenlabs-v4", "eleven_v4"),
}


class Tee:
    def __init__(self, *s):
        self.s = s

    def write(self, x):
        for st in self.s:
            st.write(x)
            st.flush()

    def flush(self):
        for st in self.s:
            st.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--run")
    args = ap.parse_args()
    run_dir = Path(args.run) if args.run else RUNS / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir.mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(sys.__stdout__, open(run_dir / "run.log", "a"))
    print(f"run folder: {run_dir}")

    mpath, spath = run_dir / "manifest.json", run_dir / "synth.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else {
        "run_id": run_dir.name,
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--", "."))},
        "sentences": {"file": "sentences.json", "sha256": sha256(ROOT / "sentences.json")},
        "systems": {},
    }
    manifest.setdefault("commands", []).append(" ".join(sys.argv))
    results = json.loads(spath.read_text()) if spath.exists() else {}

    for name, factory in SYSTEMS.items():
        if args.only and args.only != name:
            continue
        if name in results:
            print(f"skip {name} (already in this run)")
            continue
        synth = factory(manifest)
        if synth is None:
            print(f"skip {name}: not configured (see .env)")
            continue
        print(f"\n=== {name}")
        rows = {}
        for d in DIALECTS:
            (run_dir / "audio" / name / d).mkdir(parents=True, exist_ok=True)
            for sid, s in SENTENCES.items():
                out = run_dir / "audio" / name / d / f"{sid}.wav"
                t = time.time()
                try:
                    synth(d, s[d], out)
                except Exception as e:
                    print(f"  {d}/{sid}: FAILED {type(e).__name__}: {e}")
                    continue
                rows[f"{d}/{sid}"] = {"text": s[d], "seconds": round(time.time() - t, 2),
                                      "audio_seconds": round(wav_seconds(out), 2),
                                      "file": str(out.relative_to(run_dir))}
                print(f"  {d}/{sid}: {rows[f'{d}/{sid}']['audio_seconds']:.1f}s audio")
        results[name] = rows
        spath.write_text(json.dumps(results, ensure_ascii=False, indent=2))
        mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"\nnext: uv run python evaluate.py --run {run_dir}")


if __name__ == "__main__":
    main()
