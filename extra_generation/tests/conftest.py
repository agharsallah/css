"""A fake Apertus: answers from a queue, records every request. No network, no key."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from apertus_client import GatewayMeta, Usage

from extra_generation import Settings, VisualGenerator
from extra_generation.models import Review, ReviewIssue

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def example(name: str) -> dict[str, Any]:
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


@dataclass
class FakeResponse:
    content: str
    truncated: bool = False
    usage: Usage = field(default_factory=lambda: Usage(100, 50, 150))
    meta: GatewayMeta = field(default_factory=lambda: GatewayMeta(request_id="req-1"))


class FakeClient:
    def __init__(self, *answers: Any, configured: bool = True):
        self.answers = list(answers)
        self.calls: list[dict[str, Any]] = []
        self.configured = configured

    def complete(self, messages: list[dict[str, Any]], **kwargs: Any) -> FakeResponse:
        self.calls.append({"messages": [dict(m) for m in messages], **kwargs})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, FakeResponse):
            return answer
        return FakeResponse(answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False))

    def chat_json(self, messages: list[dict[str, Any]], **kwargs: Any) -> Any:
        from apertus_client import extract_json

        return extract_json(self.complete(messages, **kwargs).content)


class FakeReviewer:
    """The guard, faked: answers Review verdicts from a queue (PASS when empty)."""

    def __init__(self, *reviews: Any):
        self.reviews = list(reviews)
        self.calls: list[dict[str, Any]] = []

    def review(self, **kwargs: Any) -> Review:
        self.calls.append(kwargs)
        r = self.reviews.pop(0) if self.reviews else "PASS"
        if isinstance(r, Review):
            return r
        verdict, *issue = r.split(" ", 1)
        issues = [ReviewIssue(path=issue[0].split(" ")[0], verdict=verdict, problem=issue[0])] if issue else []
        return Review(verdict=verdict, rule="apertus", model="apertus-v1-5-70b", llm_checked=True, issues=issues)


@pytest.fixture
def make_generator():
    def make(*answers: Any, configured: bool = True, reviewer: Any = None,
             **settings: Any) -> tuple[VisualGenerator, FakeClient]:
        settings.setdefault("max_attempts", 2)  # the tests below count on one repair round
        settings.setdefault("cache", 0)  # each call is a new generation, unless a test is about the cache
        client = FakeClient(*answers, configured=configured)
        return VisualGenerator(client, Settings(**settings), reviewer=reviewer), client  # type: ignore[arg-type]

    return make
