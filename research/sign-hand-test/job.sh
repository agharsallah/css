#!/usr/bin/env bash
# Runs inside a Hugging Face Job (image pytorch/pytorch:2.6.0-cuda12.4-cudnn9-devel, one H200).
# /work/sign-hand-test holds inputs/driving.mp4 (our 3D avatar showing four handshapes) and inputs/$WHO.jpg (the
# photoreal portrait). Wan2.2-Animate-14B (Apache-2.0), animation mode, moves the portrait like the driving video.
# Question: do the fingers survive? Uploads the video and the extracted pose track to $REPO/sign-hand-test/outputs/.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
WHO=${WHO:-f}
DRIVING=${DRIVING:-driving_short}  # 77 frames = one segment (2.6 s at 30 fps): index finger, then OK
AREA=${AREA:-"640 832"}            # pixel area for preprocessing and generation (the portrait is 832 x 1088)
IN=/work/sign-hand-test/inputs
t0=$(date +%s); stamp() { echo "[$(( $(date +%s) - t0 ))s] $*"; }

stamp "system packages"
apt-get update -qq && apt-get install -y -qq git ffmpeg libgl1 libglib2.0-0 > /dev/null

stamp "code"
git clone -q --depth 1 https://github.com/Wan-Video/Wan2.2 /code
cd /code

stamp "python packages (torch 2.6 from the image is kept)"
pip install -q huggingface_hub ninja psutil packaging
pip install -q "https://github.com/Dao-AILab/flash-attention/releases/download/v2.7.4.post1/flash_attn-2.7.4.post1+cu12torch2.6cxx11abiFALSE-cp311-cp311-linux_x86_64.whl"
grep -viE '^(torch|torchvision|torchaudio|flash.attn)([=<> ]|$)' requirements.txt > /tmp/req.txt
grep -viE 'sam2' requirements_animate.txt >> /tmp/req.txt
if ! pip install -q -r /tmp/req.txt; then
  stamp "  one at a time, skipping what does not install"
  while read -r p; do [ -z "$p" ] || [[ "$p" == \#* ]] || pip install -q "$p" || echo "SKIPPED $p"; done < /tmp/req.txt
fi
# SAM2 is only used for the replacement mask; installed without its CUDA extension in case the code imports it.
SAM2_BUILD_CUDA=0 pip install -q "git+https://github.com/facebookresearch/sam2.git" || echo "SKIPPED sam2"
# Imported by the preprocessing code but not in its requirements files.
pip install -q moviepy decord onnxruntime hydra-core omegaconf loguru matplotlib \
  librosa modelscope GitPython scipy peft av
python -c "import torch, flash_attn; print('torch', torch.__version__, torch.cuda.get_device_name(0))"
# Fail here, before the 60 GB download, if anything is still missing.
(cd wan/modules/animate/preprocess && python -c "import process_pipepline; print('preprocess imports ok')")
python generate.py --help > /dev/null && echo "generate imports ok"

stamp "weights"
hf download Wan-AI/Wan2.2-Animate-14B --local-dir /ckpt --exclude "process_checkpoint/FLUX*" "relighting_lora*" > /dev/null
du -sh /ckpt/* /ckpt/process_checkpoint/* || true

stamp "preprocess (pose + face from the driving video)"
python wan/modules/animate/preprocess/preprocess_data.py --ckpt_path /ckpt/process_checkpoint \
  --video_path "$IN/$DRIVING.mp4" --refer_path "$IN/$WHO.jpg" --save_path /pre --resolution_area $AREA
ls -la /pre

stamp "generate"
mkdir -p /out
python generate.py --task animate-14B --ckpt_dir /ckpt --src_root_path /pre --refert_num 1 --offload_model False --sample_steps "${STEPS:-15}" \
  --save_file "/out/hands_$WHO.mp4"
cp /pre/src_pose.mp4 "/out/pose_$WHO.mp4" 2>/dev/null || true
ls -la /out

stamp "upload"
hf upload "$REPO" /out sign-hand-test/outputs --repo-type dataset
stamp "done"
