"""Landmarks -> one feature vector per frame, independent of where the signer sits and how big they appear.

Body points are expressed relative to the middle of the shoulders and divided by the shoulder width. Each hand
gets a presence flag, its wrist position on the body, and its shape (finger points relative to its own wrist,
in body units), so the same handshape matches near the face and at the chest.

Layout (FEATURE_SIZE = 96):
    [0:10)    nose, left elbow, right elbow, left wrist, right wrist (x, y), body-relative
    [10:53)   right (dominant) hand: present, wrist x, y, 20 finger points x, y
    [53:96)   left hand: same

To change the layout (add z, face, velocities), change this file and re-run `sign-api eval`: samples are stored
as raw landmarks, so nothing has to be recorded again.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .models import Frame

NOSE, L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST = 0, 11, 12, 13, 14, 15, 16
BODY_POINTS = (NOSE, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST)
HAND_TO_BODY = 0.25  # a hand (wrist to middle finger base) is roughly a quarter of the shoulder width

BODY_SIZE = 2 * len(BODY_POINTS)
HAND_SIZE = 1 + 2 + 2 * 20
FEATURE_SIZE = BODY_SIZE + 2 * HAND_SIZE
RIGHT_HAND = slice(BODY_SIZE, BODY_SIZE + HAND_SIZE)
LEFT_HAND = slice(BODY_SIZE + HAND_SIZE, FEATURE_SIZE)

# Default anchor when no pose was seen at all: image centre, a quarter of the image as shoulder width.
_FALLBACK_ANCHOR = np.array([0.5, 0.5])
_FALLBACK_SCALE = 0.25


def _xy(points: Sequence[Sequence[float]], aspect: float = 1.0) -> np.ndarray:
    """x, y with x multiplied by the image's width/height, so distances are the same in both directions."""
    xy = np.asarray([p[:2] for p in points], dtype=np.float64)
    xy[:, 0] *= aspect
    return xy


def _hand_features(hand: Sequence[Sequence[float]] | None, anchor: np.ndarray, scale: float,
                   mirror: bool, aspect: float) -> np.ndarray:
    out = np.zeros(HAND_SIZE)
    if hand is None:
        return out
    pts = _xy(hand, aspect)
    wrist = pts[0]
    # scaled by the body, not by the hand's own apparent size: a hand turned edge-on looks tiny, and dividing by
    # that would blow up tracking noise. HAND_TO_BODY makes a typical hand about 1 unit long.
    shape = (pts[1:] - wrist) / (scale * HAND_TO_BODY)
    pos = (wrist - anchor) / scale
    if mirror:
        shape[:, 0] *= -1
        pos[0] *= -1
    out[0] = 1.0
    out[1:3] = pos
    out[3:] = shape.ravel()
    return out


def frame_features(frame: Frame, anchor: np.ndarray, scale: float, left_handed: bool = False,
                   aspect: float = 1.0) -> np.ndarray:
    """One frame -> FEATURE_SIZE floats. anchor/scale come from body_frame() (carried over when pose is missing)."""
    body = np.zeros(BODY_SIZE)
    if frame.pose is not None:
        pose = _xy(frame.pose, aspect)
        order = (NOSE, R_ELBOW, L_ELBOW, R_WRIST, L_WRIST) if left_handed else BODY_POINTS
        rel = (pose[list(order)] - anchor) / scale
        if left_handed:
            rel[:, 0] *= -1
        body = rel.ravel()
    dominant, other = (frame.left_hand, frame.right_hand) if left_handed else (frame.right_hand, frame.left_hand)
    return np.concatenate([
        body,
        _hand_features(dominant, anchor, scale, left_handed, aspect),
        _hand_features(other, anchor, scale, left_handed, aspect),
    ])


def body_frame(frame: Frame, aspect: float = 1.0) -> tuple[np.ndarray, float] | None:
    """Shoulder centre and shoulder width of a frame, or None without a usable pose."""
    if frame.pose is None:
        return None
    pose = _xy(frame.pose, aspect)
    left, right = pose[L_SHOULDER], pose[R_SHOULDER]
    width = float(np.linalg.norm(left - right))
    if width < 1e-3:
        return None
    return (left + right) / 2, width


def clip_features(frames: Sequence[Frame], left_handed: bool = False, aspect: float = 1.0) -> np.ndarray:
    """A clip -> (n_frames, FEATURE_SIZE). The body frame is carried over frames where the pose was lost.

    aspect: width / height of the image the landmarks were measured on (MediaPipe's x and y are each 0..1).
    """
    first = next((bf for f in frames if (bf := body_frame(f, aspect))), None)
    anchor, scale = first if first else (_FALLBACK_ANCHOR * [aspect, 1.0], _FALLBACK_SCALE)
    rows = []
    for f in frames:
        if bf := body_frame(f, aspect):
            anchor, scale = bf
        rows.append(frame_features(f, anchor, scale, left_handed, aspect))
    return fill_dropouts(np.vstack(rows)) if rows else np.zeros((0, FEATURE_SIZE))


MAX_DROPOUT = 6  # frames: a hand lost for at most this long, with the same hand seen before and after, is filled


def fill_dropouts(features: np.ndarray, max_gap: int = MAX_DROPOUT) -> np.ndarray:
    """Hand tracking often loses a fast-moving hand for a few frames. Fill such gaps by linear interpolation
    between the frames around them, so one lost frame does not look like 'no hand'. Longer gaps stay empty."""
    out = features.copy()
    for hand in (RIGHT_HAND, LEFT_HAND):
        present = out[:, hand.start] > 0
        i, n = 0, len(out)
        while i < n:
            if present[i]:
                i += 1
                continue
            j = i
            while j < n and not present[j]:
                j += 1
            if i > 0 and j < n and j - i <= max_gap:
                a, b = out[i - 1, hand], out[j, hand]
                for k in range(i, j):
                    w = (k - i + 1) / (j - i + 1)
                    out[k, hand] = a * (1 - w) + b * w
            i = j
    return out


def hands_present(features: np.ndarray) -> np.ndarray:
    """(n,) bool: at least one hand seen in the frame."""
    return (features[:, RIGHT_HAND.start] > 0) | (features[:, LEFT_HAND.start] > 0)


def hands_down(features: np.ndarray, below: float) -> np.ndarray:
    """(n,) bool: no hand is in the signing space, i.e. every hand is out of view or its wrist is more than
    `below` shoulder widths under the shoulders (resting on the lap or table)."""
    down = np.ones(len(features), dtype=bool)
    for hand in (RIGHT_HAND, LEFT_HAND):
        up = (features[:, hand.start] > 0) & (features[:, hand.start + 2] < below)
        down &= ~up
    return down


def hand_speed(features: np.ndarray) -> np.ndarray:
    """(n,) movement of the fastest visible wrist since the previous frame, in shoulder widths. 0 for frame 0."""
    speed = np.zeros(len(features))
    if len(features) < 2:
        return speed
    for hand in (RIGHT_HAND, LEFT_HAND):
        present = features[:, hand.start] > 0
        pos = features[:, hand.start + 1: hand.start + 3]
        step = np.linalg.norm(np.diff(pos, axis=0), axis=1)
        both = present[1:] & present[:-1]
        speed[1:] = np.maximum(speed[1:], np.where(both, step, 0.0))
    return speed


def resample(seq: np.ndarray, length: int) -> np.ndarray:
    """Stretch or squeeze a (n, d) sequence to (length, d) by linear interpolation."""
    n = len(seq)
    if n == 0:
        return np.zeros((length, seq.shape[1] if seq.ndim == 2 else FEATURE_SIZE))
    if n == 1:
        return np.repeat(seq, length, axis=0)
    src = np.linspace(0, n - 1, length)
    lo = np.floor(src).astype(int)
    hi = np.minimum(lo + 1, n - 1)
    w = (src - lo)[:, None]
    return seq[lo] * (1 - w) + seq[hi] * w
