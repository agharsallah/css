"""Shared Apertus client for every module of the voicebot. See README.md."""

from .client import ApertusClient, ApertusError, Message, extract_json
from .settings import (
    MODEL_8B,
    MODEL_8B_THINKING,
    MODEL_70B,
    MODEL_70B_THINKING,
    ApertusSettings,
    load_dotenv,
)

__all__ = [
    "ApertusClient",
    "ApertusError",
    "ApertusSettings",
    "Message",
    "extract_json",
    "load_dotenv",
    "MODEL_8B",
    "MODEL_70B",
    "MODEL_8B_THINKING",
    "MODEL_70B_THINKING",
]
