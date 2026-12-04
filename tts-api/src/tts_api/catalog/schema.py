"""Schema of config/catalog.yaml. Cross-references are checked so a bad catalog fails at startup, not at runtime.

Locale metadata (name, label, language, kind, safe_fallback) is not in catalog.yaml: it comes from the repo-wide
config/locales.yaml, shared with Speech-in and the evals. catalog.yaml only says which of those locales this
service serves and through which providers; load_catalog() merges the two.
"""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from tts_api.core.models import Professionalism, Tone

ProviderName = Literal["elevenlabs", "piper"]


class LocaleSpec(BaseModel):
    label: str
    name: str
    language: Literal["de", "fr", "it", "en"]
    kind: Literal["standard", "dialect"]
    providers: list[ProviderName] = Field(min_length=1)
    safe_fallback: str | None = None

    def id(self, code: str) -> str:
        """The "<label>-<code>" form used across the repo, e.g. "Basel-gsw-BS"."""
        return f"{self.label}-{code}"


class ElevenLabsStyle(BaseModel):
    stability: float = Field(ge=0, le=1)
    style: float = Field(ge=0, le=1)
    speed: float = Field(ge=0.7, le=1.2)


class PiperStyle(BaseModel):
    length_scale: float = Field(gt=0.5, lt=2)
    noise_scale: float = Field(ge=0, le=1.5)
    noise_w_scale: float = Field(ge=0, le=1.5)


class ToneSpec(BaseModel):
    description: str
    elevenlabs: ElevenLabsStyle
    piper: PiperStyle


class ProfessionalismSpec(BaseModel):
    description: str
    stability_delta: float = Field(ge=-0.5, le=0.5)
    style_delta: float = Field(ge=-0.5, le=0.5)
    speed_factor: float = Field(ge=0.8, le=1.2)


class VoiceSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    provider: ProviderName
    provider_voice_id: str
    name: str
    gender: Literal["female", "male"]
    registers: list[Professionalism] = Field(min_length=1)
    locales: list[str] = Field(min_length=1)
    licence: str
    commercial_use: bool
    notes: str | None = None


class Catalog(BaseModel):
    catalog_version: str
    locales: dict[str, LocaleSpec]
    tones: dict[Tone, ToneSpec]
    professionalism: dict[Professionalism, ProfessionalismSpec]
    voices: list[VoiceSpec]

    @model_validator(mode="after")
    def _cross_check(self):
        missing_tones = set(Tone) - set(self.tones)
        if missing_tones:
            raise ValueError(f"tones missing from catalog: {sorted(missing_tones)}")
        missing_prof = set(Professionalism) - set(self.professionalism)
        if missing_prof:
            raise ValueError(f"professionalism levels missing from catalog: {sorted(missing_prof)}")
        ids = [v.id for v in self.voices]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate voice ids: {sorted(dupes)}")
        for v in self.voices:
            unknown = set(v.locales) - set(self.locales)
            if unknown:
                raise ValueError(f"voice {v.id} references unknown locales {sorted(unknown)}")
        for code, loc in self.locales.items():
            if loc.safe_fallback and loc.safe_fallback not in self.locales:
                raise ValueError(f"locale {code}: safe_fallback {loc.safe_fallback} is not a locale")
            if loc.kind == "dialect" and not loc.safe_fallback:
                raise ValueError(f"dialect locale {code} needs a safe_fallback")
            for p in loc.providers:
                if not any(v.provider == p and code in v.locales for v in self.voices):
                    raise ValueError(f"locale {code} routes to {p} but no {p} voice covers it")
        return self

    def voice(self, voice_id: str) -> VoiceSpec | None:
        return next((v for v in self.voices if v.id == voice_id), None)


SHARED_LOCALE_FIELDS = ("label", "name", "language", "kind", "safe_fallback")


def merge_shared_locales(catalog_data: dict, shared: dict) -> dict:
    """Fill each catalog locale (routing only) with its metadata from config/locales.yaml."""
    shared_locales = shared["locales"]
    merged = {}
    for code, routing in (catalog_data.get("locales") or {}).items():
        if code not in shared_locales:
            raise ValueError(f"catalog locale {code} is not in config/locales.yaml; add it there first")
        repeated = set(routing or {}) - {"providers"}
        if repeated:
            raise ValueError(f"catalog locale {code}: {sorted(repeated)} belong in config/locales.yaml, "
                             "catalog.yaml only holds providers")
        meta = {k: v for k, v in shared_locales[code].items() if k in SHARED_LOCALE_FIELDS}
        merged[code] = {**meta, **(routing or {})}
    return {**catalog_data, "locales": merged}


def read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_catalog(path: Path, locales_path: Path) -> Catalog:
    return Catalog.model_validate(merge_shared_locales(read_yaml(path), read_yaml(locales_path)))
