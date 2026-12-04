"""Settings: config/sign.yaml, overridden by environment variables (prefix SIGN_API_, "__" for nesting).

    SIGN_API_RECOGNIZER__NAME=dtw_knn
    SIGN_API_COMPOSER__NAME=apertus
    SIGN_API_CONFIG=/path/to/other.yaml

The Apertus key is read from .env (backend/.env, or the shared apertus-client/.env) by apertus-client.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # the backend/ folder
DEFAULT_CONFIG = ROOT / "config" / "sign.yaml"


class FeatureSettings(BaseModel):
    left_handed: bool = False
    include_face: bool = False
    default_aspect: float = 4 / 3  # for clips that do not say (the web app asks the camera for 4:3)


class SegmentationSettings(BaseModel):
    min_frames: int = 6
    max_frames: int = 120
    rest_frames: int = 10
    rest_speed: float = 0.035
    rest_below: float = 2.2  # a wrist this many shoulder widths below the shoulders is resting, not signing
    split_on_still: bool = False


class RecognizerSettings(BaseModel):
    name: str = "dtw_knn"
    resample_frames: int = 24
    k: int = 1
    band: float = 0.25
    temperature: float = 0.15
    min_confidence: float = 0.45
    max_distance: float | None = None  # reject matches farther than this (needed when only one gloss is trained)
    top_n: int = 3
    options: dict[str, Any] = Field(default_factory=dict)  # free-form settings for recognizers you add


class ComposerSettings(BaseModel):
    name: str = "template"
    apertus_model: str | None = None
    apertus_temperature: float = 0.0
    apertus_max_tokens: int = 200


class ServerSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8050
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])


class _YamlSource(PydanticBaseSettingsSource):
    def __init__(self, settings_cls: type[BaseSettings], path: Path):
        super().__init__(settings_cls)
        self.path = path

    def get_field_value(self, field, field_name):  # pragma: no cover - __call__ returns everything
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        import yaml

        if not self.path.is_file():
            return {}
        return yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SIGN_API_", env_nested_delimiter="__", extra="ignore")

    locale: str = "sgg-CH"
    vocabulary_file: str = "config/vocabulary.yaml"
    samples_dir: str = "data/samples"
    features: FeatureSettings = Field(default_factory=FeatureSettings)
    segmentation: SegmentationSettings = Field(default_factory=SegmentationSettings)
    recognizer: RecognizerSettings = Field(default_factory=RecognizerSettings)
    composer: ComposerSettings = Field(default_factory=ComposerSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings,
                                   file_secret_settings):
        path = Path(os.environ.get("SIGN_API_CONFIG") or DEFAULT_CONFIG)
        return init_settings, env_settings, _YamlSource(settings_cls, path)

    def path(self, value: str) -> Path:
        """A path from the config, relative to the backend/ folder."""
        p = Path(value)
        return p if p.is_absolute() else (ROOT / p).resolve()


def load_settings(**overrides: Any) -> Settings:
    return Settings(**overrides)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
