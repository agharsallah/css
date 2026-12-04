"""Layer 2: Apertus finds the personal data the regex rules cannot (names, addresses, health details).

Apertus only LISTS what it finds; it never rewrites the text. anonymize.py then checks each finding against the
text and does the replacing, so the model cannot change an amount or invent content.

The prompt is not in this file: it is in prompt.toml, so it can be changed without touching the code.
"""

import dataclasses
import json
import tomllib
from pathlib import Path
from typing import Protocol

from apertus_client import ApertusClient, ApertusError, ApertusSettings, extract_json

from . import config
from .models import ENTITY_TYPES

Finding = tuple[str, str]  # (exact text as in the transcript, type), e.g. ("Lea Brunner", "NAME")


class Detector(Protocol):
    """Anything that can list personal data in a text. Tests use a fake one instead of Apertus."""

    def detect(self, text: str, lang: str) -> list[Finding]:
        """May raise: the caller then falls back to the regex result (fail closed)."""
        ...


# ---------- the prompt ----------


@dataclasses.dataclass(frozen=True)
class Prompt:
    system: str
    user_template: str  # contains {lang} and {text}
    examples: list[dict]  # each: {"text": "...", "entities": [{"text": "...", "type": "..."}]}

    @classmethod
    def load(cls, path: Path = config.PROMPT_FILE) -> "Prompt":
        with open(path, "rb") as f:
            data = tomllib.load(f)
        return cls(
            system=data["system"].strip(),
            user_template=data["user_template"].strip(),
            examples=data.get("examples", []),
        )

    def messages(self, text: str, lang: str) -> list[dict[str, str]]:
        """System prompt, then each example as a user/assistant pair, then the real transcript."""
        messages = [{"role": "system", "content": self.system}]
        for example in self.examples:
            answer = {"entities": example["entities"]}
            messages.append({"role": "user", "content": self.user_template.format(lang="auto", text=example["text"])})
            messages.append({"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)})
        messages.append({"role": "user", "content": self.user_template.format(lang=lang, text=text)})
        return messages


# ---------- reading the model's answer ----------


def parse_findings(answer: object) -> list[Finding]:
    """Turn {"entities": [{"text": ..., "type": ...}]} into findings. Malformed items are skipped;
    an unknown type becomes OTHER (better masked under a vague type than not masked at all)."""
    if not isinstance(answer, dict):
        raise ApertusError("expected a JSON object with 'entities'")
    findings: list[Finding] = []
    for item in answer.get("entities", []):
        if isinstance(item, dict) and isinstance(item.get("text"), str):
            type_ = str(item.get("type", "OTHER")).upper()
            findings.append((item["text"], type_ if type_ in ENTITY_TYPES else "OTHER"))
    return findings


# ---------- the detector ----------


class ApertusDetector:
    def __init__(self, client: ApertusClient | None = None, prompt: Prompt | None = None):
        if client is None:
            # Shorter timeout and a single retry: this filter runs on every turn, a slow answer blocks the user.
            settings = dataclasses.replace(ApertusSettings.from_env(), timeout=config.TIMEOUT_SECONDS, max_retries=1)
            client = ApertusClient(settings, model=config.MODEL)
        self.client = client
        self.prompt = prompt or Prompt.load()

    @property
    def configured(self) -> bool:
        return self.client.configured

    def detect(self, text: str, lang: str) -> list[Finding]:
        answer = self.client.chat(self.prompt.messages(text, lang), temperature=0, max_tokens=800)
        return parse_findings(extract_json(answer))
