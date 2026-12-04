"""Where the client finds its settings: environment variables, or a .env file.

The variable names are fixed by the hackathon template:
    LLM_NAME      the model, e.g. apertus-v1-5-8b
    LLM_BASE_URL  the gateway, e.g. https://gateway.keera.ch/api/v1
    LLM_API_KEY   your key (never commit it)

.env files are searched from the current folder up to the repository root, then in apertus-client/.env.
A variable that is already set wins over any file, and a .env closer to the current folder wins over one
further away. So the team keeps one .env (repo root or apertus-client/), and a module can still override the
model in its own folder.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

# The models the Keera gateway offers (December 2026).
MODEL_8B = "apertus-v1-5-8b"  # fast, supports tool calls
MODEL_70B = "apertus-v1-5-70b"  # better quality, about 7x slower, supports tool calls
MODEL_8B_THINKING = "apertus-v1-5-8b-thinking"  # reasons before answering, no tool calls
MODEL_70B_THINKING = "apertus-v1-5-70b-thinking"

DEFAULT_BASE_URL = "https://gateway.keera.ch/api/v1"


CLIENT_DIR = Path(__file__).resolve().parents[2]  # the apertus-client/ folder


def load_dotenv(start: Path | None = None) -> None:
    """Read KEY=VALUE lines from the .env files, closest first:

    1. every .env between `start` (default: the current folder) and the repository root,
    2. then apertus-client/.env, where .env.example sits, so the key works there for every module too.
    """
    folder = (start or Path.cwd()).resolve()
    for directory in [folder, *folder.parents]:
        _read_env_file(directory / ".env")
        if (directory / ".git").exists():  # stop at the repository root
            break
    _read_env_file(CLIENT_DIR / ".env")


def _read_env_file(env_file: Path) -> None:
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            # setdefault: a variable set earlier (real environment, or a closer .env) is kept
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


@dataclass(frozen=True)
class ApertusSettings:
    model: str
    base_url: str
    api_key: str = field(repr=False)  # never printed or logged
    timeout: float = 60.0  # seconds per request (LLM_TIMEOUT)
    max_retries: int = 2  # extra attempts after a timeout, a 429 or a 5xx (LLM_MAX_RETRIES)

    @classmethod
    def from_env(cls) -> "ApertusSettings":
        load_dotenv()
        return cls(
            model=os.environ.get("LLM_NAME") or MODEL_8B,
            base_url=(os.environ.get("LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/"),
            api_key=os.environ.get("LLM_API_KEY", ""),
            timeout=float(os.environ.get("LLM_TIMEOUT") or 60),
            max_retries=int(os.environ.get("LLM_MAX_RETRIES") or 2),
        )

    @property
    def configured(self) -> bool:
        """True when there is a key to call the gateway with."""
        return bool(self.api_key and self.base_url)
