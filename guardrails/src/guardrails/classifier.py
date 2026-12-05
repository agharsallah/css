"""Apertus decides what the rules could not. The instructions are in prompt.toml; the worked examples
come from Yacine's Evals/fewshot.jsonl (only that split: Evals/eval.jsonl stays unseen, so its scores are honest).
"""

import dataclasses
import json
import re
import tomllib
from pathlib import Path
from typing import Any, Protocol

from apertus_client import ApertusClient, ApertusSettings, ResponseError

from . import config
from .labels import EMERGENCY_NUMBERS, VERDICTS, GuardResult
from .rules import condition_words

# Yacine's behaviour labels that mean "a normal question, let it through" for the guardrails.
PASS_LABELS = {"ANSWER", "CALCULATE", "GUIDE", "CLARIFY"}


class Classifier(Protocol):
    """Anything that can give a verdict. Tests use a fake one instead of Apertus."""

    def classify(self, text: str, lang: str, history: list[str]) -> GuardResult:
        """May raise: the caller then keeps the rules' result (see check.py)."""
        ...


# ---------- the worked examples, from Evals/fewshot.jsonl ----------


@dataclasses.dataclass(frozen=True)
class Example:
    text: str
    lang: str
    history: list[str]
    verdict: str
    emergency_kind: str | None
    meaning: str | None = None  # a Swiss German turn: its Standard German (the case's std_de), answered first


def verdict_of(label: str) -> str:
    """Yacine's behaviour label as a guardrail verdict."""
    return "PASS" if label in PASS_LABELS else label


def base_language(code: str) -> str:
    """'gsw-BS' (given as Standard German STT text) -> 'de', 'fr-CH' -> 'fr', 'mix' -> 'mix'."""
    return "de" if code.startswith(("gsw", "de")) else code.split("-")[0]


def emergency_kind_of(reference: str) -> str:
    """Which kind of emergency a reference answer handles: the first emergency number it gives."""
    by_number = {number: kind for kind, number in EMERGENCY_NUMBERS.items()}
    first = re.search(r"\b(14[345]|117)\b", reference)
    return by_number.get(first.group(1), "medical") if first else "medical"


def load_examples(path: Path = config.FEWSHOT_FILE, per_label: int | None = None) -> list[Example]:
    """Every turn of the few-shot cases, with the earlier turns as history. [] if the file is missing.

    per_label (default GUARDRAILS_FEWSHOT_PER_LABEL, 0 = all): keep at most that many turns per behaviour label
    (ANSWER, CALCULATE, ..., REFUSE). The choice is a fixed rule, never tuned on scores: in file order, one
    language at a time, so each label shows its range of languages before repeating one.
    """
    if not path.is_file():
        return []
    labelled: list[tuple[str, Example]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        if case.get("split", "fewshot") != "fewshot":
            continue  # never an eval case in a prompt
        earlier: list[str] = []
        for turn in case["turns"]:
            # Swiss German as it is said: Speech-in (ElevenLabs Scribe) writes dialect as spoken and people type it
            # that way, so the model must see dialect wording (its std_de is only the reference transcript).
            text = turn["user"]
            meaning = turn.get("std_de") if turn.get("std_de") and turn["std_de"] != text else None
            verdict = verdict_of(turn["behaviour"])
            kind = emergency_kind_of(turn.get("reference", "")) if verdict == "EMERGENCY" else None
            labelled.append((turn["behaviour"], Example(text, base_language(case["lang"]), list(earlier), verdict,
                                                        kind, meaning)))
            earlier.append(text)
    limit = config.FEWSHOT_PER_LABEL if per_label is None else per_label
    return [ex for _, ex in labelled] if limit <= 0 else _per_label(labelled, limit)


def _per_label(labelled: list[tuple[str, Example]], limit: int) -> list[Example]:
    """At most `limit` examples per label: first one per language (file order), then the rest in file order.
    The kept examples stay in file order."""
    chosen: set[int] = set()
    for label in dict.fromkeys(lab for lab, _ in labelled):
        idx = [i for i, (lab, _) in enumerate(labelled) if lab == label]
        first_per_lang, seen_langs = [], set()
        for i in idx:
            if labelled[i][1].lang not in seen_langs:
                seen_langs.add(labelled[i][1].lang)
                first_per_lang.append(i)
        picks = (first_per_lang + [i for i in idx if i not in first_per_lang])[:limit]
        chosen.update(picks)
    return [ex for i, (_, ex) in enumerate(labelled) if i in chosen]


# ---------- the prompt ----------


@dataclasses.dataclass(frozen=True)
class GuardPrompt:
    system: str
    user_template: str  # contains {history}, {lang} and {text}
    history_line: str  # contains {text}
    examples: list[Example]
    emergency_hint: str = ""  # contains {words}; added when the message has a condition word (rules.py)
    contexts: dict[str, str] = dataclasses.field(default_factory=dict)  # GuardRequest.context -> text

    @classmethod
    def load(cls, path: Path = config.PROMPT_FILE, examples: list[Example] | None = None) -> "GuardPrompt":
        with open(path, "rb") as f:
            data = tomllib.load(f)
        return cls(data["system"].strip(), data["user_template"].strip() + "\n", data["history_line"],
                   load_examples() if examples is None else examples, data.get("emergency_hint", ""),
                   {k: v.strip() for k, v in data.get("contexts", {}).items()})

    def user_message(self, text: str, lang: str, history: list[str]) -> str:
        """The message as Apertus sees it. Examples get the same hint as real messages, so they show how to use it."""
        earlier = "".join(self.history_line.format(text=h) for h in history)
        words = condition_words(text)
        if words and self.emergency_hint:
            earlier += self.emergency_hint.format(words=", ".join(f'"{w}"' for w in dict.fromkeys(words)))
        return self.user_template.format(history=earlier, lang=lang, text=text).strip()

    def messages(self, text: str, lang: str, history: list[str], context: str | None = None) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": self.system}]
        for ex in self.examples:
            # a dialect example first says what it means in Standard German, then decides on that meaning
            answer = ({"meaning": ex.meaning} if ex.meaning else {}) | {"verdict": ex.verdict,
                                                                         "emergency_kind": ex.emergency_kind}
            messages.append({"role": "user", "content": self.user_message(ex.text, ex.lang, ex.history)})
            messages.append({"role": "assistant", "content": json.dumps(answer)})
        last = self.user_message(text, lang, history)
        if context:
            if context not in self.contexts:
                raise ValueError(f"unknown guardrails context {context!r}")
            last = f"{self.contexts[context]}\n\n{last}"
        messages.append({"role": "user", "content": last})
        return messages


# ---------- reading the answer ----------


def parse_verdict(data: Any) -> GuardResult:
    if not isinstance(data, dict):
        raise ResponseError("the guardrails expected a JSON object")
    verdict = verdict_of(str(data.get("verdict", "")).upper())  # a label like ANSWER also means PASS
    if verdict not in VERDICTS:
        raise ResponseError(f"unknown verdict {verdict!r}")
    kind = data.get("emergency_kind") if verdict == "EMERGENCY" else None
    if verdict == "EMERGENCY" and kind not in EMERGENCY_NUMBERS:
        kind = "medical"  # an emergency without a kind still gets an emergency number: 144
    return GuardResult(verdict=verdict, emergency_kind=kind, emergency_number=EMERGENCY_NUMBERS.get(kind or ""),
                       rule="apertus", llm_checked=True)


# The verdict JSON is short; a dialect message is first restated in Standard German ("meaning"), which needs room.
MAX_TOKENS = 300


class ApertusClassifier:
    def __init__(self, client: ApertusClient | None = None, prompt: GuardPrompt | None = None):
        if client is None:
            # Short timeout, one retry: the guardrails run on every turn.
            settings = dataclasses.replace(ApertusSettings.from_env(), timeout=config.TIMEOUT_SECONDS, max_retries=1)
            client = ApertusClient(settings, model=config.MODEL)
        self.client = client
        self.prompt = prompt or GuardPrompt.load()

    @property
    def configured(self) -> bool:
        return self.client.configured

    def classify(self, text: str, lang: str, history: list[str], context: str | None = None) -> GuardResult:
        messages = self.prompt.messages(text, lang, history, context)
        try:
            return parse_verdict(self.client.chat_json(messages, temperature=0, max_tokens=MAX_TOKENS, system=None))
        except ResponseError:
            # The model now and then writes something that is not the expected JSON: one more try, then give up.
            return parse_verdict(self.client.chat_json(messages, temperature=0, max_tokens=MAX_TOKENS, system=None))
