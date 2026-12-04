"""Which language the answer is written in, and which locale is spoken. Codes come only from css_config."""

from __future__ import annotations

from dataclasses import dataclass

from css_config import locales


@dataclass(frozen=True)
class LocaleContext:
    code: str  # the resolved request locale: gsw-BS, fr-CH, en ...
    label: str  # Basel, French ...
    name: str  # Baseldytsch (Basel) ...
    language: str  # de | fr | it | en: the language the answer is written in (display_text)
    is_dialect: bool
    written_locale: str  # the standard locale of display_text: de-CH for every gsw-*, else the code itself
    resolved: bool  # False when the request's locale was unknown and the default was used


def resolve(value: str | None, default: str = "de-CH") -> LocaleContext:
    code = locales.resolve(value) or locales.resolve(default) or "de-CH"
    resolved = locales.resolve(value) is not None
    loc = locales.get(code)
    written = loc.safe_fallback if loc.is_dialect and loc.safe_fallback else code
    return LocaleContext(code=code, label=loc.label, name=loc.name, language=loc.language, is_dialect=loc.is_dialect,
                         written_locale=written, resolved=resolved)
