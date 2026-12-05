"""Recorded training samples on disk: <samples_dir>/<gloss>/<id>.json, raw landmarks plus who and when.

Raw landmarks (not features) are stored, so a change to features.py never requires recording again.
These files describe a person's body and hand movements: keep them local (git-ignored) and get consent.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .models import Frame, SampleIn, SampleInfo

_SAFE = re.compile(r"^[A-Za-z0-9ÄÖÜäöü_\-]+$")


@dataclass
class StoredSample:
    info: SampleInfo
    frames: list[Frame]
    aspect: float | None = None
    source: str | None = None


def reference_url(source: str | None) -> str | None:
    """Where the original can be watched: the Signsuisse page for imported samples."""
    if source and source.startswith("signsuisse:"):
        return f"https://signsuisse.sgb-fss.ch/lexikon/{source.split(':', 1)[1]}"
    return None


class SampleStore:
    def __init__(self, root: Path):
        self.root = root

    def _dir(self, gloss: str) -> Path:
        if not _SAFE.match(gloss):
            raise ValueError(f"gloss {gloss!r} cannot be used as a folder name")
        return self.root / gloss

    def add(self, sample: SampleIn) -> SampleInfo:
        sid = uuid.uuid4().hex[:12]
        info = SampleInfo(id=sid, gloss=sample.gloss, frames=len(sample.frames), signer=sample.signer,
                          source=sample.source, reference_url=reference_url(sample.source),
                          created=datetime.now(UTC).isoformat(timespec="seconds"))
        folder = self._dir(sample.gloss)
        folder.mkdir(parents=True, exist_ok=True)
        payload = {**info.model_dump(), "locale": sample.locale, "fps": sample.fps, "source": sample.source,
                   "aspect": sample.aspect,
                   "frames": [f.model_dump(exclude_none=True) for f in sample.frames]}
        (folder / f"{sid}.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        return info

    def delete(self, sample_id: str) -> bool:
        if not re.fullmatch(r"[0-9a-f]{12}", sample_id):
            return False
        for path in self.root.glob(f"*/{sample_id}.json"):
            path.unlink()
            return True
        return False

    def all(self) -> list[StoredSample]:
        out = []
        if not self.root.is_dir():
            return out
        for path in sorted(self.root.glob("*/*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            info = SampleInfo(id=data["id"], gloss=data["gloss"], frames=len(data["frames"]),
                              source=data.get("source"), reference_url=reference_url(data.get("source")),
                              signer=data.get("signer"), created=data.get("created", ""))
            out.append(StoredSample(info=info, frames=[Frame(**f) for f in data["frames"]],
                                    aspect=data.get("aspect"), source=data.get("source")))
        return out

    def get(self, sample_id: str) -> StoredSample | None:
        if not re.fullmatch(r"[0-9a-f]{12}", sample_id):
            return None
        return next((s for s in self.all() if s.info.id == sample_id), None)

    def list(self, gloss: str | None = None) -> list[SampleInfo]:
        return [s.info for s in self.all() if gloss is None or s.info.gloss == gloss]
