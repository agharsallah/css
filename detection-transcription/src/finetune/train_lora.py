"""LoRA fine-tune of openai/whisper-large-v3 on Swiss German -> Standard German.

One adapter for all dialects. export.py merges it back into the model, so Speech-in still runs a
single model. Training uses (audio, Standard German text) pairs from manifest.py's train.jsonl /
dev.jsonl. The CSS test clips are refused again here, as a second line of defence.

Runs on an 8 GB GPU with the defaults (bf16, batch 1 x 16 accumulation, gradient checkpointing);
on a rented A10G/A100 raise --batch to 8 and lower --accum to 2.

Usage (training venv, see requirements-train.txt):
  python src/finetune/train_lora.py --train work/train.jsonl --dev work/dev.jsonl --out work/lora
  python src/finetune/train_lora.py ... --max-steps 20            # smoke test
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import av
import numpy as np
import torch
from peft import LoraConfig, get_peft_model
from transformers import WhisperForConditionalGeneration, WhisperProcessor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from manifest import Guard  # noqa: E402

BASE = "openai/whisper-large-v3"
SR = 16000


def load_audio(path: str) -> np.ndarray:
    chunks = []
    with av.open(path) as c:
        res = av.AudioResampler(format="flt", layout="mono", rate=SR)
        for frame in c.decode(audio=0):
            chunks += [f.to_ndarray().reshape(-1) for f in res.resample(frame)]
        chunks += [f.to_ndarray().reshape(-1) for f in res.resample(None)]
    return np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)


def read_manifest(path: str, guard: Guard) -> list[dict]:
    base = Path(path).resolve().parent
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in rows:  # relative audio paths (uploaded datasets) are relative to the manifest
        if not Path(r["audio"]).is_absolute():
            r["audio"] = str(base / r["audio"])
    kept = [r for r in rows if guard.ok(Path(r["audio"]), r["text"])]
    if len(kept) < len(rows):
        print(f"{path}: guard removed {len(rows) - len(kept)} clip(s)")
    return kept


class Batcher:
    """Turns manifest rows into Whisper inputs: log-mel features and target token ids."""

    def __init__(self, processor: WhisperProcessor, language: str = "german"):
        self.fe, self.tok = processor.feature_extractor, processor.tokenizer
        self.tok.set_prefix_tokens(language=language, task="transcribe", predict_timestamps=False)
        self.start_id = self.tok.convert_tokens_to_ids("<|startoftranscript|>")

    def example(self, row: dict) -> dict | None:
        audio = load_audio(row["audio"])
        if not 0.5 * SR <= len(audio) <= 30 * SR:
            return None
        labels = self.tok(row["text"]).input_ids
        if len(labels) > 440:
            return None
        feats = self.fe(audio, sampling_rate=SR, return_tensors="np").input_features[0]
        return {"input_features": feats, "labels": labels}

    def collate(self, examples: list[dict]) -> dict:
        feats = torch.tensor(np.stack([e["input_features"] for e in examples]))
        width = max(len(e["labels"]) for e in examples)
        labels = torch.full((len(examples), width), -100, dtype=torch.long)
        for i, e in enumerate(examples):
            labels[i, : len(e["labels"])] = torch.tensor(e["labels"])
        if (labels[:, 0] == self.start_id).all():  # the model prepends <|startoftranscript|> itself
            labels = labels[:, 1:]
        return {"input_features": feats, "labels": labels}

    def batches(self, rows: list[dict], size: int, shuffle: bool, seed: int):
        order = list(range(len(rows)))
        if shuffle:
            random.Random(seed).shuffle(order)
        buf = []
        for i in order:
            ex = self.example(rows[i])
            if ex is None:
                continue
            buf.append(ex)
            if len(buf) == size:
                yield self.collate(buf)
                buf = []
        if buf:
            yield self.collate(buf)


@torch.no_grad()
def dev_loss(model, batcher: Batcher, dev: list[dict], device: str, max_clips: int) -> float:
    model.eval()
    total, n = 0.0, 0
    for batch in batcher.batches(dev[:max_clips], 4, shuffle=False, seed=0):
        with torch.autocast(device, dtype=torch.bfloat16):
            out = model(input_features=batch["input_features"].to(device, torch.bfloat16),
                        labels=batch["labels"].to(device))
        total += out.loss.item()
        n += 1
    model.train()
    return total / max(n, 1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--train", required=True)
    ap.add_argument("--dev", required=True)
    ap.add_argument("--out", default="work/lora")
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--max-steps", type=int, default=0, help="stop after this many optimizer steps (smoke test)")
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--accum", type=int, default=16)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--warmup", type=int, default=50)
    ap.add_argument("--eval-every", type=int, default=100, help="optimizer steps between dev evaluations")
    ap.add_argument("--dev-clips", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    guard = Guard()
    train, dev = read_manifest(args.train, guard), read_manifest(args.dev, guard)
    if not train or not dev:
        sys.exit("train and dev must both have clips")
    print(f"train {len(train)} clips, dev {len(dev)} clips, device {device}")

    processor = WhisperProcessor.from_pretrained(args.base)
    model = WhisperForConditionalGeneration.from_pretrained(args.base, torch_dtype=torch.bfloat16)
    model.config.use_cache = False
    model.generation_config.language, model.generation_config.task = "german", "transcribe"
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05,
                                             target_modules=["q_proj", "k_proj", "v_proj", "out_proj"]))
    model.print_trainable_parameters()
    model.to(device)
    model.train()

    batcher = Batcher(processor)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.0)
    steps_per_epoch = math.ceil(len(train) / (args.batch * args.accum))
    total_steps = args.max_steps or max(1, int(steps_per_epoch * args.epochs))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / args.warmup) * max(0.0, 1 - s / total_steps))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "train_log.jsonl").open("a", encoding="utf-8")
    best = dev_loss(model, batcher, dev, device, args.dev_clips)
    print(f"step 0: dev loss {best:.4f} (base model)")
    log.write(json.dumps({"step": 0, "dev_loss": best}) + "\n")

    step, micro, running, t0, epoch = 0, 0, 0.0, time.time(), 0
    while step < total_steps:
        for batch in batcher.batches(train, args.batch, shuffle=True, seed=args.seed + epoch):
            with torch.autocast(device, dtype=torch.bfloat16):
                loss = model(input_features=batch["input_features"].to(device, torch.bfloat16),
                             labels=batch["labels"].to(device)).loss / args.accum
            loss.backward()
            running += loss.item()
            micro += 1
            if micro % args.accum:
                continue
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 10 == 0 or step == total_steps:
                print(f"step {step}/{total_steps}  loss {running / 10 if step % 10 == 0 else running:.4f}  "
                      f"lr {sched.get_last_lr()[0]:.2e}  {time.time() - t0:.0f}s", flush=True)
                running = 0.0
            if step % args.eval_every == 0 or step == total_steps:
                dl = dev_loss(model, batcher, dev, device, args.dev_clips)
                log.write(json.dumps({"step": step, "dev_loss": dl}) + "\n")
                log.flush()
                mark = ""
                if dl < best:
                    best, mark = dl, "  (best, saved)"
                    model.save_pretrained(out / "best")
                print(f"step {step}: dev loss {dl:.4f}{mark}", flush=True)
            if step >= total_steps:
                break
        epoch += 1
    model.save_pretrained(out / "last")
    processor.save_pretrained(out / "processor")
    print(f"done in {time.time() - t0:.0f}s; best dev loss {best:.4f}; adapters in {out}/best and {out}/last")


if __name__ == "__main__":
    main()
