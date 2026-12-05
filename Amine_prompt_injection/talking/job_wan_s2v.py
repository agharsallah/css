# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "torch>=2.5.0",
#   "torchvision>=0.20.0",
#   "torchaudio>=2.5.0",
#   "diffusers>=0.32.0",
#   "transformers>=4.49.0,<=4.51.3",
#   "tokenizers>=0.20.3",
#   "accelerate>=1.1.1",
#   "safetensors>=0.4.5",
#   "huggingface_hub>=0.34.0",
#   "opencv-python-headless>=4.9.0",
#   "einops>=0.8.0",
#   "peft>=0.13.0",
#   "easydict>=1.13",
#   "ftfy>=6.2.0",
#   "sentencepiece>=0.2.0",
#   "librosa>=0.10.2",
#   "soundfile>=0.12.1",
#   "imageio>=2.35.0",
#   "imageio-ffmpeg>=0.5.1",
#   "tqdm>=4.66.0",
#   "pillow>=10.0.0",
#   "numpy>=1.26.0,<2.3.0",
# ]
# ///
"""Generate ultra-realistic talking-head videos on HF H200 GPU with Wan2.2-S2V-14B (Apache-2.0).

Usage: uv run job_wan_s2v.py <dataset-repo> [--only id1,id2] [--steps 40] [--area 589824]
Downloads inputs/ from <dataset-repo>, runs Wan-AI/Wan2.2-S2V-14B in full bf16 precision,
muxes frame-accurate H.264 + AAC audio, and uploads each finished MP4 to outputs/ immediately.
"""

import argparse
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import types
import urllib.request
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import torch
import torch.nn.functional as F
from huggingface_hub import HfApi, hf_hub_download, snapshot_download


def install_wan22_code(target_dir: Path) -> Path:
    """Download official Wan-Video/Wan2.2 repo tarball without requiring git."""
    repo_root = target_dir / "Wan2.2-main"
    if not repo_root.exists():
        print("[setup] Downloading Wan-Video/Wan2.2 source archive...", flush=True)
        url = "https://github.com/Wan-Video/Wan2.2/archive/refs/heads/main.tar.gz"
        with urllib.request.urlopen(url, timeout=60) as resp:
            data = resp.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
            tf.extractall(target_dir)
    sys.path.insert(0, str(repo_root))
    return repo_root


def install_decord_stub_if_missing():
    """Wan2.2 imports decord.VideoReader at module load even when pose_video=None."""
    try:
        import decord  # noqa: F401
    except ModuleNotFoundError:
        import importlib.machinery

        mod = types.ModuleType("decord")
        mod.__spec__ = importlib.machinery.ModuleSpec("decord", loader=None)

        class _DummyVideoReader:
            def __init__(self, *args, **kwargs):
                raise RuntimeError("decord is not installed (only needed for pose_video)")

        mod.VideoReader = _DummyVideoReader
        sys.modules["decord"] = mod


def sdpa_flash_attention(
    q,
    k,
    v,
    q_lens=None,
    k_lens=None,
    dropout_p=0.0,
    softmax_scale=None,
    q_scale=None,
    causal=False,
    window_size=(-1, -1),
    deterministic=False,
    dtype=torch.bfloat16,
    version=None,
):
    """Exact PyTorch SDPA replacement for flash_attn_varlen_func (uses Hopper cuDNN FlashAttention)."""
    out_dtype = q.dtype
    b, lq, nq, c = q.shape
    lk = k.shape[1]

    if q_scale is not None:
        q = q * q_scale

    half_dtypes = (torch.float16, torch.bfloat16)
    compute_dtype = dtype if dtype in half_dtypes else torch.bfloat16

    # Fast path when no per-item variable lengths truncate the sequence
    no_varlen = (
        (q_lens is None or all(int(x) == lq for x in q_lens))
        and (k_lens is None or all(int(x) == lk for x in k_lens))
    )
    if no_varlen:
        q_ = q.to(compute_dtype).transpose(1, 2)
        k_ = k.to(compute_dtype).transpose(1, 2)
        v_ = v.to(compute_dtype).transpose(1, 2)
        out = F.scaled_dot_product_attention(
            q_,
            k_,
            v_,
            attn_mask=None,
            dropout_p=dropout_p,
            is_causal=causal,
            scale=softmax_scale,
        )
        return out.transpose(1, 2).contiguous().to(out_dtype)

    # Exact per-batch variable-length handling
    out = torch.zeros_like(q, dtype=compute_dtype)
    for i in range(b):
        ql = int(q_lens[i]) if q_lens is not None else lq
        kl = int(k_lens[i]) if k_lens is not None else lk
        q_i = q[i : i + 1, :ql].to(compute_dtype).transpose(1, 2)
        k_i = k[i : i + 1, :kl].to(compute_dtype).transpose(1, 2)
        v_i = v[i : i + 1, :kl].to(compute_dtype).transpose(1, 2)
        o_i = F.scaled_dot_product_attention(
            q_i,
            k_i,
            v_i,
            attn_mask=None,
            dropout_p=dropout_p,
            is_causal=causal,
            scale=softmax_scale,
        )
        out[i, :ql] = o_i.transpose(1, 2)[0]
    return out.to(out_dtype)


def patch_wan_attention():
    import wan.modules.attention as attn_mod

    if attn_mod.FLASH_ATTN_2_AVAILABLE or attn_mod.FLASH_ATTN_3_AVAILABLE:
        print("[setup] Native flash_attn detected.", flush=True)
        return

    print("[setup] Patching Wan flash_attention -> exact PyTorch Hopper SDPA.", flush=True)
    attn_mod.flash_attention = sdpa_flash_attention
    patched = []
    for mod_name, mod in list(sys.modules.items()):
        if mod is not None and mod_name.startswith("wan.") and hasattr(mod, "flash_attention"):
            setattr(mod, "flash_attention", sdpa_flash_attention)
            patched.append(mod_name)
    print(f"[setup] Patched flash_attention in: {patched}", flush=True)


def export_video_with_audio(video_tensor: torch.Tensor, audio_path: Path, out_mp4: Path, fps: int = 16):
    """Pipe RGB frames + WAV directly into H.264/AAC MP4 via bundled ffmpeg (zero double-encode)."""
    # video_tensor shape: (C, N, H, W) in [-1, 1]
    frames = (
        ((video_tensor.clamp(-1.0, 1.0) + 1.0) * 127.5)
        .round()
        .to(torch.uint8)
        .permute(1, 2, 3, 0)
        .contiguous()
        .cpu()
        .numpy()
    )
    n_frames, height, width, channels = frames.shape
    assert channels == 3, f"Expected 3 channels, got {frames.shape}"
    print(f"[mux] Exporting {n_frames} frames ({width}x{height} @ {fps}fps) + {audio_path.name} -> {out_mp4.name}", flush=True)

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
        "-i", str(audio_path),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "15",
        "-preset", "slow",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    _, stderr = proc.communicate(input=frames.tobytes())
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {stderr.decode('utf-8', errors='replace')[-2000:]}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset_repo", help="HF dataset repo id (e.g. Yacinedh/css-talking-avatars)")
    parser.add_argument("--only", default="", help="Comma-separated job IDs to run (default: all)")
    parser.add_argument("--steps", type=int, default=40, help="Diffusion sampling steps (default: 40)")
    parser.add_argument("--area", type=int, default=768 * 768, help="Target pixel area (default: 768*768)")
    parser.add_argument("--guide-scale", type=float, default=4.5, help="CFG guidance scale (default: 4.5)")
    parser.add_argument("--shift", type=float, default=3.0, help="Noise schedule shift (default: 3.0)")
    parser.add_argument("--output-prefix", default="outputs", help="Output folder in dataset repo")
    args = parser.parse_args()

    t0 = time.time()
    print(f"[gpu] CUDA available={torch.cuda.is_available()}, device={torch.cuda.get_device_name(0)}", flush=True)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[gpu] VRAM={vram_gb:.1f} GB", flush=True)

    token = os.environ.get("HF_TOKEN")
    api = HfApi(token=token)

    work = Path("/tmp/wan_s2v_work")
    work.mkdir(parents=True, exist_ok=True)
    install_wan22_code(work)
    install_decord_stub_if_missing()

    import wan
    from wan.configs import WAN_CONFIGS

    patch_wan_attention()

    # Download jobs manifest & inputs from dataset repo
    inputs_dir = work / "inputs"
    inputs_dir.mkdir(exist_ok=True)
    outputs_dir = work / "outputs"
    outputs_dir.mkdir(exist_ok=True)

    jobs_path = Path(
        hf_hub_download(
            repo_id=args.dataset_repo,
            filename="inputs/jobs.json",
            repo_type="dataset",
            token=token,
        )
    )
    jobs = json.loads(jobs_path.read_text())
    if args.only:
        allow = {x.strip() for x in args.only.split(",") if x.strip()}
        jobs = [j for j in jobs if j["id"] in allow]
    print(f"[jobs] Running {len(jobs)} avatar(s): {[j['id'] for j in jobs]}", flush=True)

    # Download Wan2.2-S2V-14B weights to fast local NVMe
    ckpt_dir = work / "Wan2.2-S2V-14B"
    print("[model] Downloading Wan-AI/Wan2.2-S2V-14B checkpoints...", flush=True)
    t_dl = time.time()
    snapshot_download(
        repo_id="Wan-AI/Wan2.2-S2V-14B",
        local_dir=str(ckpt_dir),
        token=token,
        ignore_patterns=["assets/*"],
    )
    print(f"[model] Download ready in {time.time() - t_dl:.1f}s", flush=True)

    # Load WanS2V pipeline once into VRAM (fits easily in H200 141GB!)
    cfg = WAN_CONFIGS["s2v-14B"]
    offload = vram_gb < 95.0
    print(f"[model] Initializing WanS2V (offload_model={offload}, init_on_cpu={offload})...", flush=True)
    t_load = time.time()
    wan_s2v = wan.WanS2V(
        config=cfg,
        checkpoint_dir=str(ckpt_dir),
        device_id=0,
        rank=0,
        t5_fsdp=False,
        dit_fsdp=False,
        use_sp=False,
        t5_cpu=offload,
        init_on_cpu=offload,
        convert_model_dtype=True,
    )
    print(f"[model] Loaded in {time.time() - t_load:.1f}s", flush=True)

    for job in jobs:
        t_job = time.time()
        print(f"\n=== [{job['id']}] {job['name']} ({job['style']}) ===", flush=True)
        img_path = Path(
            hf_hub_download(
                repo_id=args.dataset_repo,
                filename=f"inputs/{job['image']}",
                repo_type="dataset",
                token=token,
            )
        )
        aud_path = Path(
            hf_hub_download(
                repo_id=args.dataset_repo,
                filename=f"inputs/{job['audio']}",
                repo_type="dataset",
                token=token,
            )
        )

        video = wan_s2v.generate(
            input_prompt=job["prompt"],
            ref_image_path=str(img_path),
            audio_path=str(aud_path),
            enable_tts=False,
            tts_prompt_audio=None,
            tts_prompt_text=None,
            tts_text=None,
            num_repeat=None,
            pose_video=None,
            max_area=args.area,
            infer_frames=80,
            shift=args.shift,
            sample_solver="unipc",
            sampling_steps=args.steps,
            guide_scale=args.guide_scale,
            n_prompt=job.get("negative_prompt", ""),
            seed=job.get("seed", 42),
            offload_model=offload,
            init_first_frame=True,
        )

        out_mp4 = outputs_dir / job["output"]
        export_video_with_audio(video, aud_path, out_mp4, fps=cfg.sample_fps)
        del video
        torch.cuda.empty_cache()

        dest = f"{args.output_prefix}/{out_mp4.name}"
        api.upload_file(
            path_or_fileobj=str(out_mp4),
            path_in_repo=dest,
            repo_id=args.dataset_repo,
            repo_type="dataset",
        )
        print(f"=== [{job['id']}] Done & uploaded to {dest} in {time.time() - t_job:.1f}s ===", flush=True)

    print(f"\n[done] All {len(jobs)} talking avatar videos completed in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
