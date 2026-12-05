"""The MCP server: tools over the orchestrator, so one `ask_css` call runs the whole chain
(privacy-filter -> guardrails -> answer-engine with knowledge-api) and returns its grounded, reviewed answer.

Protocol 2026-07-28 has no protocol sessions: a conversation is the `session_id` the caller passes back."""

from __future__ import annotations

import contextlib
import logging
import re
import time
import uuid
from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from css_mcp import citations
from css_mcp.orchestrator import Orchestrator, OrchestratorError

ID = r"^[A-Za-z0-9._:\-]{1,128}$"  # the orchestrator's session_id / trace_id pattern
SESSION_PREFIX = "mcp-"  # devdash files these conversations under source `mcp`
audit_log = logging.getLogger("css_mcp.audit")  # one line per tool call: ids and outcome, never the question
STAGES = {"privacy": (1, "removing personal data"), "guard": (2, "checking the request (guardrails)"),
          "answer": (3, "writing a grounded answer")}

INSTRUCTIONS = """\
Swiss health-insurance assistant (CSS voicebot). Use `ask_css` for any question about Swiss basic or supplementary
health insurance (franchise/deductible, premiums, KVG/LAMal, coverage, claims, the CSS app, insurance terms).
Each call runs the full voicebot workflow: personal data is masked, guardrails check the request, and the answer is
written from the official BAG and css.ch corpus with sources.
- Show `answer_markdown` as it is: the answer with each [n] linked to its source and the source list below it.
  Do not add facts, figures or advice that are not in it, do not drop or renumber its [n] markers, and do not invent
  or rewrite links: every link comes from the collected BAG / css.ch pages. If you rephrase or translate, keep each
  [n] on the sentence it supports and keep the source list.
- `grounded: false` means the answer has no usable source: say so instead of presenting it as sourced.
- If `guard_verdict` is not PASS (e.g. an emergency, a handover or an off-topic request), give the reviewed response
  as it is and do not answer the question from your own knowledge. If `emergency_number` is set, show it first.
- Pass the returned `session_id` back on follow-up questions so the conversation keeps its memory.
- Ask in the user's language; `locale` accepts any spelling (de-CH, fr-CH, it-CH, en, gsw-BE, "Bern", ...).
"""


class Source(BaseModel):
    n: int = Field(description="the [n] marker in the answer (numbered 1..k in reading order)")
    title: str = Field(description="the page title")
    url: str = Field(description="the page, as collected in the corpus")
    link: str = Field(description="url, deep-linked to the cited section (text fragment) when there is one")
    publisher: str = Field("", description="BAG, CSS, ...")
    section: str = Field("", description="heading path of the cited passage in the page")
    content_id: str = Field("", description="corpus document id (knowledge-api /v1/documents/{content_id})")
    kind: str = Field("corpus", description="corpus: a collected BAG / css.ch page; fact_sheet: the team's reviewed "
                                            "fact sheet, used when the corpus search was unavailable")


class Answer(BaseModel):
    """One voicebot turn, as the client model should use it."""

    answer: str = Field(description="the grounded answer (markdown) with [n] source markers")
    answer_markdown: str = Field(description="ready to show: the answer with each [n] linked to its source, then "
                                             "the numbered source list")
    sources: list[Source] = Field(default_factory=list)
    grounded: bool = Field(description="true: a PASS answer whose every [n] resolves to a collected source; false: "
                                       "no usable source (not to be presented as sourced). Reviewed safe responses "
                                       "(guard_verdict not PASS) and fallbacks are not grounded answers")
    citation_issues: list[str] = Field(default_factory=list, description="citation problems found (normally none)")
    follow_up_question: str | None = Field(None, description="a question the bot asks back, if any")
    next_step: str | None = Field(None, description="a suggested next action (e.g. call, open the app), if any")
    uncertainty: str | None = Field(None, description="what the answer is unsure about, if anything")
    guard_verdict: str = Field(description="PASS, or why the question got a reviewed safe response instead")
    emergency_number: str | None = None
    fallback: bool = Field(description="true: a step failed and this is a reviewed fallback message")
    failures: list[str] = Field(default_factory=list, description="'step:kind' of each failed step")
    personal_data_masked: bool = Field(description="privacy-filter found and masked personal data")
    language: str
    locale: str
    session_id: str = Field(description="pass it back on the next question of this conversation")
    trace_id: str = Field(description="for get_trace: the audit trail of this turn")
    timings_ms: dict[str, int] = Field(default_factory=dict)


def to_answer(result: dict[str, Any]) -> Answer:
    next_step = result.get("next_step") or {}
    guard = result.get("guard") or {}
    cited = citations.build(result.get("display_text", ""), result.get("citations") or [])
    verdict = guard.get("verdict", "UNKNOWN")
    grounded = (verdict == "PASS" and not result.get("fallback") and bool(cited.sources)
                and not any("points at no source" in i for i in cited.issues))
    return Answer(
        answer=cited.text,
        answer_markdown=cited.markdown,
        sources=[Source(n=c.n, title=c.title, url=c.url, link=c.link, publisher=c.publisher, section=c.section,
                        content_id=c.content_id, kind=c.kind) for c in cited.sources],
        grounded=grounded,
        citation_issues=cited.issues,
        follow_up_question=result.get("follow_up_question"),
        next_step=(next_step.get("label") or None) if next_step.get("type", "none") != "none" else None,
        uncertainty=result.get("uncertainty"),
        guard_verdict=verdict,
        emergency_number=guard.get("emergency_number"),
        fallback=bool(result.get("fallback")),
        failures=[f"{f.get('step')}:{f.get('kind')}" for f in result.get("failures") or []],
        personal_data_masked=bool(result.get("pii_found")),
        language=result.get("language", ""),
        locale=result.get("locale", ""),
        session_id=result.get("session_id", ""),
        trace_id=result.get("trace_id", ""),
        timings_ms=result.get("timings_ms") or {},
    )


def client_label(ctx: Context | None) -> str:
    """`mcp:<client name>/<version>` from the request (2026-07-28: `_meta` clientInfo on every request; older
    protocol versions: the initialize handshake). Kept to the orchestrator's `client` pattern."""
    info: Any = None
    with contextlib.suppress(Exception):
        rc = ctx.request_context if ctx is not None else None
        meta = dict(rc.meta or {}) if rc is not None else {}
        info = meta.get("io.modelcontextprotocol/clientInfo")
        if info is None and rc is not None:
            info = getattr(getattr(rc.session, "client_params", None), "client_info", None)
    if isinstance(info, dict):
        name, version = info.get("name"), info.get("version")
    else:
        name, version = getattr(info, "name", None), getattr(info, "version", None)
    label = f"mcp:{name or 'unknown'}" + (f"/{version}" if version else "")
    return re.sub(r"[^\w.:/@+\- ]", "_", label)[:120]


def audit(tool: str, ctx: Context | None, started: float, outcome: str, **fields: Any) -> None:
    parts = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, ""))
    audit_log.info("tool=%s client=%s outcome=%s ms=%d %s", tool, client_label(ctx), outcome,
                   (time.monotonic() - started) * 1000, parts)


def spoken_locales(config: dict[str, Any]) -> dict[str, Any]:
    return {"default_locale": config.get("default_locale"),
            "locales": [loc for loc in config.get("locales", []) if loc.get("kind") != "sign"],
            "features": config.get("features", {})}


def build_server(orchestrator: Orchestrator | None = None) -> MCPServer:
    orch = orchestrator or Orchestrator()
    mcp = MCPServer("css-voicebot", title="CSS voicebot", version="0.1.0", instructions=INSTRUCTIONS)

    async def call[T](tool: str, ctx: Context | None, coro: Any, **ids: Any) -> T:
        """Run one orchestrator call for a tool and write its audit line (also for a failure)."""
        started = time.monotonic()
        try:
            result = await coro
        except OrchestratorError as exc:
            audit(tool, ctx, started, f"error:{exc.code}", **ids)
            raise ToolError(f"{exc.code}: {exc}") from exc
        if tool != "ask_css":
            audit(tool, ctx, started, "ok", **ids)
        return result

    @mcp.tool(
        title="Ask the CSS voicebot",
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False,
                                    open_world_hint=True),
    )
    async def ask_css(
        question: Annotated[str, Field(min_length=1, max_length=4000,
                                       description="the user's question, in their words and language")],
        ctx: Context,
        locale: Annotated[str | None, Field(description="answer language/dialect, any spelling (de-CH, fr, "
                                                        "gsw-BE, Bern); default: the bot's default")] = None,
        session_id: Annotated[str | None, Field(pattern=ID, description="from the previous answer, to continue "
                                                                        "the conversation; omit for a new one")] = None,
    ) -> Answer:
        """Answer a Swiss health-insurance question with the full CSS voicebot workflow: personal data masked,
        guardrails, then an answer grounded in the collected BAG and css.ch pages, each claim marked [n] and linked
        to its source. Show `answer_markdown` as it is (linked markers + source list); a non-PASS guard_verdict means
        a reviewed safe response that must be given as it is."""

        async def on_stage(stage: str) -> None:
            step, message = STAGES.get(stage, (0, stage))
            with contextlib.suppress(Exception):  # progress is best effort (no token, closed stream)
                await ctx.report_progress(step, 3, message)

        started = time.monotonic()
        session = session_id or f"{SESSION_PREFIX}{uuid.uuid4().hex}"
        # visual off: an MCP client gets text, never the UI's chart card (the orchestrator then offers none)
        body: dict[str, Any] = {"text": question, "input_mode": "text", "session_id": session,
                                "client": client_label(ctx), "visual": "off"}
        if locale:
            body["locale"] = locale
        answer = to_answer(await call("ask_css", ctx, orch.turn(body, on_stage), session=session))
        audit("ask_css", ctx, started, "ok", session=answer.session_id, trace=answer.trace_id,
              verdict=answer.guard_verdict, sources=len(answer.sources), grounded=answer.grounded,
              fallback=answer.fallback, failures=",".join(answer.failures), locale=answer.locale)
        return answer

    @mcp.tool(title="Supported languages and dialects",
              annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def list_locales(ctx: Context) -> dict[str, Any]:
        """The locales `ask_css` accepts (code, label, language, kind) and the default one, plus which parts of the
        chain are up right now."""
        return spoken_locales(await call("list_locales", ctx, orch.get("/v1/config")))

    @mcp.tool(title="Audit trail of a turn", annotations=ToolAnnotations(read_only_hint=True))
    async def get_trace(trace_id: Annotated[str, Field(pattern=ID)], ctx: Context) -> dict[str, Any]:
        """The trace of one turn (steps, timings, verdict, sources; never the raw personal data)."""
        return await call("get_trace", ctx, orch.get(f"/v1/traces/{trace_id}"), trace=trace_id)

    @mcp.tool(title="Health of the voicebot services", annotations=ToolAnnotations(read_only_hint=True))
    async def check_health(ctx: Context) -> dict[str, Any]:
        """Status of every service behind the voicebot (ok | degraded | down, latency, circuit breaker)."""
        return await call("check_health", ctx, orch.get("/health"))

    @mcp.tool(title="Forget a conversation",
              annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True))
    async def forget_conversation(session_id: Annotated[str, Field(pattern=ID)], ctx: Context) -> str:
        """Delete a conversation's memory in the voicebot (when the user asks to forget it)."""
        await call("forget_conversation", ctx, orch.delete(f"/v1/sessions/{session_id}"), session=session_id)
        return f"conversation {session_id} forgotten"

    @mcp.resource("css://locales", name="locales", mime_type="application/json",
                  description="Locales the voicebot answers in (from the orchestrator's /v1/config)")
    async def locales_resource() -> dict[str, Any]:
        return spoken_locales(await call("resource:css://locales", None, orch.get("/v1/config")))

    @mcp.custom_route("/health", methods=["GET"], include_in_schema=False)
    async def health(_: Request) -> JSONResponse:
        """HTTP mode only: this process is up (`make up` waits for it). The chain's own health: `check_health`."""
        return JSONResponse({"status": "ok", "orchestrator": orch.base_url})

    @mcp.prompt(title="Insurance question")
    def insurance_question(question: str, locale: str = "de-CH") -> str:
        """Ask the CSS voicebot a health-insurance question and relay its grounded answer."""
        return (f"Use the ask_css tool with locale {locale!r} to answer this health-insurance question, then give "
                f"its answer faithfully with its sources:\n\n{question}")

    return mcp
