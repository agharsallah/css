# LongCat-Video-Avatar test: a photoreal video of our adviser

Question: does an audio-driven video model look much more real than the 3D TalkingHead avatar? One cached answer,
rendered once, compared side by side.

- Model: [LongCat-Video-Avatar 1.6](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) (Meituan, MIT),
  image + audio → video, 8-step distilled mode, 25 fps, 480p.
- Portrait: `inputs/woman.png`, a still of our Rocketbox woman from the avatar page (no photo of a real person).
- Audio: `inputs/a038.wav`, the cached A-038 answer (22.1 s, Heidi), made by `make_inputs.py` from `avatar/cache/`.
- Runs on a Hugging Face Job, one H200 (141 GB, $5/h). Expected: ~15 min setup and weights, ~10–20 min render,
  so roughly $3–4. Timeout 90 min, so at most $7.50.

## Results (2026-12-05)

| Run | Portrait | Output | H200 time |
|---|---|---|---|
| `a038_480p` | 3D still (`woman.png`) | 544×736, 22.9 s | 11 min |
| `a038_photo_720p` | photoreal (`woman_photo.png`, from `make_photoreal.py`, Qwen-Image-Edit) | 832×1088, 22.9 s | 27 min |
| `a038_m_photo_720p` | photoreal man (`man_photo.png`, Qwen-Image from a description), Thomas's voice | 832×1088, 22.9 s | 28 min |
| `greeting_f_720p`, `greeting_m_720p` | both photoreal portraits, the "Begrüssen" greetings, one job (`INPUT="greeting_f greeting_m" SEGMENTS=3`) | 832×1088, 10.1 s each | 25 min |

The man: editing the 3D still kept its East Asian-looking face whatever the prompt said; the team wanted a
Central European adviser, so `make_photoreal.py man` generates him from a description instead.
Both 720p videos are in the avatar page's video mode (`avatar/web/videos/`).

The model keeps the look of the portrait: from the 3D still the motion is natural but the face stays a game
character; from the photoreal portrait the result looks like a filmed person (gestures, clasped hands, lip sync,
blinks). ~1 min per 3.2 s of speech at 480p, ~3.5 min at 720p: only for answers rendered in advance.
The first run failed on `tritonserverclient==0.0.6` (not on PyPI); `job.sh` now skips it.

## Run

From the repo root, in PowerShell (`hf` is the Hugging Face CLI, run through uv; nothing to install):

```powershell
function hf { uvx --from huggingface_hub hf @args }
hf auth login                                              # once, with a write token
hf auth whoami                                             # shows your user name
$user = "<your user name, or the org that holds the credits>"
hf repos create "$user/css-longcat-test" --repo-type dataset --private
hf upload "$user/css-longcat-test" research/longcat-avatar . --repo-type dataset
hf jobs run --detach --flavor h200 --timeout 90m --secrets HF_TOKEN -e REPO="$user/css-longcat-test" `
  pytorch/pytorch:2.6.0-cuda12.4-cudnn9-devel `
  bash -c 'pip install -q huggingface_hub && hf download $REPO --repo-type dataset --local-dir /work > /dev/null && bash /work/job.sh'
hf jobs logs <job id>                                      # follow
hf download "$user/css-longcat-test" --repo-type dataset --include "outputs/*" --local-dir research/longcat-avatar
```

If the credits belong to an organisation, add `--namespace <org>` to `hf jobs run` so the job is billed there.

### Waiting loops (the voicebot app between answers)

`inputs/idle_f.json`, `inputs/idle_m.json`: each portrait listening in silence (`inputs/idle.wav`, 10.2 s of faint
noise; the prompt asks for a closed mouth, calm breathing, blinks, a slight nod). One job, both people, 3 segments
(10.1 s) at 720p: ~25 min on the H200, about $2-3 with setup. Upload the folder again first (the new inputs), then:

```powershell
hf jobs run --detach --flavor h200 --timeout 60m --secrets HF_TOKEN -e REPO="$user/css-longcat-test" `
  -e INPUT="idle_f idle_m" -e SEGMENTS=3 -e RESOLUTION=720p `
  pytorch/pytorch:2.6.0-cuda12.4-cudnn9-devel `
  bash -c 'pip install -q huggingface_hub && hf download $REPO --repo-type dataset --local-dir /work > /dev/null && bash /work/job.sh'
hf download "$user/css-longcat-test" --repo-type dataset --include "outputs/idle_*" --local-dir research/longcat-avatar
python avatar/make_video_loops.py     # -> avatar/web/videos/idle_f.mp4, idle_m.mp4: the app uses them at once
```
`SEGMENTS` (default 7) and `RESOLUTION` (`480p` / `720p`) can be passed with `-e`.
