"""ApertusClient: the one object a module needs to talk to Apertus.

    from apertus_client import ApertusClient, user

    client = ApertusClient(system="Du bist ein Assistent der CSS. Antworte kurz.")

    client.ask("Was ist die Franchise?")                         # -> str
    client.complete([user("...")]).content                       # -> ChatResponse (text, tool calls, usage...)
    client.chat_json([user("... answer in JSON ...")])           # -> dict / list
    for piece in client.stream([user("...")]): print(piece, end="")
    client.run_tools([user("...")], tools=[split_bill]).content  # the model calls your Python functions
    chat = client.conversation(); chat.ask("..."); chat.ask("und wenn ...?")   # follow-ups with history
    client.list_models()                                         # the models this key may use
    client.last_meta.budget_remaining_chf                        # what the gateway said about the last request

System prompt: give one to the client (default for every call), to a single call (`system=`), or put a
system message first in `messages`. The most specific wins: call > messages > client.
"""

import logging
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from .conversation import Conversation
from .errors import ApertusError, ToolLoopError
from .messages import ChatResponse, GatewayMeta, Message, ModelInfo, ToolCall, Usage
from .messages import system as system_message
from .parsing import extract_json
from .settings import ApertusSettings
from .tools import Tool, Toolbox
from .transport import Transport

log = logging.getLogger("apertus_client")

ToolsArg = Iterable[Tool | Callable[..., Any]] | Toolbox | None


@dataclass
class ToolRun:
    """The result of run_tools(): the final answer, and everything that happened on the way."""

    response: ChatResponse  # the model's final answer (no more tool calls)
    messages: list[Message] = field(default_factory=list)  # new messages: tool calls, tool results, final answer
    tool_calls: list[ToolCall] = field(default_factory=list)  # every call the model made, in order
    usage: Usage = field(default_factory=Usage)  # summed over all rounds

    @property
    def content(self) -> str:
        return self.response.content


class ApertusClient:
    def __init__(
        self,
        settings: ApertusSettings | None = None,
        *,
        model: str | None = None,
        system: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 800,
        http: httpx.Client | None = None,
    ):
        """
        settings:    leave out to read LLM_NAME / LLM_BASE_URL / LLM_API_KEY from the environment or .env.
        model:       this client's model, e.g. MODEL_70B (default: LLM_NAME, else apertus-v1-5-8b).
        system:      default system prompt, used when a call gives none.
        temperature: default 0 = the same answer every time (extraction, classification). Raise it (0.3-0.7)
                     for more natural, varied wording.
        max_tokens:  default length limit of an answer.
        http:        an httpx.Client to use instead of a new one (tests pass a fake here).
        """
        self.settings = settings or ApertusSettings.from_env()
        self.model = model or self.settings.model
        self.system = system
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._transport = Transport(self.settings, http)
        # The gateway's headers of the last answer: request id, rate limit, budget. Also on ChatResponse.meta.
        self.last_meta = GatewayMeta()

    @property
    def configured(self) -> bool:
        return self.settings.configured

    def close(self) -> None:
        """Close the HTTP connections. Or use the client in a `with` block."""
        self._transport.close()

    def __enter__(self) -> "ApertusClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---------- the gateway ----------

    def list_models(self) -> list[ModelInfo]:
        """The models this key may use, with their context length and capabilities (GET /models)."""
        data, self.last_meta = self._transport.get("/models")
        return [ModelInfo.from_api(m) for m in data.get("data") or []]

    # ---------- one request ----------

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: ToolsArg = None,
        tool_choice: str | dict[str, Any] | None = None,
        json_mode: bool = False,
        session: str | None = None,
        **extra: Any,
    ) -> ChatResponse:
        """Send the messages, return the full answer.

        tools:       functions the model may call. complete() does NOT run them: it returns the calls in
                     response.tool_calls. Use run_tools() to have them run automatically.
        tool_choice: "auto" (default when tools are given), "none", "required", or
                     {"type": "function", "function": {"name": "..."}} to force one tool.
        json_mode:   ask the gateway for a JSON answer (still say "answer in JSON" in the prompt).
        session:     an id that groups requests of one conversation in the gateway's logs (X-Keera-Session).
                     A Conversation sets its own.
        extra:       passed to the gateway as is (e.g. top_p, stop, seed).
        """
        payload = self._payload(messages, system, model, temperature, max_tokens, tools, tool_choice, json_mode, extra)
        data, self.last_meta = self._transport.post("/chat/completions", payload, session)
        response = ChatResponse.from_api(data, self.last_meta)
        log.debug("model=%s finish=%s tokens=%d request=%s", response.model, response.finish_reason,
                  response.usage.total_tokens, response.meta.request_id)
        if response.truncated:
            log.warning("answer cut off at max_tokens=%s: raise max_tokens or ask for a shorter answer",
                        payload["max_tokens"])
        return response

    def chat(self, messages: list[Message], **kwargs: Any) -> str:
        """Like complete(), but only the text of the answer."""
        return self.complete(messages, **kwargs).content

    def ask(self, prompt: str, *, system: str | None = None, **kwargs: Any) -> str:
        """One question, one answer (no history). For follow-up questions use conversation()."""
        return self.chat([{"role": "user", "content": prompt}], system=system, **kwargs)

    def chat_json(self, messages: list[Message], *, json_mode: bool = True, **kwargs: Any) -> Any:
        """The answer parsed as JSON (dict or list). Say in the prompt which keys you expect.

        Raises ResponseError if the model did not answer with valid JSON.
        """
        return extract_json(self.chat(messages, json_mode=json_mode, **kwargs))

    def stream(self, messages: list[Message], **kwargs: Any) -> Iterator[str]:
        """Yield the answer piece by piece as it is generated: the first words arrive after ~0.1 s, so the
        UI or the text-to-speech can start before the whole answer is ready. Same options as complete(),
        except tools. client.last_meta is set once the first piece arrives."""
        if kwargs.get("tools"):
            raise ApertusError("stream() does not support tools: use run_tools() or complete()")
        session = kwargs.pop("session", None)
        payload = self._payload(
            messages, kwargs.pop("system", None), kwargs.pop("model", None), kwargs.pop("temperature", None),
            kwargs.pop("max_tokens", None), None, None, kwargs.pop("json_mode", False), kwargs,
        )
        for event in self._transport.stream("/chat/completions", payload, session, self._set_meta):
            for choice in event.get("choices") or []:
                piece = (choice.get("delta") or {}).get("content")
                if piece:
                    yield piece

    # ---------- the model uses your tools ----------

    def run_tools(self, messages: list[Message], tools: ToolsArg, *, max_steps: int = 5, **kwargs: Any) -> ToolRun:
        """Let the model call your tools until it gives a final answer.

        Each round: the model answers; if it asks for tools, they run (errors go back to the model as
        {"error": ...}, nothing crashes) and the results are sent back. At most `max_steps` rounds, then
        ToolLoopError. `messages` is not changed: the new messages are in the result.
        """
        toolbox = tools if isinstance(tools, Toolbox) else Toolbox(tools or [])
        run = ToolRun(response=ChatResponse(content=""))
        history = list(messages)

        for _ in range(max_steps):
            response = self.complete(history + run.messages, tools=toolbox, **kwargs)
            run.usage = run.usage + response.usage
            run.messages.append(response.to_message())
            if not response.tool_calls:
                run.response = response
                return run
            for call in response.tool_calls:
                run.tool_calls.append(call)
                run.messages.append(toolbox.run(call))
            kwargs.pop("tool_choice", None)  # a forced tool applies to the first round only

        raise ToolLoopError(f"no final answer after {max_steps} tool rounds")

    # ---------- follow-up questions ----------

    def conversation(self, *, system: str | None = None, tools: ToolsArg = None, max_turns: int | None = 20,
                     **defaults: Any) -> Conversation:
        """A conversation that keeps its history, so follow-up questions have their context.

        system:    the conversation's system prompt (default: the client's).
        tools:     tools the model may use in every turn.
        max_turns: keep only the last N question/answer turns, so long chats do not overflow the context.
        defaults:  options for every turn, e.g. temperature=0.5, model=MODEL_70B.
        """
        return Conversation(self, system=system or self.system, tools=tools, max_turns=max_turns, **defaults)

    # ---------- building the request ----------

    def _set_meta(self, meta: GatewayMeta) -> None:
        self.last_meta = meta

    def _payload(
        self, messages: list[Message], system: str | None, model: str | None, temperature: float | None,
        max_tokens: int | None, tools: ToolsArg, tool_choice: Any, json_mode: bool, extra: dict[str, Any],
    ) -> dict[str, Any]:
        model = model or self.model
        payload: dict[str, Any] = {
            "model": model,
            "messages": self._with_system(messages, system),
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        toolbox = tools if isinstance(tools, Toolbox) else Toolbox(tools or [])
        if toolbox:
            if model.endswith("-thinking"):
                raise ApertusError(f"{model} does not support tool calls: use apertus-v1-5-8b or apertus-v1-5-70b")
            payload["tools"] = toolbox.schemas()
            payload["tool_choice"] = tool_choice or "auto"
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        payload.update(extra)
        return payload

    def _with_system(self, messages: list[Message], system: str | None) -> list[Message]:
        """Put the right system prompt first: the call's, else the one in `messages`, else the client's."""
        if not messages:
            raise ApertusError("no messages to send")
        has_system = messages[0].get("role") == "system"
        if system:
            return [system_message(system), *(messages[1:] if has_system else messages)]
        if not has_system and self.system:
            return [system_message(self.system), *messages]
        return list(messages)
