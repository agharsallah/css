"""Import reference signs from the Signsuisse DSGS lexicon (SGB-FSS), for the glosses in our vocabulary.

Each matching headword (and each regional variant: WECHSELN 1..4) -> its sign video -> landmarks -> one sample
with signer "signsuisse". The video is deleted after extraction unless keep_videos is set. Already imported
entries are skipped, so the import can be re-run after adding glosses to the vocabulary.

Be gentle: one request at a time with a pause (config/sources/signsuisse.yaml). See that file for the rights.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import yaml

from ..models import SampleIn
from ..service import SignService
from .video import VideoLandmarker

log = logging.getLogger(__name__)
SIGNER = "signsuisse"
USER_AGENT = "sign-api-importer/0.1 (research demo; one request at a time)"
_VIDEO = re.compile(r'<source\s+src="([^"#]+\.mp4)')
_VARIANT = re.compile(r"\s+\d+$")


@dataclass
class Entry:
    uid: str
    name: str
    link: str


@dataclass
class Match:
    gloss: str
    entries: list[Entry]


def headword(name: str) -> str:
    """'WECHSELN 2' -> 'WECHSELN'."""
    return _VARIANT.sub("", name.strip()).upper()


class Signsuisse:
    def __init__(self, config_path: Path, cache_dir: Path):
        self.cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        self.cache = cache_dir
        self._last_request = 0.0

    def _get(self, url: str) -> bytes:
        wait = self.cfg.get("request_delay_seconds", 1.0) - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310 - https URLs from the config
                return res.read()
        finally:
            self._last_request = time.monotonic()

    def index(self, refresh: bool = False) -> list[Entry]:
        path = self.cache / "index_de.json"
        if refresh or not path.exists():
            self.cache.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self._get(self.cfg["index_url"]))
        return [Entry(uid=str(e["uid"]), name=e["name"], link=e["link"])
                for e in json.loads(path.read_text(encoding="utf-8"))]

    def match(self, service: SignService, glosses: list[str] | None = None) -> tuple[list[Match], list[str]]:
        """Our glosses -> Signsuisse entries. Returns (matches, glosses with no entry)."""
        by_head: dict[str, list[Entry]] = {}
        for e in self.index():
            by_head.setdefault(headword(e.name), []).append(e)
        names = {str(k): v for k, v in (self.cfg.get("names") or {}).items()}
        skip = {str(s) for s in self.cfg.get("skip") or []}
        matches, missing = [], []
        for sign in service.vocabulary:
            if glosses and sign.gloss not in glosses:
                continue
            if sign.gloss in skip:
                continue
            wanted = [str(n).upper() for n in names.get(sign.gloss, [sign.text])]
            entries = sorted((e for n in wanted for e in by_head.get(n, [])), key=lambda e: e.name)
            entries = entries[: self.cfg.get("max_variants", 4)]
            (matches.append(Match(sign.gloss, entries)) if entries else missing.append(sign.gloss))
        return matches, missing

    def video_url(self, entry: Entry) -> str | None:
        page = self._get(entry.link).decode("utf-8", "replace")
        for src in _VIDEO.findall(page):
            if not src.endswith("_B.mp4"):  # _B = the example sentence, not the sign
                return src if src.startswith("http") else self.cfg["site_url"].rstrip("/") + src
        return None

    def run(self, service: SignService, landmarker: VideoLandmarker, glosses: list[str] | None = None,
            keep_videos: bool = False, dry_run: bool = False, progress=print) -> dict:
        matches, missing = self.match(service, glosses)
        done = {s.source for s in service.store.all() if s.source and s.source.startswith("signsuisse:")}
        report = {"imported": 0, "skipped_existing": 0, "failed": [], "missing": missing,
                  "planned": sum(len(m.entries) for m in matches)}
        videos = self.cache / "videos"
        for m in matches:
            for e in m.entries:
                source = f"signsuisse:{e.uid}"
                if source in done:
                    report["skipped_existing"] += 1
                    continue
                if dry_run:
                    progress(f"  {m.gloss:<14} <- {e.name:<16} {e.link}")
                    continue
                try:
                    url = self.video_url(e)
                    if not url:
                        raise ValueError("no sign video on the page")
                    videos.mkdir(parents=True, exist_ok=True)
                    path = videos / f"{e.uid}.mp4"
                    if not path.exists():
                        path.write_bytes(self._get(url))
                    lm = landmarker.extract(path)
                    if not keep_videos:
                        path.unlink(missing_ok=True)
                    hand_frames = sum(1 for f in lm.frames if f.left_hand or f.right_hand)
                    if hand_frames < 5:
                        raise ValueError(f"hands found in only {hand_frames} frames")
                    service.store.add(SampleIn(gloss=m.gloss, frames=lm.frames, signer=SIGNER, aspect=lm.aspect,
                                               fps=lm.fps, source=source, locale="sgg-CH"))
                    report["imported"] += 1
                    progress(f"  {m.gloss:<14} <- {e.name:<16} {len(lm.frames)} frames")
                except Exception as exc:  # one bad entry must not stop the import
                    report["failed"].append(f"{m.gloss} <- {e.name}: {exc}")
                    progress(f"  {m.gloss:<14} <- {e.name:<16} FAILED: {exc}")
        if not dry_run:
            service.refit()
        return report
