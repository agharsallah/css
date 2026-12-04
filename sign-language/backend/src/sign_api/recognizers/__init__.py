"""Recognizer registry. To add one: write recognizers/<name>.py with a Recognizer subclass, add it below, and set
recognizer.name in config/sign.yaml (or SIGN_API_RECOGNIZER__NAME)."""

from __future__ import annotations

from ..settings import RecognizerSettings
from .base import Example, Prediction, Recognizer
from .dtw_knn import DtwKnn

REGISTRY: dict[str, type[Recognizer]] = {
    DtwKnn.name: DtwKnn,
}


def create(cfg: RecognizerSettings) -> Recognizer:
    try:
        return REGISTRY[cfg.name](cfg)
    except KeyError:
        raise ValueError(f"unknown recognizer {cfg.name!r}; known: {sorted(REGISTRY)}") from None


__all__ = ["REGISTRY", "Example", "Prediction", "Recognizer", "create"]
