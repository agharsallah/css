"""Health-insurance vocabulary, from config/glossary.yaml.

    from css_config import glossary

    glossary.protected_words()      # every word privacy-filter must never mask (terms, organisations, places)
    glossary.amount_labels("fr")    # ("franchise", "quote-part", ...) for the Speech-in read-back
    glossary.negations("de")        # frozenset({"nicht", "kein", ...}): words that flip a sentence
    glossary.stt_prompt("de")       # whisper's initial prompt, exact string
    glossary.places()               # places, including every locale label and alias from locales.yaml

The module functions use the default glossary (load()), read once and cached.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from css_config import locales as _locales
from css_config._files import config_file, read_yaml

FILE = "glossary.yaml"


def _lower(words) -> frozenset[str]:
    return frozenset(w.strip().lower() for w in words if w and w.strip())


@dataclass(frozen=True)
class Glossary:
    version: str
    domain_terms: dict[str, frozenset[str]]
    organisations: frozenset[str]
    places: frozenset[str]
    amount_labels: dict[str, tuple[str, ...]]
    stt_prompt: dict[str, str]
    negations: dict[str, frozenset[str]]

    @classmethod
    def from_dict(cls, data: dict[str, Any], locales: _locales.Locales | None = None) -> Glossary:
        # Locale labels and aliases are places too ("Innerschweiz", "Luzern"), so a new dialect region is
        # protected without editing glossary.yaml. Two-letter codes (bs, ar) are left out: not words.
        region_words = set()
        for loc in locales or []:
            region_words.update(w for w in (loc.label, *loc.aliases) if len(w) > 2)
        return cls(
            version=str(data.get("version", "")),
            domain_terms={lang: _lower(ws) for lang, ws in data.get("domain_terms", {}).items()},
            organisations=_lower(data.get("organisations", [])),
            places=_lower([*data.get("places", []), *region_words]),
            amount_labels={lang: tuple(w.lower() for w in ws) for lang, ws in data.get("amount_labels", {}).items()},
            stt_prompt=dict(data.get("stt_prompt", {})),
            negations={lang: _lower(ws) for lang, ws in data.get("negations", {}).items()},
        )

    @classmethod
    def from_file(cls, path: Path | None = None, locales: _locales.Locales | None = None) -> Glossary:
        return cls.from_dict(read_yaml(path or config_file(FILE)), locales or _locales.load())

    def terms(self, language: str | None = None) -> frozenset[str]:
        """Domain terms of one language, or of all languages."""
        if language:
            return self.domain_terms.get(language, frozenset())
        return frozenset().union(*self.domain_terms.values())

    def protected_words(self) -> frozenset[str]:
        """Not personal data, never masked: domain terms, amount labels, organisations, places."""
        labels = frozenset(w for ws in self.amount_labels.values() for w in ws)
        return self.terms() | labels | self.organisations | self.places


@lru_cache(maxsize=1)
def load() -> Glossary:
    """The repo's glossary (config/glossary.yaml or $CSS_CONFIG_DIR/glossary.yaml), read once."""
    return Glossary.from_file()


def terms(language: str | None = None) -> frozenset[str]:
    return load().terms(language)


def protected_words() -> frozenset[str]:
    return load().protected_words()


def places() -> frozenset[str]:
    return load().places


def amount_labels(language: str) -> tuple[str, ...]:
    return load().amount_labels.get(language, ())


def all_amount_labels() -> dict[str, tuple[str, ...]]:
    return dict(load().amount_labels)


def stt_prompt(language: str) -> str | None:
    return load().stt_prompt.get(language)


def negations(language: str) -> frozenset[str]:
    """Words that flip a sentence in `language` (de, fr, it, en); empty for other languages."""
    return load().negations.get(language, frozenset())
