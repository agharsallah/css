"""Synthetic signers for tests: a body facing the camera, a right hand moving along a path with a handshape."""

from __future__ import annotations

import math

import numpy as np

from sign_api.models import Frame

# path(t in 0..1) -> wrist offset from the chest, in shoulder widths
PATHS = {
    "CIRCLE": lambda t: (0.5 * math.cos(2 * math.pi * t), -0.3 + 0.5 * math.sin(2 * math.pi * t)),
    "SWIPE": lambda t: (-0.8 + 1.6 * t, 0.0),
    "UPDOWN": lambda t: (0.3, -1.0 + 1.6 * t),
}
SHAPES = {"open": 1.0, "fist": 0.35}


def _pose(cx: float, cy: float, width: float, wrist: tuple[float, float] | None) -> list[list[float]]:
    pts = [[cx, cy - 0.8 * width, 0.0, 1.0] for _ in range(33)]
    pts[11] = [cx + width / 2, cy, 0, 1]  # signer's left shoulder is on the image's right
    pts[12] = [cx - width / 2, cy, 0, 1]
    pts[13] = [cx + width / 2, cy + 0.5 * width, 0, 1]
    pts[14] = [cx - width / 2, cy + 0.5 * width, 0, 1]
    pts[15] = [cx + width / 2, cy + 1.0 * width, 0, 1]
    pts[16] = list(wrist) + [0, 1] if wrist else [cx - width / 2, cy + 1.0 * width, 0, 1]
    return pts


def _hand(wrist: tuple[float, float], size: float, spread: float, rng) -> list[list[float]]:
    pts = [[wrist[0], wrist[1], 0.0]]
    for i in range(1, 21):
        finger, joint = divmod(i - 1, 4)
        angle = -math.pi / 2 + (finger - 2) * 0.3
        r = size * spread * (0.4 + 0.25 * joint)
        pts.append([wrist[0] + r * math.cos(angle) + rng.normal(0, 0.002),
                    wrist[1] + r * math.sin(angle) + rng.normal(0, 0.002), 0.0])
    pts[9] = [wrist[0], wrist[1] - size, 0.0]  # middle finger base: defines the hand size
    return pts


def sign_frames(path: str, shape: str = "open", n: int = 20, *, cx=0.5, cy=0.45, width=0.25, seed=0,
                t0: float = 0.0, speed: float = 1.0) -> list[Frame]:
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(n):
        t = min(1.0, (i / (n - 1)) * speed)
        dx, dy = PATHS[path](t)
        wrist = (cx + dx * width + rng.normal(0, 0.003), cy + 0.6 * width + dy * width + rng.normal(0, 0.003))
        frames.append(Frame(t=t0 + i * 33.3, pose=_pose(cx, cy, width, wrist),
                            right_hand=_hand(wrist, 0.3 * width, SHAPES[shape], rng)))
    return frames


def hold_frames(shape: str, n: int = 12, *, cx=0.5, cy=0.45, width=0.25, seed=0, t0=0.0,
                at: tuple[float, float] = (0.0, -0.2)) -> list[Frame]:
    rng = np.random.default_rng(seed)
    wrist = (cx + at[0] * width, cy + 0.6 * width + at[1] * width)
    return [Frame(t=t0 + i * 33.3, pose=_pose(cx, cy, width, wrist), right_hand=_hand(wrist, 0.3 * width,
            SHAPES[shape], rng)) for i in range(n)]


def rest_frames(n: int = 10, *, cx=0.5, cy=0.45, width=0.25, t0=0.0) -> list[Frame]:
    return [Frame(t=t0 + i * 33.3, pose=_pose(cx, cy, width, None)) for i in range(n)]


def to_json(frames: list[Frame]) -> list[dict]:
    return [f.model_dump(exclude_none=True) for f in frames]
