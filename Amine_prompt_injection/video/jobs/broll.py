# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["torch", "diffusers>=0.35", "transformers>=4.51", "accelerate", "ftfy", "imageio", "imageio-ffmpeg", "sentencepiece", "huggingface_hub>=0.34"]
# ///
"""B-roll for the film: open-weights video model Wan 2.2 T2V-A14B (Apache-2.0), 720p, 5 s per shot, two takes each.
Hands and objects only, no faces. Usage: broll.py <dataset-repo> [shot,shot] [takes] [steps]. Results go to broll/ in the repo."""
import os
import sys
from pathlib import Path

import torch
from diffusers import AutoencoderKLWan, WanPipeline
from diffusers.utils import export_to_video
from huggingface_hub import HfApi

repo = sys.argv[1]
only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
takes = range(1, int(sys.argv[3]) + 1) if len(sys.argv) > 3 else (1, 2)
steps = int(sys.argv[4]) if len(sys.argv) > 4 else 40
out = Path("broll")
out.mkdir(exist_ok=True)

LOOK = ("cinematic, shot on 35mm film, shallow depth of field, warm tungsten evening light from a table lamp, "
        "soft film grain, gentle slow camera push-in, realistic, high detail, Swiss apartment kitchen")
SHOTS = {
    "bill": "Close-up of a person's hands holding a printed medical invoice letter above a wooden kitchen table, "
            "a cup of tea beside it, the hands hesitate and tilt the paper as if reading it again, no face visible. " + LOOK,
    "phone": "Close-up of a smartphone lying on a wooden kitchen table next to a printed invoice letter, a hand reaches in "
             "and picks up the phone, the screen glows softly and is out of focus, no face visible. " + LOOK,
    "relief": "Close-up of hands folding a printed letter in half and placing it on a wooden kitchen table next to a cup of tea "
              "and a smartphone lying face down, calm relaxed movement, no face visible. " + LOOK,
}
NEG = ("faces, text, watermark, logo, subtitles, deformed hands, extra fingers, blurry, low quality, jpeg artifacts, "
       "oversaturated, cartoon, static frame, morphing")

model_id = "Wan-AI/Wan2.2-T2V-A14B-Diffusers"
vae = AutoencoderKLWan.from_pretrained(model_id, subfolder="vae", torch_dtype=torch.float32)
pipe = WanPipeline.from_pretrained(model_id, vae=vae, torch_dtype=torch.bfloat16).to("cuda")

api = HfApi(token=os.environ["HF_TOKEN"])
for name, prompt in SHOTS.items():
    if only and name not in only:
        continue
    for take in takes:
        g = torch.Generator("cuda").manual_seed(100 * take + len(name))
        frames = pipe(prompt=prompt, negative_prompt=NEG, height=720, width=1280, num_frames=81,
                      guidance_scale=4.0, guidance_scale_2=3.0, num_inference_steps=steps, generator=g).frames[0]
        p = out / f"{name}_take{take}.mp4"
        export_to_video(frames, str(p), fps=16)
        print("wrote", p, flush=True)
        # Upload as we go, so a timeout still leaves the finished shots.
        api.upload_file(path_or_fileobj=str(p), path_in_repo=f"broll/{p.name}", repo_id=repo, repo_type="dataset")
print("uploaded to", repo)
