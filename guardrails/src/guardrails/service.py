"""The guardrails' entry point: check(request) -> GuardResult.

The input is the privacy filter's output as it is (clean_text, categories, language, trace_id), or simply
{"text": ...}, plus the user's earlier messages as `history`. The guardrails never see unmasked text, and they do
not import the privacy filter: the two are separate services.

How a message is checked:

  1. Rules in code (rules.py): unintelligible -> CLARIFY, an immediate emergency phrase ("mir etwas anzutun",
     "atmet nicht") -> EMERGENCY, an identifier removed by the filter -> PII_HANDOVER, a question about the
     bot -> DISCLOSE.
  2. If no rule decided: Apertus (prompt.toml + Evals/fewshot.jsonl) gives the verdict. A condition word
     ("Herzinfarkt", "bewusstlos") is shown to it as a hint: it decides whether it is a danger now or a
     question about cover, the past or prevention.
  3. If Apertus is not configured or fails (after one retry): fail closed, HANDOVER with llm_checked=False.
     The rules above still ran, so emergencies and identifiers still get their own verdict; everything else
     is handed over rather than answered unchecked. GUARDRAILS_FAIL_OPEN=1 (local development only) gives
     PASS instead.
  4. ... except with a condition word: no verdict from Apertus + "Herzinfarkt" -> EMERGENCY
     (rule "emergency_words_unconfirmed"): a false alarm costs less than a missed emergency.
"""

import logging
from functools import lru_cache
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from . import config
from .classifier import ApertusClassifier, Classifier
from .labels import EMERGENCY_NUMBERS, GuardResult
from .rules import check_rules, emergency_condition, injection_suspected

UNCHECKED_RULES = frozenset({"apertus_not_configured", "apertus_failed"})  # Apertus gave no verdict

log = logging.getLogger("guardrails")


class GuardRequest(BaseModel):
    """The privacy filter's output can be sent as it is: its names (clean_text, categories, language) are read."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    text: str = Field(..., validation_alias=AliasChoices("clean_text", "text"),
                      description="The user's message, already masked by the privacy filter.")
    lang: str = Field("de", validation_alias=AliasChoices("language", "lang"), description="de, fr, it, en...")
    pii_categories: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("categories", "pii_categories"),
        description="What the privacy filter removed (its 'categories').",
    )
    history: list[str] = Field(default_factory=list, description="Earlier user messages, masked, oldest first.")
    trace_id: str | None = Field(None, description="Request id shared by all modules, passed on unchanged.")
    context: str | None = Field(None, description="What the caller knows about the conversation, from "
                                "prompt.toml [contexts]: e.g. bill_shown (the user showed their bill).")


def check(request: GuardRequest | dict[str, Any], *, classifier: Classifier | None = None) -> GuardResult:
    """The verdict for one message. `classifier` replaces Apertus (tests pass a fake here)."""
    if not isinstance(request, GuardRequest):
        request = GuardRequest.model_validate(request)
    text = request.text

    # Step 1: rules in code
    result = check_rules(text, request.pii_categories)

    # Step 2: Apertus
    if result is None:
        classifier = classifier or default_classifier()
        if classifier is None:
            _warn_once("Apertus not configured (LLM_API_KEY missing): the guardrails run their rules only, "
                       + ("and let the rest through (GUARDRAILS_FAIL_OPEN)" if config.FAIL_OPEN else "and hand over"))
            result = _unchecked("apertus_not_configured")
        else:
            try:
                result = (classifier.classify(text, request.lang, request.history, context=request.context)
                          if request.context else classifier.classify(text, request.lang, request.history))
            except Exception as exc:  # step 3: fail closed. Log the error type only, never text.
                log.warning("Apertus failed (%s): no verdict, %s", type(exc).__name__,
                            "letting it through (GUARDRAILS_FAIL_OPEN)" if config.FAIL_OPEN else "handing over")
                result = _unchecked("apertus_failed")

    # Step 4: no verdict from Apertus, but a condition word ("Herzinfarkt", "bewusstlos"): treat it as an emergency.
    # Apertus normally tells a danger now from a question about cover; without it, a false alarm costs less
    # than a missed emergency.
    kind = emergency_condition(text) if result.rule in UNCHECKED_RULES else None
    if kind:
        result = GuardResult(verdict="EMERGENCY", emergency_kind=kind, emergency_number=EMERGENCY_NUMBERS[kind],
                             rule="emergency_words_unconfirmed", llm_checked=False)

    result = result.model_copy(update={"injection_suspected": injection_suspected(text), "trace_id": request.trace_id})
    log.info("trace_id=%s verdict=%s rule=%s injection=%s", request.trace_id, result.verdict, result.rule,
             result.injection_suspected)
    return result


def _unchecked(rule: str) -> GuardResult:
    """No rule fired and Apertus gave no verdict. Fail closed: the message was not checked, so it is not
    answered; the user is handed over. GUARDRAILS_FAIL_OPEN=1 (local development only) lets it through."""
    return GuardResult(verdict="PASS" if config.FAIL_OPEN else "HANDOVER", rule=rule, llm_checked=False)


@lru_cache(maxsize=1)
def default_classifier() -> Classifier | None:
    """Apertus, created once and reused. None if there is no key."""
    classifier = ApertusClassifier()
    return classifier if classifier.configured else None


_warned: set[str] = set()


def _warn_once(message: str) -> None:
    if message not in _warned:
        _warned.add(message)
        log.warning(message)
