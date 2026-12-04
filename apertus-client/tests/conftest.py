"""Shared test helpers: a fake gateway, so the tests need no key and no network."""

import json

import httpx
import pytest

import apertus_client.transport as transport_module
from apertus_client import ApertusClient, ApertusSettings

SETTINGS = ApertusSettings(model="apertus-v1-5-8b", base_url="https://gw.test/api/v1", api_key="k", max_retries=2)


class FakeGateway:
    """Answers with the queued responses in order, and records every request body."""

    def __init__(self, *responses: httpx.Response | Exception):
        self.queue = list(responses)
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    @property
    def bodies(self) -> list[dict]:
        return [json.loads(r.read()) for r in self.requests]

    def client(self, **kwargs) -> ApertusClient:
        http = httpx.Client(transport=httpx.MockTransport(self.handler))
        return ApertusClient(kwargs.pop("settings", SETTINGS), http=http, **kwargs)


def answer(content: str = "", tool_calls: list[dict] | None = None, finish: str = "stop", **extra) -> httpx.Response:
    message = {"role": "assistant", "content": content, **extra}
    if tool_calls:
        message["tool_calls"] = tool_calls
        finish = "tool_calls"
    return httpx.Response(200, json={
        "model": "apertus-v1-5-8b",
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    })


def call(name: str, arguments: dict | str, call_id: str = "call_1") -> dict:
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": raw}}


def sse(*pieces: str) -> httpx.Response:
    """A streamed answer: one server-sent event per piece, then the usage event and [DONE]."""
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}" for p in pieces]
    lines.append('data: {"choices": [], "usage": {"total_tokens": 7}}')
    lines.append("data: [DONE]")
    return httpx.Response(200, content=("\n\n".join(lines) + "\n\n").encode())


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Retries wait 1 s, 2 s...: not in tests."""
    waits: list[float] = []
    monkeypatch.setattr(transport_module.time, "sleep", waits.append)
    return waits
