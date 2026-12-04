"""What a composer is: recognised signs -> one German sentence. Register new ones in composers/__init__.py."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import RecognizedSign
from ..settings import ComposerSettings
from ..vocabulary import Vocabulary

UNKNOWN = "?"


class Composer(ABC):
    name: str = "base"

    def __init__(self, cfg: ComposerSettings, vocabulary: Vocabulary):
        self.cfg = cfg
        self.vocabulary = vocabulary

    @abstractmethod
    def compose(self, signs: list[RecognizedSign], language: str = "de") -> tuple[str, list[str]]:
        """-> (sentence, warnings)."""


def words(signs: list[RecognizedSign]) -> list[tuple[str, str]]:
    """Signs -> (kind, word), joining fingerspelled letters into one word and digits into one number.

    kind is "sign", "spelled", "number" or "unknown".
    """
    out: list[tuple[str, str]] = []
    for s in signs:
        if s.gloss == UNKNOWN:
            out.append(("unknown", "…"))
            continue
        word = s.text or s.gloss
        joined = {"letter": "spelled", "number": "number"}.get(s.kind or "")
        if joined and out and out[-1][0] == joined:
            out[-1] = (joined, out[-1][1] + word)
        else:
            out.append((joined or "sign", word))
    for i, (kind, w) in enumerate(out):
        if kind == "spelled":
            out[i] = (kind, w.capitalize())
    return out
