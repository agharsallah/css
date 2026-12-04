"""Language and dialect codes, from config/locales.yaml.

    from css_config import locales

    locales.resolve("IS")                    # "gsw-LU"  (any spelling: code, id, alias, canton, old short tag)
    locales.resolve("Innerschweiz-gsw-LU")   # "gsw-LU"
    locales.resolve("fr")                    # "fr-CH"   (bare language -> language_defaults)
    locales.resolve("xx")                    # None
    locales.get("gsw-BS").id                 # "Basel-gsw-BS"
    locales.for_language("de")               # "gsw"     (Swiss German, region unknown)
    locales.dialect_codes()                  # ["gsw-BS", "gsw-BE", ...] without "gsw"

The module functions use the default registry (load()), read once and cached. Build a Locales from a dict to
test with other data. The file is validated when it is read: a duplicate alias, a dialect without a standard
safe_fallback or a language default pointing nowhere raises ValueError.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from css_config._files import config_file, read_yaml

FILE = "locales.yaml"


@dataclass(frozen=True)
class Locale:
    code: str  # gsw-BS, fr-CH, en, ...
    label: str  # Basel, French, ...
    name: str  # Baseldytsch (Basel), ...
    language: str  # ISO 639-1: de | fr | it | en
    kind: str  # standard | dialect
    safe_fallback: str | None = None
    aliases: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        """The "<label>-<code>" form shown to people and accepted everywhere: "Basel-gsw-BS"."""
        return f"{self.label}-{self.code}"

    @property
    def is_dialect(self) -> bool:
        return self.kind == "dialect"


def _key(value: str) -> str:
    """Spelling-insensitive lookup key: "Innerschweiz-gsw-LU" and "innerschweiz gsw lu" match."""
    return re.sub(r"[\s\-_.]", "", value.strip().lower())


class Locales:
    """A validated set of locales with lookup by any spelling."""

    def __init__(self, data: dict[str, Any], source: str = FILE):
        self.version: str = str(data.get("version", ""))
        self._by_code: dict[str, Locale] = {}
        self._index: dict[str, str] = {}
        for code, spec in data["locales"].items():
            spec = dict(spec)
            loc = Locale(code=code, aliases=tuple(spec.pop("aliases", ())), **spec)
            self._by_code[code] = loc
            for spelling in (code, loc.id, *loc.aliases):
                k = _key(spelling)
                if self._index.setdefault(k, code) != code:
                    raise ValueError(f"{source}: {spelling!r} is used by both {self._index[k]} and {code}")
        self.language_defaults: dict[str, str] = dict(data.get("language_defaults", {}))
        self._validate(source)

    @classmethod
    def from_file(cls, path: Path | None = None) -> Locales:
        path = path or config_file(FILE)
        return cls(read_yaml(path), source=str(path))

    def _validate(self, source: str) -> None:
        for loc in self._by_code.values():
            if loc.is_dialect and not loc.safe_fallback:
                raise ValueError(f"{source}: dialect {loc.code} needs a safe_fallback")
            if loc.safe_fallback and getattr(self._by_code.get(loc.safe_fallback), "kind", None) != "standard":
                raise ValueError(f"{source}: {loc.code}.safe_fallback must be a standard locale")
        if bad := sorted(v for v in self.language_defaults.values() if v not in self._by_code):
            raise ValueError(f"{source}: language_defaults point to unknown locales {bad}")

    # --- lookup -------------------------------------------------------------------------------------------
    def __contains__(self, code: object) -> bool:
        return code in self._by_code

    def __iter__(self):
        return iter(self._by_code.values())

    def __len__(self) -> int:
        return len(self._by_code)

    def get(self, code: str) -> Locale:
        return self._by_code[code]

    def codes(self) -> list[str]:
        return list(self._by_code)

    def resolve(self, value: str | None) -> str | None:
        """Any spelling -> canonical code, or None if unknown or empty."""
        if not value or not value.strip():
            return None
        k = _key(value)
        return self._index.get(k) or self.language_defaults.get(k)

    def for_language(self, language: str) -> str:
        """Default locale for an ISO 639-1 language: "fr" -> "fr-CH", "de" -> "gsw"."""
        return self.language_defaults.get(language, language)

    @property
    def unknown_dialect(self) -> str:
        """Swiss German with the region unknown (the default for German speech)."""
        return self.language_defaults["de"]

    def dialect_codes(self) -> list[str]:
        """Swiss German regions, without the region-unknown code."""
        return [loc.code for loc in self if loc.is_dialect and loc.code != self.unknown_dialect]


@lru_cache(maxsize=1)
def load() -> Locales:
    """The repo's locales (config/locales.yaml or $CSS_CONFIG_DIR/locales.yaml), read once."""
    return Locales.from_file()


def resolve(value: str | None) -> str | None:
    return load().resolve(value)


def get(code: str) -> Locale:
    return load().get(code)


def for_language(language: str) -> str:
    return load().for_language(language)


def dialect_codes() -> list[str]:
    return load().dialect_codes()


def unknown_dialect() -> str:
    return load().unknown_dialect


def codes(path: Path | None = None) -> set[str]:
    """Just the codes, read WITHOUT PyYAML, for scripts that must run on a bare python3 (Evals/build.py).

    Relies on the file's layout: codes are the two-space-indented keys of the `locales:` block.
    """
    text = (path or config_file(FILE)).read_text(encoding="utf-8")
    block = text.split("\nlocales:\n", 1)[1].split("\n\n# ", 1)[0]
    return set(re.findall(r"^  ([a-z]{2,3}(?:-[A-Z]{2})?):", block, re.M))
