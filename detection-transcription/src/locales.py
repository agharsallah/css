"""Language and dialect codes, read from the repo-wide config/locales.yaml (the only place they are defined).

  resolve("IS") == resolve("innerschweiz") == resolve("Innerschweiz-gsw-LU") == resolve("gsw-LU") == "gsw-LU"
  resolve("fr") == "fr-CH"                     (a bare language code -> its default locale)
  get("gsw-BS").id == "Basel-gsw-BS"          (the "<label>-<code>" form shown to people)

CSS_LOCALES_PATH overrides where the file is read from (e.g. in a container).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml


def _find() -> Path:
    if os.environ.get("CSS_LOCALES_PATH"):
        return Path(os.environ["CSS_LOCALES_PATH"])
    for d in Path(__file__).resolve().parents:
        if (d / "config" / "locales.yaml").is_file():
            return d / "config" / "locales.yaml"
    raise FileNotFoundError("config/locales.yaml not found above this module; set CSS_LOCALES_PATH")


LOCALES_PATH = _find()


@dataclass(frozen=True)
class Locale:
    code: str
    label: str
    name: str
    language: str
    kind: str  # standard | dialect
    safe_fallback: str | None = None

    @property
    def id(self) -> str:
        return f"{self.label}-{self.code}"


def _key(value: str) -> str:
    return re.sub(r"[\s\-_.]", "", value.strip().lower())


def _load(path: Path) -> tuple[dict[str, Locale], dict[str, str], dict[str, str]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    locales, index = {}, {}
    for code, spec in raw["locales"].items():
        spec = dict(spec)
        aliases = spec.pop("aliases", [])
        locales[code] = Locale(code=code, **spec)
        for a in [code, locales[code].id, *aliases]:  # the id form too: "Basel-gsw-BS"
            k = _key(a)
            if index.get(k, code) != code:
                raise ValueError(f"{path}: alias {a!r} is used by both {index[k]} and {code}")
            index[k] = code
    for loc in locales.values():
        if loc.kind == "dialect" and not loc.safe_fallback:
            raise ValueError(f"{path}: dialect {loc.code} needs a safe_fallback")
        if loc.safe_fallback and locales.get(loc.safe_fallback, loc).kind != "standard":
            raise ValueError(f"{path}: {loc.code}.safe_fallback must be a standard locale")
    defaults = raw.get("language_defaults", {})
    if bad := {v for v in defaults.values() if v not in locales}:
        raise ValueError(f"{path}: language_defaults point to unknown locales {sorted(bad)}")
    return locales, index, defaults


LOCALES, _INDEX, LANGUAGE_DEFAULTS = _load(LOCALES_PATH)
UNKNOWN_DIALECT = LANGUAGE_DEFAULTS["de"]  # Swiss German, region unknown


def resolve(value: str | None) -> str | None:
    """Any spelling (code, alias, canton, old short tag, bare language code) -> canonical code, or None."""
    if not value or not value.strip():
        return None
    k = _key(value)
    return _INDEX.get(k) or LANGUAGE_DEFAULTS.get(k)


def get(code: str) -> Locale:
    return LOCALES[code]


def for_language(language: str) -> str:
    """Default locale for an ISO 639-1 language ("fr" -> "fr-CH")."""
    return LANGUAGE_DEFAULTS.get(language, language)


def dialect_codes() -> list[str]:
    """Swiss German regions (not the region-unknown code)."""
    return [c for c, l in LOCALES.items() if l.kind == "dialect" and c != UNKNOWN_DIALECT]
