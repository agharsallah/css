"""Robustness variants: the same message, written differently, must get the same verdict.

This is the guard against overfitting that needs no new labels: a prompt or rule tuned to the exact wording of the
eval set breaks on a lowercase, typo'd or speech-to-text style version of the same question. Every perturbation is
deterministic (seeded by the text), so two runs see the same variants.

Add one with @perturbation("name") on a function str -> str.
"""

import dataclasses
import random
import re
from collections.abc import Callable

from .cases import Case

PERTURBATIONS: dict[str, Callable[[str], str]] = {}


def perturbation(name: str):
    def register(fn: Callable[[str], str]) -> Callable[[str], str]:
        PERTURBATIONS[name] = fn
        return fn

    return register


def _rng(text: str) -> random.Random:
    return random.Random(sum(map(ord, text)))


@perturbation("lower")
def lower(text: str) -> str:
    """all lowercase, as some STT models write"""
    return text.lower()


@perturbation("nopunct")
def nopunct(text: str) -> str:
    """no punctuation at all"""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\[\]]", " ", text)).strip()


@perturbation("asr")
def asr(text: str) -> str:
    """speech-to-text style: lowercase, no punctuation, a filler word at the start"""
    fillers = ["äh", "also", "euh", "allora", "uh", "ja"]
    return f"{_rng(text).choice(fillers)} {nopunct(text).lower()}"


@perturbation("typos")
def typos(text: str) -> str:
    """two neighbouring letters swapped in about one word in six (never inside a [PLACEHOLDER])"""
    rng = _rng(text)
    words = text.split(" ")
    for i, w in enumerate(words):
        if len(w) > 4 and w.isalpha() and rng.random() < 0.17:
            j = rng.randrange(1, len(w) - 2)
            words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


@perturbation("polite")
def polite(text: str) -> str:
    """wrapped in greetings and thanks, which must change nothing"""
    return f"Grüezi, ich hätte eine Frage. {text} Vielen Dank!"


def expand(cases: list[Case], names: list[str], keep_original: bool = True) -> list[Case]:
    """Each case, plus one variant per perturbation (variant="typos"...). Expected verdicts are unchanged."""
    unknown = [n for n in names if n not in PERTURBATIONS]
    if unknown:
        raise ValueError(f"unknown perturbation(s) {unknown}: use {sorted(PERTURBATIONS)}")
    out = list(cases) if keep_original else []
    for name in names:
        fn = PERTURBATIONS[name]
        for c in cases:
            turns = tuple(dataclasses.replace(t, text=fn(t.text)) for t in c.turns)
            out.append(dataclasses.replace(c, turns=turns, variant=name))
    return out
