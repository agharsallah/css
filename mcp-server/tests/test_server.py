"""The MCP server end to end, in process: a real MCP client (protocol 2026-07-28) against a fake orchestrator."""

from __future__ import annotations

import json

import anyio
import httpx
from mcp import Client
from mcp.types import Implementation

from css_mcp.orchestrator import Orchestrator
from css_mcp.server import build_server

RESULT = {
    "display_text": "Die Franchise ist der Betrag, den Sie selbst zahlen [1].",
    "speech_text": "Die Franchise ist der Betrag, den Sie selbst zahlen.",
    "citations": [{"n": 1, "title": "Franchise", "url": "https://www.bag.admin.ch/x", "publisher": "BAG"}],
    "behaviour": "answer", "label": "PASS", "next_step": {"type": "none", "label": ""},
    "follow_up_question": None, "uncertainty": None, "language": "de", "locale": "de-CH",
    "speech_locale_used": "de-CH", "fallback": False, "trace_id": "t-1", "session_id": "s-1",
    "guard": {"verdict": "PASS", "emergency_number": None}, "pii_found": True,
    "timings_ms": {"privacy": 5, "guardrails": 9, "answer": 800, "total": 820},
    "style": {}, "failures": [],
}


def sse(*events: tuple[str, dict]) -> bytes:
    return "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events).encode()


class Fake:
    def __init__(self, turn_status: int = 200):
        self.requests: list[httpx.Request] = []
        self.turn_status = turn_status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/v1/turn":
            if self.turn_status != 200:
                return httpx.Response(self.turn_status, json={"error": {"kind": "internal"}})
            body = sse(("stage", {"stage": "privacy"}), ("stage", {"stage": "guard"}),
                       ("stage", {"stage": "answer"}), ("result", RESULT))
            return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})
        if path == "/v1/config":
            return httpx.Response(200, json={"default_locale": "de-CH", "features": {"answer": True},
                                             "locales": [{"code": "de-CH", "kind": "spoken"},
                                                         {"code": "sgg-CH", "kind": "sign"}]})
        if path == "/v1/traces/t-1":
            return httpx.Response(200, json={"trace_id": "t-1"})
        if path.startswith("/v1/traces/"):
            return httpx.Response(404, json={"detail": "unknown"})
        return httpx.Response(404)


def server_with(fake: Fake):
    return build_server(Orchestrator("http://orch", transport=httpx.MockTransport(fake)))


def run(coro):
    return anyio.run(coro)


def test_ask_runs_one_turn_and_returns_structured_answer():
    fake = Fake()

    async def go():
        async with Client(server_with(fake)) as client:
            return await client.call_tool("ask_css", {"question": "Was ist die Franchise?", "locale": "Bern",
                                                      "session_id": "s-1"})

    result = run(go)
    assert not result.is_error
    out = result.structured_content
    assert out["answer"].startswith("Die Franchise")
    assert out["sources"][0]["url"] == "https://www.bag.admin.ch/x"
    assert out["guard_verdict"] == "PASS" and out["personal_data_masked"] is True
    assert out["next_step"] is None and out["session_id"] == "s-1" and out["trace_id"] == "t-1"
    sent = json.loads(fake.requests[0].content)
    assert sent == {"text": "Was ist die Franchise?", "input_mode": "text", "locale": "Bern", "session_id": "s-1",
                    "client": "mcp:mcp/0.1.0", "visual": "off"}
    assert fake.requests[0].headers["accept"] == "text/event-stream"


def test_unreachable_orchestrator_is_a_tool_error_the_model_can_read():
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    async def go():
        server = build_server(Orchestrator("http://orch", transport=httpx.MockTransport(down)))
        async with Client(server) as client:
            return await client.call_tool("ask_css", {"question": "Hallo"})

    result = run(go)
    assert result.is_error
    assert "unreachable" in result.content[0].text


def test_orchestrator_500_is_a_tool_error():
    async def go():
        async with Client(server_with(Fake(turn_status=500))) as client:
            return await client.call_tool("ask_css", {"question": "Hallo"})

    result = run(go)
    assert result.is_error and "http_error" in result.content[0].text


def test_list_locales_hides_sign_languages():
    async def go():
        async with Client(server_with(Fake())) as client:
            return await client.call_tool("list_locales", {})

    out = run(go).structured_content
    assert out["default_locale"] == "de-CH"
    assert [loc["code"] for loc in out["locales"]] == ["de-CH"]


def test_unknown_trace_is_not_found():
    async def go():
        async with Client(server_with(Fake())) as client:
            ok = await client.call_tool("get_trace", {"trace_id": "t-1"})
            missing = await client.call_tool("get_trace", {"trace_id": "nope"})
            return ok, missing

    ok, missing = run(go)
    assert not ok.is_error and missing.is_error and "not_found" in missing.content[0].text


def test_tools_are_listed_with_schemas():
    async def go():
        async with Client(server_with(Fake())) as client:
            return await client.list_tools(), client.protocol_version

    tools, version = run(go)
    names = [t.name for t in tools.tools]
    assert {"ask_css", "list_locales", "get_trace", "check_health", "forget_conversation"} <= set(names)
    ask = next(t for t in tools.tools if t.name == "ask_css")
    assert ask.input_schema["required"] == ["question"]
    assert "guard_verdict" in ask.output_schema["properties"]
    assert version == "2026-07-28"


def test_a_new_conversation_gets_an_mcp_session_and_the_client_is_named(caplog):
    fake = Fake()

    async def go():
        info = Implementation(name="claude-code", version="2.1.0")
        async with Client(server_with(fake), client_info=info) as client:
            return await client.call_tool("ask_css", {"question": "Meine AHV-Nummer ist 756.1234.5678.97"})

    with caplog.at_level("INFO", logger="css_mcp.audit"):
        assert not run(go).is_error
    sent = json.loads(fake.requests[0].content)
    assert sent["session_id"].startswith("mcp-") and sent["client"] == "mcp:claude-code/2.1.0"
    line = next(r.getMessage() for r in caplog.records if r.name == "css_mcp.audit")
    assert "tool=ask_css client=mcp:claude-code/2.1.0 outcome=ok" in line
    assert "trace=t-1" in line and "verdict=PASS" in line and "sources=1" in line
    assert "756" not in line and "AHV" not in line  # the question never reaches the log


def test_failed_tool_calls_are_audited_too(caplog):
    async def go():
        async with Client(server_with(Fake())) as client:
            return await client.call_tool("get_trace", {"trace_id": "nope"})

    with caplog.at_level("INFO", logger="css_mcp.audit"):
        assert run(go).is_error
    assert any("tool=get_trace" in r.getMessage() and "outcome=error:not_found" in r.getMessage()
               and "trace=nope" in r.getMessage() for r in caplog.records)
