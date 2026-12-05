# /// script
# requires-python = ">=3.11"
# dependencies = ["huggingface_hub>=1.0", "av==19.0.2", "numpy"]
# ///
"""Runs inside a Hugging Face Job (started by src/stt_compare/job.py): transcribe the 10 CSS clips
with several open-weight speech models and upload the raw transcripts. Scoring happens locally,
with the same normalisation as every other WER in this project.

Each model runs in its own `uv run --with ...` environment (faster-whisper, transformers, NeMo do
not share one cleanly), so one failing model does not stop the others.

  python remote.py --data-repo <user>/speech-in-nemotron-eval [--models base flix ...]
  python remote.py one <model> <clips dir> <out.json>        (internal: one model)
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import av
import numpy as np

SR = 16000
TERMS = {  # the Speech-in prompts (config/glossary.yaml), passed to the whisper models only
    "de": "Franchise, Selbstbehalt, Prämie, Krankenkasse, CSS, Leistungsabrechnung, Franken, Hausarzt",
    "fr": "franchise, quote-part, prime, caisse maladie, CSS, décompte de prestations, francs, médecin",
}
# CTranslate2 4.x links against CUDA 12 (libcublas.so.12, cuDNN 9). Current torch wheels ship CUDA 13, so the
# CUDA 12 wheels are installed directly and preloaded from their package folder (cuda_libs()).
WHISPER_DEPS = ["faster-whisper==1.2.1", "ctranslate2==4.9.1", "av==19.0.2", "numpy",
                "nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*"]
MODELS = {
    # name: (repo, runtime, extra deps)
    "base": ("Systran/faster-whisper-large-v3", "ct2", WHISPER_DEPS),
    "flix": ("malaxy/flix-swissgerman-ct2", "ct2", WHISPER_DEPS),
    "gcoli": ("gcoli/whisper-large-v3-swiss-german-mit", "ct2-subfolder", WHISPER_DEPS),
    "matildecs": ("matildecs/whisper-large-stt4sg", "convert",
                  WHISPER_DEPS + ["transformers>=4.46,<5", "huggingface_hub"]),
    "cohere-sg": ("Flurin17/cohere-transcribe-swiss-german", "cohere",
                  ["transformers>=5.5", "torch", "accelerate", "av==19.0.2", "numpy", "sentencepiece",
                   "huggingface_hub"]),
    "parakeet-sg": ("Flurin17/parakeet-tdt-0.6b-v3-swiss-german", "nemo",
                    ["nemo_toolkit[asr]", "av==19.0.2", "numpy"]),
}


def load_audio(path: Path) -> np.ndarray:
    chunks = []
    with av.open(str(path)) as c:
        res = av.AudioResampler(format="flt", layout="mono", rate=SR)
        for fr in c.decode(audio=0):
            chunks += [f.to_ndarray().reshape(-1) for f in res.resample(fr)]
        chunks += [f.to_ndarray().reshape(-1) for f in res.resample(None)]
    return np.concatenate(chunks).astype(np.float32)


def lang_of(name: str) -> str:
    return "fr" if "_french_" in name else "de"


def cuda_libs() -> None:
    """faster-whisper finds cuBLAS/cuDNN from the pip wheels only if they are on the library path: load them
    globally first, from wherever the `nvidia` namespace package was installed (uv's --with overlay included)."""
    import ctypes
    import glob
    import importlib.util

    spec = importlib.util.find_spec("nvidia")
    roots = list(spec.submodule_search_locations) if spec and spec.submodule_search_locations else []
    loaded = []
    # dependencies first: cublasLt before cublas, cudnn's sub-libraries before libcudnn
    for pattern in ("cublas/lib/libcublasLt.so*", "cublas/lib/libcublas.so*", "cudnn/lib/libcudnn_*.so*",
                    "cudnn/lib/libcudnn.so*"):
        for root in roots:
            for lib in sorted(glob.glob(f"{root}/{pattern}")):
                try:
                    ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
                    loaded.append(lib.rsplit("/", 1)[-1])
                except OSError:
                    pass
    print(f"cuda libs preloaded: {', '.join(loaded) or 'none'}", flush=True)


def run_one(name: str, clips: Path, out: Path) -> None:
    repo, runtime, _ = MODELS[name]
    files = sorted(clips.glob("*.wav"))
    t0 = time.time()
    texts: dict[str, str] = {}

    if runtime.startswith("ct2") or runtime == "convert":
        cuda_libs()
        from faster_whisper import WhisperModel
        from huggingface_hub import snapshot_download

        path = snapshot_download(repo)
        if runtime == "ct2-subfolder":
            path = str(Path(path) / "ct2")
        elif runtime == "convert":
            from ctranslate2.converters import TransformersConverter

            copy = [f for f in ("tokenizer.json", "preprocessor_config.json") if (Path(path) / f).exists()]
            TransformersConverter(path, copy_files=copy).convert("/tmp/ct2-" + name, quantization="float16", force=True)
            path = "/tmp/ct2-" + name
        model = WhisperModel(path, device="cuda", compute_type="float16")
        for f in files:
            lang = lang_of(f.name)
            segs, _ = model.transcribe(load_audio(f), language=lang, beam_size=5, temperature=0, vad_filter=True,
                                       initial_prompt=TERMS[lang], condition_on_previous_text=False)
            texts[f.name] = " ".join(s.text.strip() for s in segs).strip()

    elif runtime == "cohere":
        import torch
        from transformers import AutoProcessor, CohereAsrForConditionalGeneration

        processor = AutoProcessor.from_pretrained(repo)
        model = CohereAsrForConditionalGeneration.from_pretrained(repo, device_map="cuda", torch_dtype=torch.bfloat16)
        for f in files:
            lang = lang_of(f.name)
            inputs = processor(load_audio(f), sampling_rate=SR, return_tensors="pt", language=lang)
            inputs.to(model.device, dtype=model.dtype)
            outputs = model.generate(**inputs, max_new_tokens=512)
            text = processor.decode(outputs, skip_special_tokens=True,
                                    audio_chunk_index=inputs.get("audio_chunk_index"), language=lang)
            texts[f.name] = text[0].strip()

    elif runtime == "nemo":
        import nemo.collections.asr as nemo_asr

        tmp = Path("/tmp/wav16")
        tmp.mkdir(exist_ok=True)
        paths = []
        for f in files:  # NeMo wants 16 kHz mono wav files
            p = tmp / f.name
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
                w.writeframes((np.clip(load_audio(f), -1, 1) * 32767).astype("<i2").tobytes())
            paths.append(str(p))
        model = nemo_asr.models.ASRModel.from_pretrained(repo)
        for f, o in zip(files, model.transcribe(paths)):
            texts[f.name] = (o.text if hasattr(o, "text") else str(o)).strip()

    out.write_text(json.dumps({"model": repo, "seconds": round(time.time() - t0, 1), "texts": texts},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{name}] done in {time.time() - t0:.0f}s", flush=True)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "one":
        return run_one(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-repo", required=True)
    ap.add_argument("--models", nargs="*", default=list(MODELS))
    args = ap.parse_args()

    from huggingface_hub import HfApi, snapshot_download

    data = Path(snapshot_download(args.data_repo, repo_type="dataset", allow_patterns=["css/*"]))
    clips = data / "css"
    results: dict[str, dict] = {}
    for name in args.models:
        _, _, deps = MODELS[name]
        out = Path(f"/tmp/out-{name}.json")
        cmd = ["uv", "run", "--no-project", "--python", "3.12"]
        for d in deps:
            cmd += ["--with", d]
        cmd += ["python", __file__, "one", name, str(clips), str(out)]
        print(f"\n===== {name}: {MODELS[name][0]}", flush=True)
        t0 = time.time()
        proc = subprocess.run(cmd)
        if proc.returncode == 0 and out.exists():
            results[name] = json.loads(out.read_text(encoding="utf-8"))
        else:
            results[name] = {"model": MODELS[name][0], "error": f"exit code {proc.returncode}"}
            print(f"[{name}] FAILED after {time.time() - t0:.0f}s (exit {proc.returncode})", flush=True)

    blob = json.dumps({"results": results}, ensure_ascii=False, indent=1).encode()
    path = f"results/compare-{time.strftime('%Y%m%dT%H%M%S')}.json"
    HfApi().upload_file(path_or_fileobj=io.BytesIO(blob), path_in_repo=path, repo_id=args.data_repo,
                        repo_type="dataset", commit_message="STT comparison transcripts")
    print(f"\nuploaded {args.data_repo}/{path}: " + ", ".join(
        f"{k}={'ok' if 'texts' in v else 'FAILED'}" for k, v in results.items()), flush=True)


if __name__ == "__main__":
    main()
