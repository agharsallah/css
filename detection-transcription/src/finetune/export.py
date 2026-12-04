"""Merge a LoRA adapter into whisper-large-v3 and convert it for faster-whisper (CTranslate2, float16).

The result is a drop-in replacement for the base model: still one model, same size (~3 GB).
Point Speech-in at it with STT_MODEL_DIR, then retrain the dialect classifier for it (the encoder
changed, so the old classifier no longer fits):

  python src/finetune/export.py --adapter work/lora/best --out models/whisper-large-v3-ch
  set STT_MODEL_DIR=models/whisper-large-v3-ch          (PowerShell: $env:STT_MODEL_DIR="models/whisper-large-v3-ch")
  python src/dialect_id.py train work/dialect.jsonl     (writes models/whisper-large-v3-ch/dialect_classifier.npz)
  python src/finetune/evaluate.py --dev work/dev.jsonl  (compare with the base model)
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import torch
from ctranslate2.converters import TransformersConverter
from peft import PeftModel
from transformers import WhisperForConditionalGeneration, WhisperProcessor

BASE = "openai/whisper-large-v3"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--adapter", required=True, help="adapter folder from train_lora.py (work/lora/best)")
    ap.add_argument("--out", required=True, help="CTranslate2 model folder to write")
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--keep-merged", action="store_true", help="also keep the merged Hugging Face model")
    args = ap.parse_args()

    out = Path(args.out)
    merged = out.with_name(out.name + "-hf")
    print(f"merging {args.adapter} into {args.base} ...")
    model = WhisperForConditionalGeneration.from_pretrained(args.base, torch_dtype=torch.float16)
    model = PeftModel.from_pretrained(model, args.adapter).merge_and_unload()
    model.save_pretrained(merged)
    WhisperProcessor.from_pretrained(args.base).save_pretrained(merged)
    # transformers 5 saves the processor as processor_config.json; the converter and faster-whisper
    # need the original preprocessor_config.json (128 mel bins for large-v3) and tokenizer.json.
    from huggingface_hub import hf_hub_download

    for name in ("preprocessor_config.json", "tokenizer.json"):
        if not (merged / name).exists():
            shutil.copy(hf_hub_download(args.base, name), merged / name)
    del model

    print(f"converting to CTranslate2 float16 -> {out} ...")
    if out.exists():
        shutil.rmtree(out)
    TransformersConverter(str(merged), copy_files=["tokenizer.json", "preprocessor_config.json"]).convert(
        str(out), quantization="float16")
    if not args.keep_merged:
        shutil.rmtree(merged)
    print(f"done: STT_MODEL_DIR={out}")


if __name__ == "__main__":
    main()
