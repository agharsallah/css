# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = ["chatterbox-tts", "huggingface_hub>=0.34", "torchaudio", "setuptools<81"]
# ///
"""Narration for the film: one WAV per voice-over line, two takes each, open-weights TTS (Chatterbox, MIT).
Lines come from narration/vo_lines.json in the dataset repo argv[1]; results go back to narration/ there."""
import json
import os
import sys
from pathlib import Path

import torch
import torchaudio as ta
from chatterbox.tts import ChatterboxTTS
from huggingface_hub import HfApi

from huggingface_hub import hf_hub_download

repo = sys.argv[1]
lines = json.loads(Path(hf_hub_download(repo, "narration/vo_lines.json", repo_type="dataset")).read_text())
out = Path("narration")
out.mkdir(exist_ok=True)

model = ChatterboxTTS.from_pretrained(device="cuda")
for i, line in enumerate(lines):
    for take in (1, 2):
        torch.manual_seed(1000 * take + i)
        # Calm, warm narrator: low exaggeration, slightly lower cfg for a slower pace.
        wav = model.generate(line["text"], exaggeration=0.35, cfg_weight=0.4, temperature=0.7)
        p = out / f"vo_{i:02d}_take{take}.wav"
        ta.save(str(p), wav, model.sr)
        print(p, round(wav.shape[-1] / model.sr, 2), "s", flush=True)

(out / "lines.json").write_text(json.dumps(lines, ensure_ascii=False, indent=1))
HfApi(token=os.environ["HF_TOKEN"]).upload_folder(folder_path=str(out), path_in_repo="narration", repo_id=repo, repo_type="dataset")
print("uploaded to", repo)
