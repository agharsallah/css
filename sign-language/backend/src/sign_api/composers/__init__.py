"""Composer registry. To add one: subclass Composer in composers/<name>.py, add it below, set composer.name."""

from __future__ import annotations

from ..settings import ComposerSettings
from ..vocabulary import Vocabulary
from .apertus import ApertusComposer
from .base import UNKNOWN, Composer
from .template import TemplateComposer

REGISTRY: dict[str, type[Composer]] = {
    TemplateComposer.name: TemplateComposer,
    ApertusComposer.name: ApertusComposer,
}


def create(cfg: ComposerSettings, vocabulary: Vocabulary) -> Composer:
    try:
        return REGISTRY[cfg.name](cfg, vocabulary)
    except KeyError:
        raise ValueError(f"unknown composer {cfg.name!r}; known: {sorted(REGISTRY)}") from None


__all__ = ["REGISTRY", "UNKNOWN", "Composer", "create"]
