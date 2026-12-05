#!/usr/bin/env bash
# Runs inside a Hugging Face Job (image pytorch/pytorch:2.6.0-cuda12.4-cudnn9-devel, one H200).
# The private dataset repo $REPO (this folder) is in /work. Renders inputs/a038.json with LongCat-Video-Avatar 1.6
# (MIT) and uploads the video to $REPO/outputs/.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
SEGMENTS=${SEGMENTS:-7}        # 25 fps: 3.72 s + 3.2 s per extra segment; 7 covers the 22.1 s answer
RESOLUTION=${RESOLUTION:-480p}
INPUT=${INPUT:-a038}           # inputs/$INPUT.json; several, separated by spaces
NAME=${NAME:-${INPUT}_${RESOLUTION}}
t0=$(date +%s); stamp() { echo "[$(( $(date +%s) - t0 ))s] $*"; }

stamp "system packages"
apt-get update -qq && apt-get install -y -qq git ffmpeg libsndfile1 > /dev/null

stamp "code"
git clone -q --depth 1 https://github.com/meituan-longcat/LongCat-Video /code
cd /code

stamp "python packages (torch 2.6 from the image is kept)"
pip install -q huggingface_hub ninja psutil packaging
pip install -q "https://github.com/Dao-AILab/flash-attention/releases/download/v2.7.4.post1/flash_attn-2.7.4.post1+cu12torch2.6cxx11abiFALSE-cp311-cp311-linux_x86_64.whl"
grep -viE '^(torch|torchvision|torchaudio|flash.attn)([=<> ]|$)' requirements.txt > /tmp/req.txt
# libsndfile1 is a system library (apt above); tritonserverclient 0.0.6 is not on PyPI (not used for local runs)
grep -viE '^(libsndfile1|tritonserverclient)' requirements_avatar.txt >> /tmp/req.txt
if ! pip install -q -r /tmp/req.txt; then
  stamp "  one at a time, skipping what does not install"
  while read -r p; do [ -z "$p" ] || [[ "$p" == \#* ]] || pip install -q "$p" || echo "SKIPPED $p"; done < /tmp/req.txt
fi
python -c "import torch, flash_attn; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.get_device_name(0))"

stamp "weights"
# From the base model only the text encoder, tokenizer, VAE and scheduler are used.
hf download meituan-longcat/LongCat-Video --local-dir weights/LongCat-Video \
  --include "tokenizer/*" "text_encoder/*" "vae/*" "scheduler/*" > /dev/null
hf download meituan-longcat/LongCat-Video-Avatar-1.6 --local-dir weights/LongCat-Video-Avatar-1.6 \
  --exclude "base_model_int8/*" > /dev/null
# If 1.6 ships only its LoRAs, the rest comes from 1.5 (same model type underneath).
for d in base_model whisper-large-v3 vocal_separator scheduler; do
  if [ ! -d "weights/LongCat-Video-Avatar-1.6/$d" ]; then
    stamp "  $d from 1.5"
    hf download meituan-longcat/LongCat-Video-Avatar-1.5 --local-dir weights/LongCat-Video-Avatar-1.6 --include "$d/*" > /dev/null
  fi
done
du -sh weights/* weights/LongCat-Video-Avatar-1.6/*

# INPUT may list several inputs ("greeting_f greeting_m"): one job, the setup paid once. Each is uploaded as soon
# as it is done, to outputs/<input>_<resolution> (NAME only names a single input).
for inp in $INPUT; do
  name=$NAME; [ "$INPUT" = "$inp" ] || name="${inp}_${RESOLUTION}"
  stamp "render $inp: $SEGMENTS segments, $RESOLUTION"
  rm -rf /out
  torchrun --nproc_per_node=1 run_demo_avatar_single_audio_to_video.py --context_parallel_size=1 \
    --checkpoint_dir=weights/LongCat-Video-Avatar-1.6 --stage_1=ai2v --input_json="/work/inputs/$inp.json" \
    --use_distill --lora_path loraB/lora.safetensors --model_type avatar-v1.6 --mix_steps=4 --mix_alpha=1.0 \
    --resolution="$RESOLUTION" --num_segments="$SEGMENTS" --output_dir=/out
  ls -la /out
  stamp "upload $inp"
  hf upload "$REPO" /out "outputs/$name" --repo-type dataset
done
stamp "done"
