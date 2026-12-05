"""signer.mp4 -> film/media/signer_landmarks.json: 21-point hand landmarks per frame at 25 fps.

Run from the sign-language backend (it has MediaPipe):
    cd sign-language/backend && uv run --extra import python ../../demo-video/work/landmarks.py
Uses the same hand_landmarker.task model and options as sign_api.importers.video.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from sign_api.importers.video import HAND_MODEL, _model

HERE = Path(__file__).resolve().parent
SRC = HERE / "gen" / "video" / "signer.mp4"
OUT = HERE / "film" / "media" / "signer_landmarks.json"
FPS = 25


def main() -> int:
    model = _model(HAND_MODEL, Path.home() / ".cache" / "css-demo")
    hands = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.3, min_hand_presence_confidence=0.3, min_tracking_confidence=0.3))
    cap = cv2.VideoCapture(str(SRC))
    if not cap.isOpened():
        print(f"cannot open {SRC}", file=sys.stderr)
        return 1
    src_fps = cap.get(cv2.CAP_PROP_FPS) or FPS
    n_src = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_out = int(round(n_src / src_fps * FPS))
    frames = []
    for k in range(n_out):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(n_src - 1, int(round(k / FPS * src_fps))))
        ok, bgr = cap.read()
        if not ok:
            break
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        res = hands.detect_for_video(image, int(k * 1000 / FPS))
        frames.append([[[round(p.x, 4), round(p.y, 4)] for p in h] for h in res.hand_landmarks[:2]])
    cap.release()
    hands.close()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"fps": FPS, "width": width, "height": height, "frames": frames},
                              separators=(",", ":")))
    hit = sum(1 for f in frames if f)
    two = sum(1 for f in frames if len(f) == 2)
    print(f"{len(frames)} frames ({width}x{height}, source {src_fps:.2f} fps), "
          f"{hit} with a hand ({100 * hit / max(1, len(frames)):.0f} %), {two} with two -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
