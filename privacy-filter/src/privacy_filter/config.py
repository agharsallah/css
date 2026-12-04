"""Settings of the privacy filter. Each one has a default, so nothing has to be set.

The Apertus connection itself (LLM_BASE_URL, LLM_API_KEY) comes from the shared apertus-client, which reads
the .env at the repository root. Only what is specific to this module is here:

    PRIVACY_FILTER_MODEL    Apertus model for this module. Default: apertus-v1-5-8b (fast).
                            Switch to apertus-v1-5-70b for better recall (about 7x slower).
    PRIVACY_FILTER_PROMPT   path to the prompt file. Default: privacy-filter/prompt.toml
    PRIVACY_FILTER_TIMEOUT  seconds to wait for Apertus before giving up. Default: 20
"""

import os
from pathlib import Path

from apertus_client import MODEL_8B, load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[2]  # the privacy-filter/ folder

load_dotenv()  # so the variables above can also be set in a .env file

MODEL = os.environ.get("PRIVACY_FILTER_MODEL") or MODEL_8B
PROMPT_FILE = Path(os.environ.get("PRIVACY_FILTER_PROMPT") or PROJECT_DIR / "prompt.toml")
TIMEOUT_SECONDS = float(os.environ.get("PRIVACY_FILTER_TIMEOUT") or 20)
