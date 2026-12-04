"""What a recognizer is. Add one by subclassing Recognizer and registering it in recognizers/__init__.py."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

from ..models import Candidate
from ..settings import RecognizerSettings


@dataclass(frozen=True)
class Example:
    """One training sample: the gloss and its features (n_frames, FEATURE_SIZE), already segmented."""

    gloss: str
    features: np.ndarray
    signer: str | None = None
    sample_id: str | None = None


@dataclass
class Prediction:
    """Candidates best first. distance is the recognizer's own score of the best match (lower = closer)."""

    candidates: list[Candidate]
    distance: float | None = None
    extra: dict = field(default_factory=dict)


class Recognizer(ABC):
    """Segment features -> ranked glosses.

    fit() is called with every recorded example whenever samples change, so it should be quick (seconds), or
    load a trained model from disk and ignore the examples.
    """

    name: str = "base"

    def __init__(self, cfg: RecognizerSettings):
        self.cfg = cfg

    @abstractmethod
    def fit(self, examples: Iterable[Example]) -> None: ...

    @abstractmethod
    def predict(self, features: np.ndarray, allowed: set[str] | None = None) -> Prediction:
        """features: (n_frames, FEATURE_SIZE) of one segment. allowed: restrict to these glosses (None = all)."""

    @property
    @abstractmethod
    def glosses(self) -> set[str]:
        """The glosses this recognizer can output."""

    def info(self) -> dict:
        return {"name": self.name, "glosses": len(self.glosses)}
