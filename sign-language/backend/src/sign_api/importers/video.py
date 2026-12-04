"""Video file -> landmark frames, with the same MediaPipe models and hand assignment as the web app
(frontend/src/landmarks/mediapipe.ts), so imported samples look like live recordings to the recognizer."""

from __future__ import annotations

import logging
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..models import Frame

log = logging.getLogger(__name__)

HAND_MODEL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/"
              "hand_landmarker.task")
POSE_MODEL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/"
              "pose_landmarker_lite.task")
L_WRIST, R_WRIST = 15, 16


@dataclass
class VideoLandmarks:
    frames: list[Frame]
    aspect: float
    fps: float


def _model(url: str, cache: Path) -> Path:
    path = cache / url.rsplit("/", 1)[-1]
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        log.info("downloading %s", url)
        urllib.request.urlretrieve(url, path)  # noqa: S310 - fixed https URL
    return path


def _r(v: float) -> float:
    return round(float(v), 4)


class VideoLandmarker:
    """Reusable: one instance per process. Each video gets fresh landmarkers (MediaPipe VIDEO mode keeps state)."""

    def __init__(self, cache_dir: Path):
        try:
            import cv2  # noqa: F401
            import mediapipe  # noqa: F401
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise RuntimeError("video import needs MediaPipe: run `uv sync --extra import`") from exc
        self.hand_model = _model(HAND_MODEL, cache_dir)
        self.pose_model = _model(POSE_MODEL, cache_dir)

    def _landmarkers(self):
        from mediapipe.tasks.python import BaseOptions, vision

        hands = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(self.hand_model)),
            running_mode=vision.RunningMode.VIDEO, num_hands=2,
            min_hand_detection_confidence=0.5, min_tracking_confidence=0.5))
        pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(self.pose_model)),
            running_mode=vision.RunningMode.VIDEO, num_poses=1))
        return hands, pose

    def extract(self, video: Path, max_frames: int = 600) -> VideoLandmarks:
        import cv2
        import mediapipe as mp

        cap = cv2.VideoCapture(str(video))
        if not cap.isOpened():
            raise ValueError(f"cannot open {video}")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        width, height = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        hands_lm, pose_lm = self._landmarkers()
        frames: list[Frame] = []
        try:
            i = 0
            while len(frames) < max_frames:
                ok, bgr = cap.read()
                if not ok:
                    break
                ts = int(i * 1000 / fps)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                pose_res, hand_res = pose_lm.detect_for_video(image, ts), hands_lm.detect_for_video(image, ts)
                frames.append(self._frame(ts, pose_res, hand_res))
                i += 1
        finally:
            cap.release()
            hands_lm.close()
            pose_lm.close()
        return VideoLandmarks(frames=frames, aspect=round(width / height, 4) if height else 1.0, fps=fps)

    @staticmethod
    def _frame(ts: int, pose_res, hand_res) -> Frame:
        pose = pose_res.pose_landmarks[0] if pose_res.pose_landmarks else None
        out = {"t": float(ts), "pose": [[_r(p.x), _r(p.y), _r(p.z), _r(p.visibility or 0)] for p in pose]
               if pose else None, "left_hand": None, "right_hand": None}
        hands = hand_res.hand_landmarks[:2]
        pts = [[[_r(p.x), _r(p.y), _r(p.z)] for p in h] for h in hands]
        if pose and hands:
            # same rule as the web app: each hand goes to the side of the nearest pose wrist
            def d(h, w):
                return (h[0].x - pose[w].x) ** 2 + (h[0].y - pose[w].y) ** 2

            if len(hands) == 1:
                out["left_hand" if d(hands[0], L_WRIST) < d(hands[0], R_WRIST) else "right_hand"] = pts[0]
            else:
                keep = d(hands[0], L_WRIST) + d(hands[1], R_WRIST) <= d(hands[0], R_WRIST) + d(hands[1], L_WRIST)
                out["left_hand"], out["right_hand"] = (pts[0], pts[1]) if keep else (pts[1], pts[0])
        else:
            for h, cats in zip(pts, hand_res.handedness, strict=False):
                side = "left_hand" if cats and cats[0].category_name == "Left" else "right_hand"
                out[side] = out[side] or h
        return Frame(**out)
