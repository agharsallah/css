"""Offline test helpers: a fake Apertus gateway (httpx MockTransport, as in apertus-client's tests) that answers
per pipeline step, and a fake knowledge base. No key, no network."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import apertus_client.transport as transport_module
import httpx
import pytest
from apertus_client import ApertusClient, ApertusSettings

from answer_engine.engine import AnswerEngine
from answer_engine.knowledge import KnowledgeError, Passage, SearchResult
from answer_engine.memory import InMemoryStore
from answer_engine.settings import Settings

LLM = ApertusSettings(model="apertus-v1-5-8b", base_url="https://gw.test/api/v1", api_key="k", max_retries=0)


def step_of(body: dict[str, Any]) -> str:
    """Which pipeline step sent this request (from its system prompt)."""
    first = body["messages"][0]["content"]
    if "Task: understand" in first:
        return "understand"
    if "Task: say it in Swiss German" in first:
        return "dialect"
    if "Task: summarize" in first:
        return "summarize"
    if "# Repair" in first:
        return "repair"
    return "compose"


def completion(content: str | dict | None = None, tool_calls: list[dict] | None = None) -> httpx.Response:
    text = content if isinstance(content, str) or content is None else json.dumps(content, ensure_ascii=False)
    message: dict[str, Any] = {"role": "assistant", "content": text}
    finish = "stop"
    if tool_calls:
        message["tool_calls"], finish = tool_calls, "tool_calls"
    return httpx.Response(200, json={"model": "fake", "choices": [{"message": message, "finish_reason": finish}],
                                     "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


def tool_call(name: str, arguments: dict, call_id: str = "call_1") -> dict:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}


class FakeGateway:
    """Answers each request with `script[step]`: a dict/str (the JSON answer), a list (one item per call, in order),
    a callable(body) -> httpx.Response, or an httpx.Response. Records every request body with its step."""

    def __init__(self, **script: Any):
        self.script = script
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.headers: list[dict[str, str]] = []  # request headers, in the order of `calls`

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.read())
        step = step_of(body)
        self.calls.append((step, body))
        self.headers.append(dict(request.headers))
        item = self.script.get(step)
        if isinstance(item, list):
            item = item.pop(0) if len(item) > 1 else item[0]
        if callable(item):
            return item(body)
        if isinstance(item, httpx.Response):
            return item
        if item is None:
            raise AssertionError(f"no scripted answer for step {step}")
        return completion(item)

    def steps(self) -> list[str]:
        return [s for s, _ in self.calls]

    def bodies(self, step: str) -> list[dict[str, Any]]:
        return [b for s, b in self.calls if s == step]

    def client(self) -> ApertusClient:
        return ApertusClient(LLM, http=httpx.Client(transport=httpx.MockTransport(self.handler)))


PASSAGES = [
    Passage(id="c1", content_id="page:1", title="Prämien und Kostenbeteiligung", url="https://www.bag.admin.ch/de/a",
            url_in_lang="https://www.bag.admin.ch/de/a", section="Kostenbeteiligung > Franchise", publisher="BAG",
            text="Die ordentliche Franchise beträgt CHF 300 pro Jahr. Danach zahlen Sie 10 % Selbstbehalt, "
                 "höchstens CHF 700 pro Jahr (Kinder CHF 350).", score=0.9, lang="de"),
    Passage(id="c2", content_id="page:2", title="Wählbare Franchisen", url="https://www.bag.admin.ch/de/b",
            url_in_lang="https://www.bag.admin.ch/de/b", publisher="BAG",
            text="Wählbare Franchisen für Erwachsene: CHF 500, 1000, 1500, 2000 und 2500.", score=0.7, lang="de"),
]


class FakeKnowledge:
    def __init__(self, passages: list[Passage] | None = None, fail: bool = False):
        self.passages = list(PASSAGES if passages is None else passages)
        self.fail = fail
        self.searches: list[dict[str, Any]] = []

    def search(self, query, *, lang=None, top_k=5, max_chars=6000, exclude_ids=None, trace_id=None) -> SearchResult:
        self.searches.append({"query": query, "lang": lang, "exclude_ids": list(exclude_ids or []),
                              "trace_id": trace_id})
        if self.fail:
            raise KnowledgeError("knowledge-api unreachable: ConnectError")
        return SearchResult(query=query, passages=[p for p in self.passages if p.id not in (exclude_ids or [])])

    def read_document(self, content_id, *, lang=None, section=None, max_chars=6000, trace_id=None):
        raise KnowledgeError("not in the fake")

    def health(self):
        return {"status": "ok"}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(transport_module.time, "sleep", lambda _s: None)


@pytest.fixture
def settings() -> Settings:
    s = Settings()
    s.retrieval.backend = "http"
    s.memory.backend = "memory"
    return s


@pytest.fixture
def make_engine(settings) -> Callable[..., AnswerEngine]:
    def build(gateway: FakeGateway, knowledge: Any = "default", store: Any = None, **overrides: Any) -> AnswerEngine:
        for dotted, value in overrides.items():
            section, key = dotted.split("__")
            setattr(getattr(settings, section), key, value)
        kb = FakeKnowledge() if knowledge == "default" else knowledge
        return AnswerEngine(settings, client=gateway.client(), knowledge=kb,
                            store=store if store is not None else InMemoryStore())

    return build


# Typical step answers -------------------------------------------------------------------------------------------

def understood(behaviour: str = "ANSWER", slots: dict | None = None, question: str = "Frage", **extra) -> dict:
    return {"standalone_question": question, "behaviour": behaviour, "slots": slots or {},
            "queries": ["Franchise Selbstbehalt"], **extra}


def composed(display: str, speech: str, behaviour: str = "ANSWER", citations: list[int] | None = None,
             **extra) -> dict:
    return {"behaviour": behaviour, "display_text": display, "speech_text": speech,
            "citations": citations if citations is not None else [1], "follow_up_question": None,
            "next_step": {"type": "advisor", "label": "CSS Beratung"}, "uncertainty": None, **extra}
