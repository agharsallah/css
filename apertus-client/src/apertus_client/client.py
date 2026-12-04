"""ApertusClient: one place to call Apertus, so no module writes its own HTTP code.

    from apertus_client import ApertusClient

    client = ApertusClient()                                   # settings from env / .env
    answer = client.ask("Erkläre die Franchise in einem Satz.")
    data = client.chat_json([{"role": "system", "content": "Answer in JSON."},
                             {"role": "user", "content": "..."}])

The gateway speaks the OpenAI chat-completions format, so `messages` is a list of {"role", "content"} dicts.
The client never logs the messages or the answers: they may contain customer text.
"""

import json
import logging
import re
import time
from typing import Any

import httpx

from .settings import ApertusSettings

log = logging.getLogger("apertus_client")

Message = dict[str, str]  # {"role": "system" | "user" | "assistant", "content": "..."}

_RETRY_STATUS = {429, 500, 502, 503, 504}  # worth another try: busy or temporarily down


class ApertusError(RuntimeError):
    """Apertus could not answer: not configured, wrong key, gateway down, or an unreadable answer."""


class ApertusClient:
    def __init__(
        self,
        settings: ApertusSettings | None = None,
        *,
        model: str | None = None,
        http: httpx.Client | None = None,
    ):
        """
        settings: leave out to read LLM_NAME / LLM_BASE_URL / LLM_API_KEY from the environment or .env.
        model:    overrides the model for this client only, e.g. MODEL_70B for one module.
        http:     an httpx.Client to use instead of a new one (tests pass a fake here).
        """
        self.settings = settings or ApertusSettings.from_env()
        self.model = model or self.settings.model
        self._http = http or httpx.Client(timeout=self.settings.timeout)

    @property
    def configured(self) -> bool:
        return self.settings.configured

    # ---------- the three ways to call it ----------

    def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 800,
        **extra: Any,
    ) -> str:
        """Send a conversation, return the text of the answer.

        temperature 0 (the default) gives the same answer every time, which is what you want for
        extraction and classification. `extra` goes into the request as is (e.g. tools, response_format).
        """
        payload = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **extra,
        }
        data = self._post("/chat/completions", payload)
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ApertusError("unexpected answer format from the gateway") from exc

    def ask(self, prompt: str, *, system: str | None = None, **kwargs: Any) -> str:
        """Shortcut for one question: optional system prompt + one user message."""
        messages: list[Message] = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages, **kwargs)

    def chat_json(self, messages: list[Message], **kwargs: Any) -> Any:
        """Like chat(), but the answer is parsed as JSON. Tell the model to answer in JSON in your prompt."""
        return extract_json(self.chat(messages, **kwargs))

    # ---------- HTTP, with retries ----------

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise ApertusError("Apertus is not configured: set LLM_API_KEY (and LLM_BASE_URL) in .env")

        url = self.settings.base_url + path
        headers = {"Authorization": f"Bearer {self.settings.api_key}"}
        attempts = 1 + self.settings.max_retries

        for attempt in range(1, attempts + 1):
            try:
                response = self._http.post(url, json=payload, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                problem = f"{type(exc).__name__}"
            else:
                if response.status_code == 200:
                    return response.json()
                if response.status_code not in _RETRY_STATUS:
                    # 400, 401, 404...: retrying will not help. The body explains why (no customer text in it).
                    raise ApertusError(f"gateway answered {response.status_code}: {response.text[:200]}")
                problem = f"HTTP {response.status_code}"

            if attempt < attempts:
                wait = 2 ** (attempt - 1)  # 1 s, 2 s, 4 s...
                log.warning("Apertus %s (attempt %d/%d), retrying in %d s", problem, attempt, attempts, wait)
                time.sleep(wait)

        raise ApertusError(f"Apertus unavailable after {attempts} attempts ({problem})")


def extract_json(text: str) -> Any:
    """Read the JSON in a model answer, tolerating ```json fences and a sentence before or after it."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise ApertusError("no JSON in the model's answer")
    start = min(starts)
    end = text.rfind("}" if text[start] == "{" else "]")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ApertusError("the model's answer is not valid JSON") from exc
