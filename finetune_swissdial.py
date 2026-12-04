"""LoRA fine-tuning of a Swiss German Whisper model on SwissDial v1.1 (8 dialects, Standard German targets).

Usage (in a venv with: torch (CUDA), transformers, peft, accelerate, librosa, soundfile, jiwer):
  python finetune_swissdial.py check  --data <path>/data1.1/data1.1
  python finetune_swissdial.py eval   --data ... --split test                      # WER of the base model, per dialect
  python finetune_swissdial.py train  --data ... --out lora-swissdial
  python finetune_swissdial.py eval   --data ... --split test --adapter lora-swissdial  # WER after fine-tuning

Splits are made by SENTENCE id, the same for all dialects: a test sentence is never heard in training in any dialect.
Targets are the Standard German sentences with numbers written as words (sentences_ch_de_transcribed.json), the
same style the base model already produces; the voicebot's alpha2digit step turns them into digits afterwards.
"""
import argparse, json, random, re, time
from collections import defaultdict
from pathlib import Path

DIALECTS = ["ag", "be", "bs", "gr", "lu", "sg", "vs", "zh"]
BASE = "gcoli/whisper-large-v3-turbo-swiss-german-mit"
BASE_REVISION = "540fb2e7a9135048963c5de9822579c96f8962e5"     # pinned for the report's model table
SR = 16000


# ---------------------------------------------------------------- data
def split_of(sentence_id: int) -> str:
    """Deterministic 90/5/5 split by sentence id (same split for every dialect)."""
    r = random.Random(sentence_id * 7919).random()
    return "train" if r < 0.90 else "dev" if r < 0.95 else "test"


def build_manifest(data_dir: Path, dialects, split: str, max_per_dialect: int | None, seed: int = 0):
    sentences = json.loads((data_dir / "sentences_ch_de_transcribed.json").read_text(encoding="utf-8"))
    text_by_id = {s["id"]: s["de"].strip() for s in sentences if s.get("de")}
    items = []
    for dia in dialects:
        rows = []
        for wav in sorted((data_dir / dia).glob("*.wav")):
            sid = int(wav.stem.split("_")[-1])
            if sid in text_by_id and split_of(sid) == split:
                rows.append({"audio": str(wav), "text": text_by_id[sid], "dialect": dia, "id": sid})
        random.Random(seed).shuffle(rows)
        items += rows[:max_per_dialect] if max_per_dialect else rows
    return items


def load_audio(path: str):
    import librosa, soundfile as sf
    audio, sr = sf.read(path, dtype="float32", always_2d=False)      # SwissDial wavs are 32-bit float, 22.05 kHz
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return librosa.resample(audio, orig_sr=sr, target_sr=SR) if sr != SR else audio


def norm(text: str) -> str:
    text = text.lower().replace("ß", "ss")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- model helpers
def load_processor():
    from transformers import WhisperProcessor
    processor = WhisperProcessor.from_pretrained(BASE, revision=BASE_REVISION)
    processor.tokenizer.set_prefix_tokens(language="german", task="transcribe")
    return processor


def load_model(adapter: str | None = None, for_training: bool = False):
    import torch
    from transformers import WhisperForConditionalGeneration
    model = WhisperForConditionalGeneration.from_pretrained(
        BASE, revision=BASE_REVISION, dtype=torch.float32 if for_training else torch.float16)
    model.generation_config.language, model.generation_config.task = "german", "transcribe"
    model.generation_config.forced_decoder_ids = None
    model.config.forced_decoder_ids = None
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter)
        model = model.merge_and_unload()            # plain Whisper again: fast inference, no peft needed
    return model


class SpeechDataset:
    def __init__(self, items, processor):
        self.items, self.processor = items, processor

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        item = self.items[i]
        audio = load_audio(item["audio"])[: 30 * SR]                    # Whisper sees at most 30 s
        feats = self.processor.feature_extractor(audio, sampling_rate=SR).input_features[0]
        labels = self.processor.tokenizer(item["text"]).input_ids        # <|sot|><|de|><|transcribe|>...<|eot|>
        return {"input_features": feats, "labels": labels}


class Collator:
    def __init__(self, processor, decoder_start_token_id):
        self.processor, self.start = processor, decoder_start_token_id

    def __call__(self, batch):
        feats = self.processor.feature_extractor.pad(
            [{"input_features": b["input_features"]} for b in batch], return_tensors="pt")
        labels = self.processor.tokenizer.pad([{"input_ids": b["labels"]} for b in batch], return_tensors="pt")
        ids = labels["input_ids"].masked_fill(labels["attention_mask"].ne(1), -100)
        if (ids[:, 0] == self.start).all():          # the model adds the start token itself
            ids = ids[:, 1:]
        return {"input_features": feats["input_features"], "labels": ids}


# ---------------------------------------------------------------- commands
def cmd_check(args):
    data = Path(args.data)
    for split in ("train", "dev", "test"):
        items = build_manifest(data, args.dialects, split, None)
        per = defaultdict(int)
        for it in items:
            per[it["dialect"]] += 1
        print(f"{split:<5} {len(items):>6} clips  " + "  ".join(f"{d}:{n}" for d, n in sorted(per.items())))
    train_ids = {it["id"] for it in build_manifest(data, args.dialects, "train", None)}
    test_ids = {it["id"] for it in build_manifest(data, args.dialects, "test", None)}
    print("sentence overlap train/test:", len(train_ids & test_ids), "(must be 0)")
    processor = load_processor()
    for it in build_manifest(data, args.dialects, "train", 1)[:3]:
        audio = load_audio(it["audio"])
        ids = processor.tokenizer(it["text"]).input_ids
        print(f"\n{it['audio']}\n  {len(audio) / SR:.1f} s at 16 kHz, peak {abs(audio).max():.2f}"
              f"\n  target: {it['text']}\n  tokens: {processor.tokenizer.decode(ids)[:160]}")


def cmd_train(args):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import Trainer, TrainingArguments

    data = Path(args.data)
    processor = load_processor()
    train = build_manifest(data, args.dialects, "train", args.max_per_dialect)
    dev = build_manifest(data, args.dialects, "dev", 50)
    print(f"train {len(train)} clips, dev {len(dev)} clips, dialects {args.dialects}")

    model = load_model(for_training=True)
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05,
                                             target_modules=["q_proj", "k_proj", "v_proj", "out_proj"]))
    model.print_trainable_parameters()

    targs = TrainingArguments(
        output_dir=args.out, per_device_train_batch_size=args.batch_size, per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum, learning_rate=args.lr, warmup_ratio=0.05,
        num_train_epochs=args.epochs, fp16=torch.cuda.is_available(), gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False}, eval_strategy="steps", eval_steps=args.eval_steps,
        save_strategy="steps", save_steps=args.eval_steps, save_total_limit=2, load_best_model_at_end=True,
        metric_for_best_model="eval_loss", logging_steps=25, remove_unused_columns=False, label_names=["labels"],
        dataloader_num_workers=args.workers, report_to="none", seed=0)
    trainer = Trainer(model=model, args=targs, train_dataset=SpeechDataset(train, processor),
                      eval_dataset=SpeechDataset(dev, processor),
                      data_collator=Collator(processor, model.config.decoder_start_token_id))
    trainer.train()
    model.save_pretrained(args.out)
    processor.save_pretrained(args.out)
    print(f"adapter saved to {args.out}")


def cmd_eval(args):
    import jiwer, torch
    processor = load_processor()
    model = load_model(adapter=args.adapter).to("cuda" if torch.cuda.is_available() else "cpu").eval()
    items = build_manifest(Path(args.data), args.dialects, args.split, args.max_per_dialect or 100)
    refs, hyps = defaultdict(list), defaultdict(list)
    start = time.time()
    for i in range(0, len(items), args.batch_size):
        chunk = items[i: i + args.batch_size]
        feats = processor.feature_extractor([load_audio(it["audio"])[: 30 * SR] for it in chunk],
                                            sampling_rate=SR, return_tensors="pt").input_features
        with torch.no_grad():
            out = model.generate(feats.to(model.device, model.dtype), language="german", task="transcribe",
                                 num_beams=5, max_new_tokens=200)
        for it, text in zip(chunk, processor.batch_decode(out, skip_special_tokens=True)):
            refs[it["dialect"]].append(norm(it["text"]))
            hyps[it["dialect"]].append(norm(text))
    name = args.adapter or "base"
    print(f"\nWER on {args.split} ({name}, {time.time() - start:.0f} s)")
    all_r, all_h = [], []
    for dia in sorted(refs):
        print(f"  {dia}: {100 * jiwer.wer(refs[dia], hyps[dia]):5.1f}%  ({len(refs[dia])} clips)")
        all_r += refs[dia]; all_h += hyps[dia]
    print(f"  all: {100 * jiwer.wer(all_r, all_h):5.1f}%")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["check", "train", "eval"])
    p.add_argument("--data", required=True, help="folder with ag/ be/ ... and the two json files")
    p.add_argument("--dialects", nargs="+", default=DIALECTS)
    p.add_argument("--max-per-dialect", type=int, default=None, help="cap clips per dialect (speed runs)")
    p.add_argument("--split", default="test", choices=["train", "dev", "test"])
    p.add_argument("--adapter", default=None, help="LoRA folder to evaluate")
    p.add_argument("--out", default="lora-swissdial")
    p.add_argument("--epochs", type=float, default=1)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--rank", type=int, default=32)
    p.add_argument("--batch-size", type=int, default=4)
    p.add_argument("--grad-accum", type=int, default=4)
    p.add_argument("--eval-steps", type=int, default=200)
    p.add_argument("--workers", type=int, default=0, help="keep 0 on Windows")
    args = p.parse_args()
    {"check": cmd_check, "train": cmd_train, "eval": cmd_eval}[args.command](args)
