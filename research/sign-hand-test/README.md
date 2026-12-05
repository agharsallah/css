# Can a video model make the photoreal avatar sign? (hand test, 2026-12-05)

Question: before paying a DSGS signer, would motion transfer keep the handshapes that sign language needs?

- **Driving video:** our own 3D avatar (no real person), recorded from the avatar page:
  `inputs/driving.mp4` (open palm, index finger, OK, thumbs up; 7 s) and `inputs/driving_short.mp4` (77 frames,
  2.6 s: index finger, then OK).
- **Model:** Wan2.2-Animate-14B (Apache-2.0), animation mode, `inputs/f.jpg` as the character.
  640×832 area, 15 steps. HF Jobs, one H200: `job.sh` (setup 3.5 min, preprocessing 2 min, generation 1:45).
- **Cost:** $1.41 for three runs (two stopped early on missing packages). The last one took 8.8 min.

## Result: no

| Driving (3D) | Generated |
|---|---|
| Index finger up, the other fingers closed | Index **and thumb** extended: an "L" |
| OK (thumb and index form a ring) | Pointing hand / "L": **the ring is gone** |

The body, arm path, timing and face transfer well (`outputs/side_by_side.mp4`). The fingers are invented:
the model is driven by a body skeleton (`outputs/pose_f.mp4`), not by the finger shapes. In sign language
the handshape carries the meaning, so this would show wrong signs. See `outputs/hands_zoom.png`.

Not usable for DSGS. Options are a signer video shown next to the avatar, or a 3D avatar driven by
sign-language motion data.
