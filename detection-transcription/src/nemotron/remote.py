"""Runs inside a Hugging Face Job on an 80 GB+ GPU (started by src/nemotron_job.py).

Flurin17/nemotron-3.5-transcribe-swiss-german, set up as its model card says (vLLM + NeMo Speech
plugin, training prompt, thinking off, greedy). Two modes:

  batch   transcribe every audio file in a private dataset repo; print and upload results.json
  serve   HTTP server for Speech-in: POST /transcribe (16 kHz mono wav body) -> text + token
          log-probabilities; GET /health. Exposed privately through the jobs proxy (HF token).
"""
from __future__ import annotations

import os

os.environ["VLLM_WORKER_MULTIPROC_METHOD"] = "spawn"  # the NeMo plugin initializes CUDA before vLLM forks

import argparse  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from pathlib import Path  # noqa: E402

import av  # noqa: E402  (PyAV: decodes any format, resamples to 16 kHz)
import numpy as np  # noqa: E402

MODEL_REPO = "Flurin17/nemotron-3.5-transcribe-swiss-german"
PROMPT = ("Transcribe this Swiss German speech into Swiss Standard German. Preserve the meaning and use Swiss "
          "spelling, punctuation and capitalization. Output only the transcript.")
SR = 16000
MAX_S = 30  # training clips were at most 30 s


class Nemotron:
    def __init__(self, model_dir: str):
        # Installed only in the job's NeMo Speech environment, not on the laptop.
        from transformers import AutoTokenizer  # pyright: ignore[reportMissingImports]
        from vllm import LLM, SamplingParams  # pyright: ignore[reportMissingImports]

        t0 = time.time()
        self.tok = AutoTokenizer.from_pretrained(model_dir, trust_remote_code=True)
        self.llm = LLM(model=model_dir, trust_remote_code=True, dtype="bfloat16", max_model_len=4096,
                       limit_mm_per_prompt={"audio": 1}, enable_prefix_caching=False, mamba_cache_mode="none")
        self.prompt = self.tok.apply_chat_template([{"role": "user", "content": PROMPT + " <|audio|>"}],
                                                   add_generation_prompt=True, tokenize=False, enable_thinking=False)
        self.params = SamplingParams(temperature=0, max_tokens=512, logprobs=0)
        self.lock = threading.Lock()
        print(f"model loaded in {time.time() - t0:.0f}s", flush=True)

    @staticmethod
    def chunks(audio: np.ndarray) -> list[np.ndarray]:
        """Split audio longer than 30 s at the quietest 100 ms between 20 and 30 s."""
        out = []
        while len(audio) > MAX_S * SR:
            lo, hi, win = 20 * SR, MAX_S * SR, SR // 10
            energy = [float(np.mean(audio[i:i + win] ** 2)) for i in range(lo, hi - win, win)]
            cut = lo + int(np.argmin(energy)) * win + win // 2
            out.append(audio[:cut])
            audio = audio[cut:]
        return out + [audio]

    def token_pieces(self, ids: list[int], logprobs: list) -> list[dict]:
        """Text piece and log-probability per token, without splitting multi-byte characters.

        Umlauts are often two byte-level tokens; decoding one token alone gives "�". So decode the
        growing prefix and emit only complete text, carrying the lowest log-prob of the bytes it used.
        """
        out, prev, pending = [], "", None
        for k, tid in enumerate(ids):
            entry = logprobs[k].get(tid) if k < len(logprobs) and isinstance(logprobs[k], dict) else None
            lp = entry.logprob if entry is not None and math.isfinite(entry.logprob) else None
            if lp is not None:
                pending = lp if pending is None else min(pending, lp)
            cur = self.tok.decode(ids[: k + 1], skip_special_tokens=True)
            if cur.endswith("�"):
                continue  # incomplete character: wait for its remaining bytes
            piece, prev = cur[len(prev):], cur
            if piece:
                out.append({"t": piece, "lp": None if pending is None else round(pending, 4)})
                pending = None
        return out

    def transcribe_many(self, audios: list[np.ndarray]) -> list[dict]:
        pieces, owner = [], []
        for i, a in enumerate(audios):
            for c in self.chunks(a):
                pieces.append({"prompt": self.prompt, "multi_modal_data": {"audio": (c, SR)}})
                owner.append(i)
        with self.lock:
            outs = self.llm.generate(pieces, self.params, use_tqdm=False)
        results = [{"text": "", "tokens": []} for _ in audios]
        for i, o in zip(owner, outs):
            c = o.outputs[0]
            r = results[i]
            toks = self.token_pieces(list(c.token_ids), c.logprobs or [])
            r["text"] = (r["text"] + " " + c.text.strip()).strip()
            r["tokens"] += ([{"t": " ", "lp": 0.0}] if r["tokens"] else []) + toks
        return results


def load_wav(data: bytes) -> np.ndarray:
    """Any audio format and sample rate -> 16 kHz mono float32."""
    chunks = []
    with av.open(io.BytesIO(data), mode="r") as container:
        if not container.streams.audio:
            raise ValueError("no audio stream")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SR)
        for frame in container.decode(audio=0):
            chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
        chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    if not chunks:
        raise ValueError("empty audio")
    return np.concatenate(chunks).astype(np.float32)


def download_model() -> str:
    from huggingface_hub import snapshot_download

    t0 = time.time()
    path = snapshot_download(MODEL_REPO, local_dir="/opt/model")
    print(f"weights downloaded in {time.time() - t0:.0f}s", flush=True)
    return path


def batch(args) -> None:
    from huggingface_hub import HfApi, snapshot_download

    data = Path(snapshot_download(args.data_repo, repo_type="dataset", local_dir="/opt/eval"))
    names, audios, failed = [], [], {}
    for f in sorted(p for p in data.rglob("*") if p.suffix.lower() in (".wav", ".flac", ".mp3", ".ogg", ".m4a")):
        name = f.relative_to(data).as_posix()
        try:
            audios.append(load_wav(f.read_bytes()))
            names.append(name)
        except Exception as exc:  # one unreadable clip must not cost the whole run
            failed[name] = {"text": "", "tokens": [], "error": f"{exc.__class__.__name__}: {exc}"}
            print(f"SKIP {name}: {exc}", flush=True)
    model = Nemotron(download_model())
    t0 = time.time()
    outs = model.transcribe_many(audios) if audios else []
    secs = time.time() - t0
    results = {"model": MODEL_REPO, "prompt": PROMPT, "seconds": round(secs, 1),
               "files": {**dict(zip(names, outs)), **failed}}
    for name, o in sorted(results["files"].items()):
        print(f"RESULT {name}\t{o['text']}", flush=True)
    out = Path("/opt/results.json")
    out.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    api = HfApi()
    api.upload_file(repo_id=args.data_repo, repo_type="dataset", path_or_fileobj=str(out),
                    path_in_repo=f"results/nemotron-{time.strftime('%Y%m%dT%H%M%S')}.json")
    print(f"done: {len(names)} files ({len(failed)} skipped) in {secs:.1f}s, results uploaded to {args.data_repo}/results/", flush=True)


def serve(args) -> None:
    model = Nemotron(download_model())
    model.transcribe_many([np.zeros(SR, dtype=np.float32)])  # warm-up

    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._json(200 if self.path == "/health" else 404, {"status": "ok", "model": MODEL_REPO})

        def do_POST(self):
            if self.path != "/transcribe":
                return self._json(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= 20 * 1024 * 1024:
                return self._json(400, {"error": "send a 16 kHz wav body, at most 20 MB"})
            try:
                audio = load_wav(self.rfile.read(n))
            except Exception as exc:
                return self._json(400, {"error": f"bad audio: {exc}"})
            t0 = time.time()
            out = model.transcribe_many([audio])[0]
            out["seconds"] = round(time.time() - t0, 2)
            self._json(200, out)

        def log_message(self, fmt, *a):
            print("http " + fmt % a, flush=True)

    print(f"READY serving on :{args.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    b = sub.add_parser("batch")
    b.add_argument("--data-repo", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    batch(args) if args.mode == "batch" else serve(args)


if __name__ == "__main__":
    main()
