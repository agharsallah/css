"""One small async client per downstream service, plus `Services`: all of them on their own connection pools."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

import httpx

from ..settings import Settings
from .answer import AnswerClient
from .base import ServiceClient, ServiceHealth, StepError, build_http
from .guardrails import GuardrailsClient
from .privacy import PrivacyClient
from .sign import SignClient
from .speech_in import SpeechInClient
from .tts import TtsClient


class Services:
    """The clients of one process. Create with `open()` (in the FastAPI lifespan or the eval CLI), close with
    `aclose()`. `transports` replaces the network per service (tests pass httpx.MockTransport here)."""

    def __init__(self, privacy: PrivacyClient, guardrails: GuardrailsClient, answer: AnswerClient,
                 health_timeout: float = 2.0, *, speech_in: SpeechInClient | None = None, tts: TtsClient | None = None,
                 sign: SignClient | None = None):
        self.privacy, self.guardrails, self.answer = privacy, guardrails, answer
        self.voice: dict[str, ServiceClient] = {
            name: c for name, c in (("speech_in", speech_in), ("tts", tts), ("sign", sign)) if c is not None}
        self.speech_in, self.tts, self.sign = speech_in, tts, sign
        self.health_timeout = health_timeout

    @classmethod
    def open(cls, settings: Settings, transports: Mapping[str, httpx.AsyncBaseTransport] | None = None) -> Services:
        transports = transports or {}
        conf = settings.services()

        def http(name: str) -> httpx.AsyncClient:
            return build_http(conf[name], transports.get(name))

        return cls(PrivacyClient(http("privacy"), conf["privacy"].retries),
                   GuardrailsClient(http("guardrails"), conf["guardrails"].retries),
                   AnswerClient(http("answer"), conf["answer"].retries),
                   health_timeout=settings.health_timeout,
                   speech_in=SpeechInClient(http("speech_in"), conf["speech_in"].retries),
                   tts=TtsClient(http("tts"), conf["tts"].retries),
                   sign=SignClient(http("sign"), conf["sign"].retries))

    def all(self) -> dict[str, ServiceClient]:
        return {"privacy": self.privacy, "guardrails": self.guardrails, "answer": self.answer, **self.voice}

    async def health(self) -> dict[str, ServiceHealth]:
        """Every service's /health at the same time: the slowest one sets the time, not the sum."""
        clients = self.all()
        results = await asyncio.gather(*(c.health(self.health_timeout) for c in clients.values()))
        return dict(zip(clients, results, strict=True))

    async def aclose(self) -> None:
        await asyncio.gather(*(c.http.aclose() for c in self.all().values()))


__all__ = ["AnswerClient", "GuardrailsClient", "PrivacyClient", "ServiceHealth", "Services", "SignClient",
           "SpeechInClient", "StepError", "TtsClient"]
