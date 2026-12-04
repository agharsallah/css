"""Conversation: a chat that remembers, so follow-up questions have their context.

    chat = client.conversation(system="Du erklärst Krankenversicherung einfach. Antworte auf Deutsch.")
    chat.ask("Ich habe eine Rechnung über 1000 Franken, meine Franchise ist 300.")
    chat.ask("Und wenn die Franchise 500 wäre?")       # the model still knows the 1000 Franken
    chat.messages                                       # the history, ready to log or save as JSON

If a request fails, the question is taken back out of the history, so the same question can simply be asked
again. Long conversations keep only the last `max_turns` turns (the system prompt always stays).
"""

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from .messages import ChatResponse, Message, Usage, user
from .tools import Toolbox

if TYPE_CHECKING:
    from .client import ApertusClient, ToolsArg


class Conversation:
    def __init__(
        self,
        client: "ApertusClient",
        *,
        system: str | None = None,
        tools: "ToolsArg" = None,
        max_turns: int | None = 20,
        **defaults: Any,
    ):
        self.client = client
        self.system = system  # can be changed between turns
        self.toolbox = tools if isinstance(tools, Toolbox) else Toolbox(tools or [])
        self.max_turns = max_turns
        self.defaults = defaults  # options for every turn (temperature, model, max_tokens...)
        self.usage = Usage()  # tokens used by the whole conversation
        self._history: list[Message] = []  # without the system prompt: it is added to each request

    # ---------- asking ----------

    def send(self, text: str, **options: Any) -> ChatResponse:
        """Add `text` as the user's next message, get the answer, and keep both in the history."""
        self._history.append(user(text))
        try:
            if self.toolbox:
                run = self.client.run_tools(self._request(), self.toolbox, **self._options(options))
                new_messages, response, usage = run.messages, run.response, run.usage
            else:
                response = self.client.complete(self._request(), **self._options(options))
                new_messages, usage = [response.to_message()], response.usage
        except Exception:
            self._history.pop()  # take the question back: the history stays consistent, ask again later
            raise
        self._history.extend(new_messages)
        self.usage = self.usage + usage
        self._trim()
        return response

    def ask(self, text: str, **options: Any) -> str:
        """Like send(), but only the text of the answer."""
        return self.send(text, **options).content

    def stream(self, text: str, **options: Any) -> Iterator[str]:
        """Like ask(), but yields the answer piece by piece. It enters the history once it is complete."""
        if self.toolbox:
            raise ValueError("stream() is not available in a conversation with tools: use send()")
        self._history.append(user(text))
        pieces: list[str] = []
        try:
            for piece in self.client.stream(self._request(), **self._options(options)):
                pieces.append(piece)
                yield piece
        except BaseException:  # also when the caller stops reading early
            self._history.pop()
            raise
        self._history.append({"role": "assistant", "content": "".join(pieces)})
        self._trim()

    # ---------- the history ----------

    @property
    def messages(self) -> list[Message]:
        """The full conversation as sent to the model: system prompt first, then every turn (a copy)."""
        return self._request()

    @property
    def last_answer(self) -> str | None:
        for message in reversed(self._history):
            if message["role"] == "assistant" and message.get("content"):
                return message["content"]
        return None

    def add(self, message: Message) -> None:
        """Add a message by hand, e.g. context from another module, or earlier turns restored from storage."""
        self._history.append(dict(message))

    def reset(self) -> None:
        """Forget every turn (the system prompt stays)."""
        self._history.clear()
        self.usage = Usage()

    # ---------- helpers ----------

    def _request(self) -> list[Message]:
        prefix = [{"role": "system", "content": self.system}] if self.system else []
        return prefix + [dict(m) for m in self._history]

    def _options(self, options: dict[str, Any]) -> dict[str, Any]:
        # The system prompt is already in the messages: do not let the client add its default one again.
        return {**self.defaults, **options, "system": None}

    def _trim(self) -> None:
        """Keep the last `max_turns` turns. A turn starts at a user message, so tool calls are never split
        from their results."""
        if not self.max_turns:
            return
        starts = [i for i, m in enumerate(self._history) if m["role"] == "user"]
        if len(starts) > self.max_turns:
            del self._history[: starts[-self.max_turns]]
