# /// script
# requires-python = ">=3.10,<3.12"
# dependencies = ["ace-step @ git+https://github.com/ace-step/ACE-Step.git", "huggingface_hub>=0.34", "setuptools<81", "torch==2.7.1", "torchaudio==2.7.1", "torchvision==0.22.1"]
# ///
"""Score for the film: open-weights music model ACE-Step (Apache-2.0), instrumental, three seeds to choose from.
Usage: music.py <dataset-repo> <seconds>. Results go to music/ in the repo."""
import os
import sys
from pathlib import Path

from acestep.pipeline_ace_step import ACEStepPipeline
from huggingface_hub import HfApi

repo, seconds = sys.argv[1], float(sys.argv[2])
out = Path("music")
out.mkdir(exist_ok=True)

PROMPT = (
    "instrumental, cinematic ambient, warm felt piano, soft string pad, gentle pulsing synth arpeggio, "
    "hopeful, calm, modern, minimal, 92 bpm, slow build, clean mix, documentary, tech keynote"
)

pipe = ACEStepPipeline(checkpoint_dir=None, dtype="bfloat16", torch_compile=False)
for seed in (11, 23, 47):
    p = out / f"score_seed{seed}.wav"
    pipe(audio_duration=seconds, prompt=PROMPT, lyrics="[instrumental]", infer_step=60, guidance_scale=15.0,
         manual_seeds=[seed], save_path=str(p), format="wav")
    print("wrote", p, flush=True)

(out / "prompt.txt").write_text(PROMPT)
HfApi(token=os.environ["HF_TOKEN"]).upload_folder(folder_path=str(out), path_in_repo="music", repo_id=repo, repo_type="dataset")
print("uploaded to", repo)
