# CSS Voicebot — Talking Avatars (`Wan2.2-S2V-14B`)

Audio-driven realistic talking-head videos for the three selected avatars (**Lukas**, **Jonas**, **Nora**), generated on Hugging Face Jobs (`h200`, 141 GB VRAM) using **`Wan-AI/Wan2.2-S2V-14B`** (Apache-2.0).

## View locally

From the repository root:

```bash
python3 -m http.server 8090
```

Open: `http://127.0.0.1:8090/Amine_prompt_injection/talking/`

## Re-run on Hugging Face Jobs

```bash
uvx --from huggingface_hub hf jobs uv run \
  --flavor h200 \
  --secrets HF_TOKEN \
  --timeout 60m \
  --name css-talking-avatars \
  Amine_prompt_injection/talking/job_wan_s2v.py \
  Yacinedh/css-talking-avatars
```
