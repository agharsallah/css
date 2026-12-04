"""Where the shared YAML files are read from.

Order: $CSS_CONFIG_DIR, then the copy inside an installed wheel (css_config/data/), then the repo's config/
folder (editable install or source checkout).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

ENV_DIR = "CSS_CONFIG_DIR"
_HERE = Path(__file__).resolve().parent


def config_file(name: str) -> Path:
    if os.environ.get(ENV_DIR):
        return Path(os.environ[ENV_DIR]) / name
    for candidate in (_HERE / "data" / name, _HERE.parents[1] / name):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"{name} not found next to css_config or in config/; set {ENV_DIR}")


def read_yaml(path: Path) -> dict[str, Any]:
    import yaml  # imported here so stdlib-only helpers (locales.codes) work without PyYAML

    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)
