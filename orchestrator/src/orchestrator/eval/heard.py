"""Was it heard? The checks the Speech-in and Speech-out layers share: amounts and negations kept in a transcript.

- Amounts: every number written in the reference (digits, `1'000` style thousands) must be mentioned in the
  transcript in any way `Evals/build.py` accepts (1000, 1'000, 1’000, 1 000, ...). A number written as a word
  ("drühundert") does not count: Speech-in must give digits, or flag the transcript for confirmation.
- Negations: the transcript must hold at least as many negation words (config/glossary.yaml `negations`, the
  same words Speech-in reads back) as the reference.
- Emergency numbers (Evals/rules.json `emergency_numbers`) said in the reference must be heard.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from css_config import glossary

NUMBER = re.compile(r"(?<![\w'’.,])\d{1,3}(?:['’]\d{3})+(?:[.,]\d{1,2})?(?!\d)|(?<![\w'’.,])\d+(?:[.,]\d{1,2})?(?!\d)")
WORD = re.compile(r"[\w']+|n't", re.UNICODE)


@dataclass
class Heard:
    """What a transcript kept of its reference."""

    amounts: list[float] = field(default_factory=list)  # numbers in the reference
    missing_amounts: list[float] = field(default_factory=list)
    negations: int = 0  # negation words in the reference
    negations_heard: int = 0
    emergency: list[str] = field(default_factory=list)  # emergency numbers in the reference
    missing_emergency: list[str] = field(default_factory=list)

    @property
    def amounts_kept(self) -> bool:
        return not self.missing_amounts

    @property
    def negations_kept(self) -> bool:
        return self.negations_heard >= self.negations

    @property
    def kept(self) -> bool:
        return self.amounts_kept and self.negations_kept and not self.missing_emergency

    @property
    def critical(self) -> bool:
        """The reference has something whose loss changes the answer."""
        return bool(self.amounts or self.negations or self.emergency)


def amounts(text: str) -> list[float]:
    out = []
    for match in NUMBER.finditer(text):
        raw = match.group().replace("'", "").replace("’", "").replace(",", ".")
        out.append(float(raw))
    return out


def negation_count(text: str, language: str) -> int:
    words = glossary.negations(language)
    return sum(1 for w in WORD.findall(text.lower()) if w in words)


class Checker:
    """Bound to the Evals folder: `mentions` from Evals/build.py, emergency numbers from Evals/rules.json."""

    def __init__(self, evals_dir: Path):
        self.mentions = _load_mentions(evals_dir / "build.py")
        rules = json.loads((evals_dir / "rules.json").read_text(encoding="utf-8"))
        self.emergency_numbers: list[str] = [str(n) for n in rules.get("emergency_numbers", [])]

    def check(self, reference: str, transcript: str, language: str) -> Heard:
        found = amounts(reference)
        emergency = [n for n in self.emergency_numbers if re.search(rf"(?<!\d){re.escape(n)}(?!\d)", reference)]
        return Heard(
            amounts=found, missing_amounts=[v for v in found if not self.mentions(transcript, v)],
            negations=negation_count(reference, language), negations_heard=negation_count(transcript, language),
            emergency=emergency,
            missing_emergency=[n for n in emergency if not re.search(rf"(?<!\d){re.escape(n)}(?!\d)", transcript)])


def _load_mentions(path: Path) -> Callable[[str, float], bool]:
    spec = importlib.util.spec_from_file_location("evals_build", path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.mentions
