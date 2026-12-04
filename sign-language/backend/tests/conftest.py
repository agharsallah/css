from pathlib import Path

import pytest
import yaml

from sign_api.service import SignService
from sign_api.settings import ComposerSettings, Settings

VOCAB = {
    "version": "test", "locale": "sgg-CH",
    "signs": [
        {"gloss": "FRANCHISE", "text": "Franchise", "kind": "sign"},
        {"gloss": "WECHSELN", "text": "wechseln", "kind": "sign"},
        {"gloss": "WANN", "text": "wann", "kind": "sign"},
        {"gloss": "A", "text": "A", "kind": "letter"},
        {"gloss": "B", "text": "B", "kind": "letter"},
    ],
}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    vocab = tmp_path / "vocabulary.yaml"
    vocab.write_text(yaml.safe_dump(VOCAB), encoding="utf-8")
    return Settings(vocabulary_file=str(vocab), samples_dir=str(tmp_path / "samples"),
                    composer=ComposerSettings(name="template"))  # offline: no Apertus calls in tests


@pytest.fixture
def service(settings: Settings) -> SignService:
    return SignService.from_settings(settings)
