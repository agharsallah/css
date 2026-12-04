# Fine-tuning whisper-large-v3 for Swiss German

One LoRA adapter, trained on all dialects and merged back into whisper-large-v3, so Speech-in
still runs one model. The 10 CSS clips are never trained on: `manifest.py` and `train_lora.py`
both refuse their audio and any near-copy of their questions.

```
generated clips (TSV)─┐
STT4SG-350 (TSV)     ─┼─> manifest.py ─> train.jsonl / dev.jsonl (speaker-disjoint)
Swiss Parliaments    ─┘                         │
                                    train_lora.py (LoRA r=32, bf16)
                                                │
                       export.py (merge + CTranslate2) ─> models/whisper-large-v3-ch
                                                │
                    evaluate.py: dev WER per dialect + CSS WER + language ID, base vs. fine-tune
```

## 1. Data

| Source | What | Licence | How |
|---|---|---|---|
| Generated clips (e.g. ElevenLabs) | insurance sentences in Swiss German voices | check the provider's terms | TSV with file, Standard German text, dialect, voice; then `manifest.py tsv` (voice as speaker) |
| STT4SG-350 | ~343 h, many speakers, dialect region per clip | check before use; registration needed | download, then `manifest.py tsv` |
| Swiss Parliaments Corpus | Bernese parliament speech | not stated on the HF card | `manifest.py spc` (smoke tests only) |

Aim for 2–10 hours, with at least two speakers per dialect so the dev set can score every
dialect. Mix generated clips with real speech: synthetic audio alone can make real speakers worse.
Keep audio out of git (`recordings/` and `work/` are ignored).

```powershell
# training venv
.\.venv-train\Scripts\Activate.ps1
python src/finetune/manifest.py tsv --index D:/stt4sg/train.tsv --audio-dir D:/stt4sg/clips `
    --audio-col path --text-col sentence --dialect-col dialect_region --speaker-col client_id `
    --source stt4sg --out work/all.jsonl          # check the column names in your copy first
python src/finetune/manifest.py split work/all.jsonl --dev-share 0.1
```

## 2. Train

```powershell
# laptop, 8 GB (RTX 5060): about 1 clip per second
python src/finetune/train_lora.py --train work/train.jsonl --dev work/dev.jsonl --out work/lora
# rented A10G / A100: same command plus
#   --batch 8 --accum 2
```

The dev loss is printed every 100 steps, and the best adapter is kept in `work/lora/best`
(a few MB).

### On a Hugging Face GPU instead (paid from HF credits)

```powershell
hf auth login                                                       # once, token with write access
python src/finetune/hf_job.py upload                                # work/train+dev -> private dataset repo
python src/finetune/hf_job.py launch --flavor a10g-small --timeout 30m -- --max-steps 30   # cheap smoke run first
python src/finetune/hf_job.py logs
python src/finetune/hf_job.py launch --flavor a10g-large --timeout 3h                     # the real run
python src/finetune/hf_job.py fetch                                 # -> models/whisper-large-v3-ch
```

The job trains, merges and converts on the remote GPU, then pushes everything to a private
model repo. Only fingerprints of the CSS clips leave this machine, never the clips themselves,
so the guard runs remotely too. `--timeout` is a hard stop on cost. `status` lists jobs and
`cancel` stops one.

## 3. Export and compare

```powershell
python src/finetune/export.py --adapter work/lora/best --out models/whisper-large-v3-ch

# runtime venv
.\.venv\Scripts\Activate.ps1
python src/finetune/evaluate.py --dev work/dev.jsonl --name base
$env:STT_MODEL_DIR = "models/whisper-large-v3-ch"
python src/dialect_id.py train work/dialect.jsonl   # dialect classifier for the new encoder
python src/finetune/evaluate.py --dev work/dev.jsonl --name finetuned
```

`evaluate.py` prints a table with every model it has seen. **Keep the fine-tune only if** dev
WER drops, CSS WER does not rise, and CSS language ID stays at 100%. Then start the server with
`STT_MODEL_DIR` set.
