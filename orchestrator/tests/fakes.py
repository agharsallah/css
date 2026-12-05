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
from css_config import locales, responses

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
    """Like answer-engine: a generated answer for PASS, the catalogue's template (and its style) for a verdict."""
    verdict = (body.get("guard") or {}).get("verdict", "PASS")
    templated = verdict != "PASS"
    number = (body.get("guard") or {}).get("emergency_number")
    locale = locales.get(locales.resolve(body.get("locale")) or "de-CH")
    if templated:
        template = responses.get(responses.key_for(verdict), locale.language, emergency_number=number)
        display, speech, style = template.display, template.speech, template.style
        next_step = {"type": template.next_step.type, "label": template.next_step.label}
    else:
        speech, style = display.replace(" [1]", ""), responses.behaviour_style(behaviour)
        next_step = {"type": "advisor", "label": "CSS Beratung"}
    steps = [] if templated else [
        {"name": "understand", "ms": 900, "model": "apertus-v1-5-8b", "usage": {"total_tokens": 300}},
        {"name": "retrieve", "ms": 120, "detail": {"queries": 2, "backend": "http"}},
        {"name": "compose", "ms": 4000, "model": "apertus-v1-5-70b",
         "detail": {"tool_calls": ["search_knowledge"], "tools": ["search_knowledge"]}},
    ]
    return {
        "behaviour": template.behaviour if templated else behaviour, "label": verdict if templated else behaviour,
        "speech_text": speech, "display_text": display,
        "citations": [] if templated else [{"n": 1, "title": "Prämien und Kostenbeteiligung",
                                            "url": "https://www.bag.admin.ch/de/a", "publisher": "BAG"}],
        "numbers": {}, "follow_up_question": None, "next_step": next_step,
        "uncertainty": None, "language": locale.language, "locale": locale.code,
        "speech_locale_used": locale.safe_fallback if templated and locale.is_dialect else locale.code,
        "checks": [{"name": "schema", "ok": True}],
        "trace": {"trace_id": body.get("trace_id"), "steps": steps, "tool_calls": ["search_knowledge"],
                  "usage": {"total_tokens": 900}, "total_ms": 5020, "fail_reason": None},
        "session_id": body.get("session_id"), "fallback": templated, "style": style.as_dict()}


class FakeChain:
    """The three services. `calls` records (service, method, path, body) in order."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, dict[str, Any] | None]] = []
        self.down: set[str] = set()
        self.privacy: Responder = masked
        self.guardrails: Responder = guard_pass
        self.answer: Responder = answer_result
        self.sessions: set[str] = set()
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
        return {name: httpx.MockTransport(self.handler(name)) for name in ("privacy", "guardrails", "answer")}

    def bodies(self, service: str, path: str | None = None) -> list[dict[str, Any]]:
        return [b for s, m, p, b in self.calls if s == service and m == "POST" and (path is None or p == path)]

    def order(self) -> list[str]:
        return [s for s, m, p, _ in self.calls if m == "POST"]
