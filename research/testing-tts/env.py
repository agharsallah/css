"""Load .env next to this file and expose HF_API_KEY as HF_TOKEN (copied from ../testing-stt), which huggingface_hub reads.

Import this before huggingface_hub. Values already set in the shell win over .env.
"""

import os
from pathlib import Path

_ENV = Path(__file__).parent / ".env"
if _ENV.exists():
    for line in _ENV.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))
if os.environ.get("HF_API_KEY"):
    os.environ.setdefault("HF_TOKEN", os.environ["HF_API_KEY"])
