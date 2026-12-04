"""Import a folder of videos: <root>/<GLOSS>/<anything>.mp4 (or .mov, .webm, .avi). One sample per video.

For your own recordings, or videos from deaf signers who agreed to their use. The gloss folder name must be in
the vocabulary.
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..models import SampleIn
from ..service import SignService
from .video import VideoLandmarker

log = logging.getLogger(__name__)
VIDEO_EXT = {".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v"}


def import_folder(service: SignService, root: Path, landmarker: VideoLandmarker, signer: str | None = None,
                  dry_run: bool = False) -> dict[str, int]:
    counts: dict[str, int] = {}
    for gloss_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        gloss = gloss_dir.name
        if gloss not in service.vocabulary:
            log.warning("skipping %s: not in the vocabulary", gloss)
            continue
        for video in sorted(p for p in gloss_dir.iterdir() if p.suffix.lower() in VIDEO_EXT):
            if dry_run:
                counts[gloss] = counts.get(gloss, 0) + 1
                continue
            lm = landmarker.extract(video)
            if not any(f.left_hand or f.right_hand for f in lm.frames):
                log.warning("no hands found in %s", video)
                continue
            service.store.add(SampleIn(gloss=gloss, frames=lm.frames, signer=signer, aspect=lm.aspect, fps=lm.fps,
                                       source=f"video:{video.name}"))
            counts[gloss] = counts.get(gloss, 0) + 1
    if not dry_run:
        service.refit()
    return counts
