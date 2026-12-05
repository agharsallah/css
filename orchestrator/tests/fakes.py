"""Fake privacy-filter, guardrails and answer-engine behind httpx.MockTransport: no network, no Apertus.

Each fake answers with the real services' JSON shapes (their README / API docs). A test changes one service's
behaviour by replacing its responder, or takes it down with `chain.down.add("guardrails")`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

import httpx

Responder = Callable[[dict[str, Any]], dict[str, Any] | httpx.Response]

NAME = re.compile(r"\bLea Brunner\b")


def masked(body: dict[str, Any], llm_checked: bool = True) -> dict[str, Any]:
    clean, n = NAME.subn("[NAME_1]", body["text"])
    return {"clean_text": clean, "pii_found": bool(n), "categories": ["NAME"] if n else [],
            "entities": [{"type": "NAME", "placeholder": "[NAME_1]", "source": "llm"}] if n else [],
            "llm_checked": llm_checked, "language": body.get("lang"), "trace_id": body.get("trace_id")}


def guard_pass(body: dict[str, Any]) -> dict[str, Any]:
    return {"verdict": "PASS", "rule": "apertus", "injection_suspected": False, "llm_checked": True,
            "trace_id": body.get("trace_id")}


def guard_emergency(body: dict[str, Any]) -> dict[str, Any]:
    return {"verdict": "EMERGENCY", "emergency_kind": "medical", "emergency_number": "144",
            "rule": "emergency_words", "injection_suspected": False, "llm_checked": False,
            "trace_id": body.get("trace_id")}


def answer_result(body: dict[str, Any], display: str = "Die Franchise ist der Betrag, den Sie zuerst zahlen, "
                                                          "danach 10 % Selbstbehalt [1].",
                  behaviour: str = "ANSWER") -> dict[str, Any]:
    verdict = (body.get("guard") or {}).get("verdict", "PASS")
    templated = verdict != "PASS"
    number = (body.get("guard") or {}).get("emergency_number")
    if templated:
        display = f"Rufen Sie sofort {number} an." if number else "Ich verbinde Sie mit einer Beraterin."
    steps = [] if templated else [
        {"name": "understand", "ms": 900, "model": "apertus-v1-5-8b", "usage": {"total_tokens": 300}},
        {"name": "retrieve", "ms": 120, "detail": {"queries": 2, "backend": "http"}},
        {"name": "compose", "ms": 4000, "model": "apertus-v1-5-70b",
         "detail": {"tool_calls": ["search_knowledge"], "tools": ["search_knowledge"]}},
    ]
    return {
        "behaviour": "HANDOVER" if templated else behaviour, "label": verdict if templated else behaviour,
        "speech_text": display.replace(" [1]", ""), "display_text": display,
        "citations": [] if templated else [{"n": 1, "title": "Prämien und Kostenbeteiligung",
                                            "url": "https://www.bag.admin.ch/de/a", "publisher": "BAG"}],
        "numbers": {}, "follow_up_question": None,
        "next_step": {"type": "emergency" if number else "advisor", "label": number or "CSS Beratung"},
        "uncertainty": None, "language": "de", "locale": body.get("locale", "de-CH"),
        "speech_locale_used": body.get("locale", "de-CH"), "checks": [{"name": "schema", "ok": True}],
        "trace": {"trace_id": body.get("trace_id"), "steps": steps, "tool_calls": ["search_knowledge"],
                  "usage": {"total_tokens": 900}, "total_ms": 5020, "fail_reason": None},
        "session_id": body.get("session_id"), "fallback": templated}


class FakeChain:
    """The three services. `calls` records (service, method, path, body) in order."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, dict[str, Any] | None]] = []
        self.down: set[str] = set()
        self.privacy: Responder = masked
        self.guardrails: Responder = guard_pass
        self.answer: Responder = answer_result
        self.sessions: set[str] = set()
        self.documents = FakeDocuments({})  # knowledge-api documents, for the Retrieval layer of an eval run
        self.health: dict[str, Callable[[], httpx.Response]] = {
            "privacy": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True}),
            "guardrails": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True}),
            "answer": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True,
                                                        "knowledge": {"status": "ok"}, "memory": "memory"}),
        }

    def handler(self, service: str) -> Callable[[httpx.Request], httpx.Response]:
        def handle(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content) if request.content else None
            self.calls.append((service, request.method, request.url.path, body))
            if service in self.down:
                raise httpx.ConnectError("connection refused", request=request)
            if request.url.path == "/health":
                return self.health[service]()
            if service == "answer" and request.method == "DELETE":
                sid = request.url.path.rsplit("/", 1)[-1]
                if sid in self.sessions:
                    self.sessions.discard(sid)
                    return httpx.Response(204)
                return httpx.Response(404, json={"detail": "unknown or expired session"})
            responder = getattr(self, service)
            if service == "answer" and body and body.get("session_id"):
                self.sessions.add(body["session_id"])
            out = responder(body or {})
            return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out)

        return handle

    def transports(self) -> dict[str, httpx.AsyncBaseTransport]:
        out: dict[str, httpx.AsyncBaseTransport] = {name: httpx.MockTransport(self.handler(name))
                                                    for name in ("privacy", "guardrails", "answer")}
        return out | {"knowledge": self.documents.transport()}

    def bodies(self, service: str, path: str | None = None) -> list[dict[str, Any]]:
        return [b for s, m, p, b in self.calls if s == service and m == "POST" and (path is None or p == path)]

    def order(self) -> list[str]:
        return [s for s, m, p, _ in self.calls if m == "POST"]


# ---------- the eval layers: knowledge-api documents and the judge ----------

class FakeDocuments:
    """knowledge-api `GET /v1/documents/{id}`: `pages` maps content id -> (url, {lang: url} translations)."""

    def __init__(self, pages: dict[str, tuple[str, dict[str, str]]]):
        self.pages = pages
        self.requests: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        content_id = request.url.path.removeprefix("/v1/documents/")
        self.requests.append(content_id)
        if content_id not in self.pages:
            return httpx.Response(404, json={"detail": "unknown document"})
        url, translations = self.pages[content_id]
        return httpx.Response(200, json={"content_id": content_id, "url": url, "translations": translations,
                                         "text": "..."})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)


class _Reply:
    def __init__(self, content: str):
        self.content = content


class FakeJudgeClient:
    """Stands in for ApertusClient in the judge: `score(user_message)` returns the reply text (or an exception
    to raise)."""

    def __init__(self, score: Callable[[str], str | Exception] | None = None):
        self.score = score or (lambda _text: '{"score": 5, "reason": "clear"}')
        self.calls: list[dict[str, Any]] = []

    def complete(self, messages: list[dict[str, Any]], **options: Any) -> _Reply:
        text = messages[-1]["content"]
        self.calls.append({"text": text, "system": messages[0]["content"], **options})
        reply = self.score(text)
        if isinstance(reply, Exception):
            raise reply
        return _Reply(reply)
