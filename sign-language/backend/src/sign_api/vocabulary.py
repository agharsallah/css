"""The signs that can be learned: config/vocabulary.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

KINDS = {"sign", "letter", "number"}


@dataclass(frozen=True)
class Sign:
    gloss: str
    text: str
    kind: str = "sign"
    topic: str | None = None


class Vocabulary:
    def __init__(self, signs: list[Sign], locale: str | None = None, version: str = ""):
        self.locale = locale
        self.version = version
        self._by_gloss: dict[str, Sign] = {}
        for s in signs:
            if s.kind not in KINDS:
                raise ValueError(f"vocabulary: {s.gloss} has kind {s.kind!r}, expected one of {sorted(KINDS)}")
            if s.gloss in self._by_gloss:
                raise ValueError(f"vocabulary: gloss {s.gloss} is listed twice")
            self._by_gloss[s.gloss] = s

    @classmethod
    def from_file(cls, path: Path) -> Vocabulary:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        signs = [Sign(gloss=str(e["gloss"]), text=str(e["text"]), kind=e.get("kind", "sign"), topic=e.get("topic"))
                 for e in data.get("signs", [])]
        return cls(signs, locale=data.get("locale"), version=str(data.get("version", "")))

    def __contains__(self, gloss: object) -> bool:
        return gloss in self._by_gloss

    def __iter__(self):
        return iter(self._by_gloss.values())

    def __len__(self) -> int:
        return len(self._by_gloss)

    def get(self, gloss: str) -> Sign | None:
        return self._by_gloss.get(gloss)
