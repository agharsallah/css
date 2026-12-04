"""Settings from the environment (names fixed by the hackathon template), with an optional .env file."""

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines; real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


@dataclass(frozen=True)
class LlmSettings:
    name: str
    base_url: str
    api_key: str
    timeout: float

    @property
    def configured(self) -> bool:
        return bool(self.name and self.base_url)


def llm_settings() -> LlmSettings:
    _load_dotenv(Path.cwd() / ".env")
    return LlmSettings(
        name=os.environ.get("LLM_NAME", ""),
        base_url=os.environ.get("LLM_BASE_URL", "").rstrip("/"),
        api_key=os.environ.get("LLM_API_KEY", ""),
        timeout=float(os.environ.get("PRIVACY_FILTER_LLM_TIMEOUT", "20")),
    )
