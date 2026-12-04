"""The data that goes to and comes back from Apertus.

Messages use the OpenAI chat format, as plain dicts, so they can be logged, saved or sent anywhere as JSON.
The helpers below build them without typos:

    [system("Du bist ..."), user("Was ist die Franchise?")]

What comes back is a ChatResponse: the text, plus the tool calls, the reasoning (thinking models), usage, and
`meta`: what the gateway said about the request in its headers (request id, rate limit, budget).
"""

import json
from dataclasses import dataclass, field
from typing import Any

Message = dict[str, Any]  # {"role": "system" | "user" | "assistant" | "tool", "content": ..., ...}


# ---------- building messages ----------


def system(content: str) -> Message:
    """Instructions for the model: who it is, how to answer. Goes first."""
    return {"role": "system", "content": content}


def user(content: str) -> Message:
    """What the customer (or your module) says."""
    return {"role": "user", "content": content}


def assistant(content: str | None, tool_calls: list["ToolCall"] | None = None) -> Message:
    """What the model said earlier: needed in the history so a follow-up question has its context."""
    if not tool_calls:
        return {"role": "assistant", "content": content or ""}
    # With tool calls the text may be empty: the gateway expects null then.
    return {"role": "assistant", "content": content or None, "tool_calls": [call.to_dict() for call in tool_calls]}


def tool_result(call_id: str, result: Any) -> Message:
    """The answer of one tool call, sent back so the model can use it. Non-strings are sent as JSON."""
    content = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
    return {"role": "tool", "tool_call_id": call_id, "content": content}


# ---------- reading the answer ----------


@dataclass(frozen=True)
class ToolCall:
    """The model asks to run a tool: `name` with `arguments`."""

    id: str
    name: str
    arguments: dict[str, Any]  # parsed; {} if the model sent invalid JSON (see `arguments_error`)
    raw_arguments: str = ""  # exactly what the model sent
    arguments_error: str | None = None  # why `raw_arguments` could not be parsed, if it could not

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToolCall":
        function = data.get("function") or {}
        call_id, name = data.get("id", ""), function.get("name", "")
        raw = function.get("arguments") or "{}"
        if isinstance(raw, dict):  # some servers send an object instead of a JSON string
            return cls(id=call_id, name=name, arguments=raw, raw_arguments=json.dumps(raw))
        try:
            arguments, error = json.loads(raw), None
            if not isinstance(arguments, dict):
                arguments, error = {}, "arguments are not a JSON object"
        except json.JSONDecodeError as exc:
            arguments, error = {}, f"arguments are not valid JSON ({exc.msg})"
        return cls(id=call_id, name=name, arguments=arguments, raw_arguments=raw, arguments_error=error)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "type": "function", "function": {"name": self.name, "arguments": self.raw_arguments}}


@dataclass(frozen=True)
class Usage:
    """Tokens used by one request. Useful to watch cost and prompt size."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Usage":
        data = data or {}
        return cls(data.get("prompt_tokens") or 0, data.get("completion_tokens") or 0, data.get("total_tokens") or 0)

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.prompt_tokens + other.prompt_tokens,
            self.completion_tokens + other.completion_tokens,
            self.total_tokens + other.total_tokens,
        )


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


@dataclass(frozen=True)
class GatewayMeta:
    """What the Keera gateway reports in the response headers. Fields are None when the header is absent."""

    request_id: str | None = None  # X-Request-Id: quote it when asking the gateway's admins about a request
    model: str | None = None  # X-Keera-Model: the model that really answered (a router may pick another)
    requests_limit: float | None = None  # X-RateLimit-Limit-Requests: the tightest limit, requests per minute
    requests_remaining: float | None = None  # X-RateLimit-Remaining-Requests: left this minute
    budget_limit_chf: float | None = None  # X-Keera-Budget-Limit
    budget_remaining_chf: float | None = None  # X-Keera-Budget-Remaining
    budget_reset: str | None = None  # X-Keera-Budget-Reset: when the budget starts again
    budget_scope: str | None = None  # X-Keera-Budget-Scope: "org", "project" or "key"

    @classmethod
    def from_headers(cls, headers: Any) -> "GatewayMeta":
        get = headers.get
        return cls(
            request_id=get("x-request-id"),
            model=get("x-keera-model"),
            requests_limit=_number(get("x-ratelimit-limit-requests")),
            requests_remaining=_number(get("x-ratelimit-remaining-requests")),
            budget_limit_chf=_number(get("x-keera-budget-limit")),
            budget_remaining_chf=_number(get("x-keera-budget-remaining")),
            budget_reset=get("x-keera-budget-reset"),
            budget_scope=get("x-keera-budget-scope"),
        )


@dataclass(frozen=True)
class ModelInfo:
    """One model the key may use, from client.list_models()."""

    id: str  # the name to pass as `model`
    name: str = ""  # display name
    description: str = ""
    max_context_tokens: int | None = None
    capabilities: tuple[str, ...] = ()  # e.g. ("vision",)
    location: str | None = None  # where it runs, e.g. "ch"
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "ModelInfo":
        return cls(
            id=data.get("id", ""),
            name=data.get("display_name") or data.get("id", ""),
            description=data.get("description") or "",
            max_context_tokens=data.get("max_context_tokens"),
            capabilities=tuple(data.get("capabilities") or ()),
            location=data.get("location"),
            raw=data,
        )


@dataclass(frozen=True)
class ChatResponse:
    """One answer of the model."""

    content: str  # the text ("" when the model only calls tools)
    tool_calls: list[ToolCall] = field(default_factory=list)
    reasoning: str | None = None  # the thinking of the *-thinking models; None for the others
    finish_reason: str | None = None  # "stop", "length" (hit max_tokens), "tool_calls"
    model: str = ""
    usage: Usage = field(default_factory=Usage)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)  # the full gateway answer, for debugging
    meta: GatewayMeta = field(default_factory=GatewayMeta)  # request id, rate limit, budget

    @classmethod
    def from_api(cls, data: dict[str, Any], meta: GatewayMeta | None = None) -> "ChatResponse":
        from .errors import ResponseError

        try:
            choice = data["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ResponseError("unexpected answer format from the gateway") from exc
        return cls(
            content=message.get("content") or "",
            tool_calls=[ToolCall.from_dict(c) for c in message.get("tool_calls") or []],
            reasoning=message.get("reasoning") or message.get("reasoning_content"),
            finish_reason=choice.get("finish_reason"),
            model=data.get("model", ""),
            usage=Usage.from_dict(data.get("usage")),
            raw=data,
            meta=meta or GatewayMeta(),
        )

    @property
    def truncated(self) -> bool:
        """True when the answer was cut off by max_tokens: raise max_tokens or ask for a shorter answer."""
        return self.finish_reason == "length"

    def to_message(self) -> Message:
        """This answer as an assistant message, to append to the history."""
        return assistant(self.content, self.tool_calls)
