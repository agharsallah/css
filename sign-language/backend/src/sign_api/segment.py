"""Cut a clip into the parts that are one sign each.

    signs(features, cfg)   sentence mode: a sign ends when the hands go down / out of view, or stay still for
                           cfg.rest_frames frames. Still frames are trimmed.
    holds(features, cfg)   fingerspelling mode: the opposite. Letters and digits are held handshapes, so a letter
                           is a run of still frames with the hands up; the movements between letters are dropped.

Both return (start, end) frame index pairs, end exclusive. Replace or extend this module for a learned segmenter.
"""

from __future__ import annotations

import numpy as np

from .features import hand_speed, hands_down, hands_present
from .settings import SegmentationSettings


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) of every run of True."""
    runs, start = [], None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(mask)))
    return runs


def _still(features: np.ndarray, cfg: SegmentationSettings) -> np.ndarray:
    return hand_speed(features) < cfg.rest_speed


def _split_long(runs: list[tuple[int, int]], max_frames: int) -> list[tuple[int, int]]:
    out = []
    for s, e in runs:
        while e - s > max_frames:
            out.append((s, s + max_frames))
            s += max_frames
        out.append((s, e))
    return out


def _trim_still(features: np.ndarray, start: int, end: int, cfg: SegmentationSettings,
                margin: int = 2) -> tuple[int, int]:
    """Drop still frames at both ends of a segment (hands raised but not yet moving)."""
    speed = hand_speed(features[start:end])
    moving = np.flatnonzero(speed >= cfg.rest_speed)
    if len(moving) < cfg.min_frames // 2:
        return start, end
    return max(start, start + int(moving[0]) - 1 - margin), min(end, start + int(moving[-1]) + 1 + margin)


def signs(features: np.ndarray, cfg: SegmentationSettings) -> list[tuple[int, int]]:
    """A pause is at least cfg.rest_frames frames (~0.4 s) with the hands lowered: out of view or below the
    signing space. Holds inside a sign (many lexicon signs hold for a second) and short tracking dropouts stay
    inside the sign. With cfg.split_on_still, a still stretch with raised hands is a pause too (faster signing
    without lowering the hands, but it cuts signs that contain a hold)."""
    quiet = hands_down(features, cfg.rest_below)
    if cfg.split_on_still:
        quiet |= _still(features, cfg)
    pause = np.zeros(len(features), dtype=bool)
    for s, e in _runs(quiet):
        if e - s >= cfg.rest_frames:
            pause[s:e] = True
    present = hands_present(features)
    active = []
    for s, e in _runs(~pause):
        s, e = _trim_still(features, s, e, cfg)
        idx = np.flatnonzero(present[s:e])  # never start or end on a frame without hands
        if len(idx):
            s, e = s + int(idx[0]), s + int(idx[-1]) + 1
            if e - s >= cfg.min_frames:
                active.append((s, e))
    return _split_long(active, cfg.max_frames)


def holds(features: np.ndarray, cfg: SegmentationSettings) -> list[tuple[int, int]]:
    held = _still(features, cfg) & hands_present(features)
    runs = [(s, e) for s, e in _runs(held) if e - s >= cfg.rest_frames]
    return _split_long(runs, cfg.max_frames)


def whole(features: np.ndarray, cfg: SegmentationSettings, margin: int = 2) -> list[tuple[int, int]]:
    """Single mode: the clip is one sign. Trimmed to the frames where a hand is visible, then to the first and
    last movement (hands resting in view before and after the sign are not part of it). A clip without any
    movement (a held letter) keeps all its hand frames."""
    present = hands_present(features)
    idx = np.flatnonzero(present)
    if len(idx) == 0:
        return []
    moving = np.flatnonzero(present & (hand_speed(features) >= cfg.rest_speed))
    if len(moving) >= cfg.min_frames // 2:
        a = max(int(idx[0]), int(moving[0]) - 1 - margin)
        b = min(int(idx[-1]) + 1, int(moving[-1]) + 1 + margin)
        return [(a, b)]
    return [(int(idx[0]), int(idx[-1]) + 1)]
