"""Demo clips: chain the samples of each scenario's signs (config/demo.yaml) into one sentence-like clip, with
the hands lowered between signs, and write them as JSON for the frontend to replay.

This shows the whole pipeline (segmentation, recognition, sentence, answer) without a live signer. It is not an
accuracy test: the clip is made from the same samples the recognizer matches against. Live signing by a person
who is not in the samples is the real test (and `sign-api eval` the number).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from . import segment
from .features import clip_features
from .models import Frame
from .samples import StoredSample, reference_url
from .service import SignService

FRAME_MS = 40.0  # 25 fps
REST_FRAMES = 12


def _rest(pose: list | None, n: int) -> list[Frame]:
    return [Frame(pose=pose) for _ in range(n)]


def _pick(samples: list[StoredSample], gloss: str, signer: str | None,
          source: str | None = None) -> StoredSample | None:
    pool = [s for s in samples if s.info.gloss == gloss]
    pinned = [s for s in pool if source and s.source == source]
    preferred = [s for s in pool if signer is None or s.info.signer == signer]
    return (pinned or preferred or pool or [None])[0]



def build_clip(service: SignService, glosses: list[str], signer: str | None = "signsuisse",
               jitter: float = 0.0, seed: int = 0, variants: dict[str, str] | None = None,
               used: list[dict] | None = None) -> tuple[list[Frame], float, list[str]]:
    """-> (frames, aspect, glosses without a sample). jitter > 0 adds small landmark noise (0.002 = realistic).
    variants: gloss -> sample source to use. used: if given, gets per sign {gloss, text, source, url, start, end}
    (start/end: frame indices of the sign in the clip, end exclusive), for the player's captions and loops."""
    samples = service.store.all()
    rng = np.random.default_rng(seed)
    frames: list[Frame] = []
    missing, aspect = [], None
    for gloss in glosses:
        s = _pick(samples, gloss, signer, (variants or {}).get(gloss))
        if s is None:
            missing.append(gloss)
            continue
        if used is not None:
            used.append({"gloss": gloss, "source": s.source, "url": reference_url(s.source)})
        a = service._aspect(s.aspect)
        aspect = aspect or a
        feats = clip_features(s.frames, False, a)
        spans = segment.whole(feats, service.settings.segmentation)
        if not spans:
            missing.append(gloss)
            continue
        start, end = spans[0]
        part = s.frames[start:end]
        rest_pose = (s.frames[0].pose if s.frames else None)
        frames += _rest(rest_pose, REST_FRAMES if frames else 4)
        if used is not None:
            entry = service.vocabulary.get(gloss)
            used[-1].update(text=entry.text if entry else gloss, start=len(frames), end=len(frames) + len(part))
        for f in part:
            d = f.model_dump()
            if jitter:
                for key in ("pose", "left_hand", "right_hand"):
                    if d.get(key):
                        d[key] = [[round(c + float(rng.normal(0, jitter)), 4) if i < 2 else c
                                   for i, c in enumerate(p)] for p in d[key]]
            frames.append(Frame(**d))
        frames += _rest(rest_pose, 2)
    if frames:
        frames += _rest(frames[-1].pose, 6)
    for i, f in enumerate(frames):
        f.t = round(i * FRAME_MS, 1)
    return frames, aspect or service.settings.features.default_aspect, missing


def write_demo_clips(service: SignService, scenarios_file: Path, out_dir: Path, signer: str | None = "signsuisse",
                     jitter: float = 0.002) -> list[dict]:
    data = yaml.safe_load(scenarios_file.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for i, sc in enumerate(data.get("scenarios", [])):
        glosses = [str(g) for g in sc["glosses"]]
        used: list[dict] = []
        frames, aspect, missing = build_clip(service, glosses, signer, jitter=jitter, seed=i,
                                             variants={str(k): str(v) for k, v in (sc.get("variants") or {}).items()},
                                             used=used)
        entry = {"id": sc["id"], "title": sc["title"], "level": sc.get("level", "normal"), "glosses": glosses,
                 "german": sc.get("german", ""), "signs": used, "missing": missing, "frames": len(frames),
                 "file": f"{sc['id']}.json"}
        if frames and not missing:
            clip = {**entry, "aspect": aspect, "fps": 1000 / FRAME_MS, "segments": used,
                    "clip": [f.model_dump(exclude_none=True) for f in frames]}
            (out_dir / entry["file"]).write_text(json.dumps(clip, separators=(",", ":")), encoding="utf-8")
        index.append(entry)
    (out_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return index
