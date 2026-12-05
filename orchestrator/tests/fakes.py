"""Fake services behind httpx.MockTransport: no network, no Apertus, no models.

privacy-filter, guardrails and answer-engine answer with the real services' JSON shapes (their README / API docs);
Speech-in, tts-api and sign-api too (detection-transcription/src/server.py, tts-api/docs/API.md, sign-api). A test
changes one service's behaviour by replacing its responder, or takes it down with `chain.down.add("guardrails")`.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from typing import Any

import httpx
from css_config import locales, responses

Responder = Callable[[dict[str, Any]], dict[str, Any] | httpx.Response]

NAME = re.compile(r"\bLea Brunner\b")
SERVICES = ("privacy", "guardrails", "answer", "speech_in", "tts", "sign", "visual")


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
                  behaviour: str = "ANSWER", template_step: bool = False) -> dict[str, Any]:
    """Like answer-engine: a generated answer for PASS, the catalogue's template (and its style) for a verdict.
    `template_step`: the template's trace step `{"name": "template", "detail": {"key": ...}}`, as answer-engine
    records it (off by default: older tests read "no steps" as "a template")."""
    verdict = (body.get("guard") or {}).get("verdict", "PASS")
    templated = verdict != "PASS"
    number = (body.get("guard") or {}).get("emergency_number")
    locale = locales.get(locales.resolve(body.get("locale")) or "de-CH")
    if templated:
        key = responses.key_for(verdict)
        template = responses.get(key, locale.language, emergency_number=number)
        display, speech, style = template.display, template.speech, template.style
        next_step = {"type": template.next_step.type, "label": template.next_step.label}
    else:
        speech, style = display.replace(" [1]", ""), responses.behaviour_style(behaviour)
        next_step = {"type": "advisor", "label": "CSS Beratung"}
    named = [{"name": "template", "ms": 0, "detail": {"key": key}}] if templated and template_step else []
    steps = named if templated else [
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
        "session_id": body.get("session_id"), "fallback": templated, "style": style.as_dict(),
        "speech_text_standard": None if templated or body.get("channel") == "text" else speech}


DONUT_PLAN = {"form": "donut", "rule": "calculation", "hint": "Wer zahlt welchen Teil der Rechnung",
              "data": {"bill": 1000, "franchise": 300, "franchise_part": 300, "co_payment": 70, "customer": 370,
                       "insurer": 630}, "question": "Was zahle ich bei einer Rechnung über CHF 1000?"}


def visual_result(body: dict[str, Any]) -> dict[str, Any]:
    """extra_generation's POST /v1/visual (extra_generation/docs/API.md): a valid donut for the plan it got."""
    visual = {"kind": "chart", "version": 1, "locale": "de-CH", "title": "Ihre Rechnung über CHF 1'000",
              "alt": "Sie zahlen CHF 370, die Krankenkasse CHF 630.",
              "chart": {"type": "donut", "unit": "CHF", "segments": [{"label": "Sie", "value": 370},
                                                                      {"label": "Krankenkasse", "value": 630}]}}
    return {"ok": True, "visual": visual, "form": body.get("form") if body.get("form") != "auto" else "donut",
            "locale": "de-CH", "reason": None, "errors": [],
            "review": {"verdict": "PASS", "rule": "apertus", "model": "apertus-v1-5-70b", "llm_checked": True,
                       "issues": [], "ms": 600},
            "trace": {"model": "apertus-v1-5-8b", "review_model": "apertus-v1-5-70b", "prompt_version": "1.0+abc",
                      "attempts": [{"n": 1, "ms": 2300, "errors": []}], "ms": 2310, "cached": False,
                      "request_ids": ["r1", "r2"]}}


def dialect_result(body: dict[str, Any]) -> dict[str, Any]:
    """answer-engine's /v1/dialect: the text 'rendered' (marked) in the dialect asked for; gsw and standard: as is."""
    code = body["locale"]
    dialect = code.startswith("gsw-")
    return {"speech_text": f"[{code}] {body['text']}" if dialect else body["text"], "locale": code,
            "speech_locale_used": code if dialect else "de-CH" if code.startswith("gsw") else code,
            "checks": [{"name": "dialect_parity", "ok": True, "severity": "soft"}] if dialect else [],
            "trace": {"trace_id": body.get("trace_id"), "total_ms": 900,
                      "steps": [{"name": "dialect", "ms": 900, "model": "apertus-v1-5-70b", "ok": True}]
                      if dialect else []}}


def answer_error(body: dict[str, Any], fail_reason: str) -> dict[str, Any]:
    """answer-engine failing closed on its own (engine.py): Apertus or knowledge-api down -> the `error` template,
    label HANDOVER, `trace.fail_reason` = the exception type (answer-engine/tests/test_engine.py proves that side)."""
    locale = locales.get(locales.resolve(body.get("locale")) or "de-CH")
    template = responses.get("error", locale.language)
    return {"behaviour": template.behaviour, "label": "HANDOVER", "speech_text": template.speech,
            "display_text": template.display, "citations": [], "numbers": {}, "follow_up_question": None,
            "next_step": {"type": template.next_step.type, "label": template.next_step.label}, "uncertainty": None,
            "language": locale.language, "locale": locale.code,
            "speech_locale_used": locale.safe_fallback if locale.is_dialect else locale.code, "checks": [],
            "trace": {"trace_id": body.get("trace_id"), "fail_reason": fail_reason, "total_ms": 40,
                      "steps": [{"name": "understand", "ms": 30, "ok": fail_reason != "UnavailableError"},
                                {"name": "template", "ms": 0, "detail": {"key": "error"}}]},
            "session_id": body.get("session_id"), "fallback": True, "style": template.style.as_dict()}


class FakeClock:
    """A monotonic clock that moves only when told (circuit breakers, deadlines): no sleeping in tests."""

    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Hang:
    """An async MockTransport handler that never answers: `started` is set when the call arrives, `cancelled` says
    whether the orchestrator cancelled the call (a deadline, a client that went away)."""

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.cancelled = False
        self.calls = 0

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        self.started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        raise AssertionError("never answers")  # pragma: no cover

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def transcript(request: httpx.Request, text: str = "Ich habe eine Rechnung von 1000 Franken, meine Franchise ist 300.",
               locale: str = "gsw-BS") -> dict[str, Any] | httpx.Response:
    """Speech-in's 200 body; like the real service, 400 for a body that is not audio."""
    if not request.content.startswith((b"RIFF", b"\x1aE\xdf\xa3", b"\x00\x00\x00")):  # wav, webm, mp4
        return httpx.Response(400, json={"error": "could not decode audio: InvalidDataError"})
    dialect = request.url.params.get("dialect") or locale
    return {"trace_id": request.url.params.get("trace_id"), "text": text, "language": "de", "locale": dialect,
            "dialect": {"locale": dialect, "label": "Basel", "id": "Basel-gsw-BS", "confidence": 0.91,
                        "source": "picker" if request.url.params.get("dialect") else "classifier",
                        "use_for_voice": True,
                        "confirm": not request.url.params.get("dialect"),
                        "classifier": None if request.url.params.get("dialect") else
                        {"locale": dialect, "confidence": 0.91, "region_validated": True}},
            "stt": {"model": "openai/whisper-large-v3", "confidence": 0.82, "language_confidence": 0.97,
                    "duration_s": 3.1},
            "needs_confirmation": False,
            "words": [{"word": w, "p": 0.9, "start": 0.0, "end": 0.1, "flag": None} for w in text.split()],
            "read_back": {"facts": ["Rechnung 1000 Franken", "Franchise 300"], "uncertain": False}}


AUDIO_CHUNKS = [b"ID3\x04" + bytes(60), bytes(range(64)), bytes(64)]  # what the fake tts-api streams


def speech_headers(body: dict[str, Any]) -> dict[str, str]:
    spoken = "de-CH" if body.get("safe_mode") and body["locale"].startswith("gsw") else body["locale"]
    return {"X-TTS-Provider": "elevenlabs", "X-TTS-Voice": "el-lea-ch", "X-TTS-Locale-Requested": body["locale"],
            "X-TTS-Locale-Spoken": spoken, "X-Request-ID": "tts-req-1"}


def timed_speech(body: dict[str, Any]) -> dict[str, Any]:
    return {"audio_b64": "AAABAA==", "encoding": "pcm_s16le", "sample_rate": 22050, "duration_ms": 900,
            "words": ["Si", "zahle", "370", "Franke."], "wtimes": [0, 200, 450, 700],
            "wdurations": [180, 230, 230, 200], "wchars": [[0, 90], [200], [450], [700]]}


class FakeChain:
    """Every service. `calls` records (service, method, path, body) in order (body: JSON, or None for audio)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, dict[str, Any] | None]] = []
        self.down: set[str] = set()
        self.privacy: Responder = masked
        self.guardrails: Responder = guard_pass
        self.answer: Responder = answer_result
        self.answer_dialect: Responder = dialect_result  # answer-engine POST /v1/dialect
        self.visual: Responder = visual_result  # extra_generation POST /v1/visual
        self.speech_in: Callable[[httpx.Request], dict[str, Any] | httpx.Response] = transcript
        self.tts_chunks: list[bytes] = list(AUDIO_CHUNKS)
        self.tts_timed: Responder = timed_speech
        self.tts_fail_after: int | None = None  # break the audio stream after this many chunks
        self.tts_audio: Callable[[dict[str, Any]], list[bytes]] | None = None  # audio per request (round trips)
        self.audio_received: list[bytes] = []  # what Speech-in got (the relayed recordings)
        self.sessions: set[str] = set()
        self.documents = FakeDocuments({})  # knowledge-api documents, for the Retrieval layer of an eval run
        self.health: dict[str, Callable[[], httpx.Response]] = {
            "privacy": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True}),
            "guardrails": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True}),
            "answer": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True,
                                                        "knowledge": {"status": "ok"}, "memory": "memory"}),
            "speech_in": lambda: httpx.Response(200, json={"status": "ok", "model": "openai/whisper-large-v3",
                                                           "stt_backend": "scribe", "dialect_classifier": True}),
            "tts": lambda: httpx.Response(200, json={"status": "ok", "version": "0.1.0",
                                                     "providers": {"elevenlabs": True, "piper": False}}),
            "sign": lambda: httpx.Response(200, json={"status": "ok", "locale": "sgg-CH", "composer": "apertus"}),
            "visual": lambda: httpx.Response(200, json={"status": "ok", "llm_configured": True,
                                                        "model": "apertus-v1-5-8b",
                                                        "review": {"by": "apertus", "model": "apertus-v1-5-70b"}}),
        }

    def handler(self, service: str) -> Callable[[httpx.Request], httpx.Response]:
        def handle(request: httpx.Request) -> httpx.Response:
            if service == "speech_in" and request.method == "POST":
                request.read()
                self.calls.append((service, request.method, request.url.path, None))
                if service in self.down:
                    raise httpx.ConnectError("connection refused", request=request)
                self.audio_received.append(request.content)
                out = self.speech_in(request)
                return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out)
            body = json.loads(request.content) if request.content else None
            self.calls.append((service, request.method, request.url.path, body))
            if service in self.down:
                raise httpx.ConnectError("connection refused", request=request)
            if request.url.path in ("/health", "/healthz"):
                return self.health[service]()
            if service == "tts":
                return self.tts_response(request.url.path, body or {})
            if service == "sign":
                return self.sign_response(request.url.path, body)
            if service == "answer" and request.method == "DELETE":
                sid = request.url.path.rsplit("/", 1)[-1]
                if sid in self.sessions:
                    self.sessions.discard(sid)
                    return httpx.Response(204)
                return httpx.Response(404, json={"detail": "unknown or expired session"})
            responder = self.answer_dialect if (service, request.url.path) == ("answer", "/v1/dialect") else \
                getattr(self, service)
            if service == "answer" and body and body.get("session_id"):
                self.sessions.add(body["session_id"])
            out = responder(body or {})
            return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out)

        return handle

    def tts_response(self, path: str, body: dict[str, Any]) -> httpx.Response:
        if path == "/v1/speech/timed":
            out = self.tts_timed(body)
            return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out,
                                                                                headers=speech_headers(body))
        chunks = self.tts_audio(body) if self.tts_audio else self.tts_chunks
        fail_after = self.tts_fail_after

        class Audio(httpx.AsyncByteStream):
            async def __aiter__(self):
                for i, chunk in enumerate(chunks):
                    if fail_after is not None and i == fail_after:
                        raise httpx.ReadError("tts-api went away")
                    yield chunk

        media = "audio/wav" if body.get("format") == "wav" else "audio/mpeg"
        return httpx.Response(200, stream=Audio(), headers={**speech_headers(body), "Content-Type": media})

    @staticmethod
    def sign_response(path: str, body: dict[str, Any] | None) -> httpx.Response:
        if path == "/v1/sign-in":
            if not (body or {}).get("frames"):
                return httpx.Response(422, json={"detail": "frames: at least 8 frames"})
            return httpx.Response(200, json={"text": "Was kostet die Franchise?", "glosses": ["FRANCHISE", "KOSTEN"]})
        if path == "/v1/compose":
            return httpx.Response(200, json={"text": " ".join((body or {}).get("glosses", [])).title()})
        if path == "/v1/vocabulary":
            return httpx.Response(200, json={"glosses": ["FRANCHISE", "KOSTEN"]})
        return httpx.Response(404, json={"detail": "Not Found"})

    def transports(self) -> dict[str, httpx.AsyncBaseTransport]:
        out: dict[str, httpx.AsyncBaseTransport] = {name: httpx.MockTransport(self.handler(name))
                                                    for name in SERVICES}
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
