"""One small async client per downstream service, plus `Services`: all of them on their own connection pools."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping

import httpx

from ..resilience import CircuitBreaker, Clock
from ..settings import Settings
from .answer import AnswerClient
from .base import ServiceClient, ServiceHealth, StepError, build_http
from .guardrails import GuardrailsClient
from .privacy import PrivacyClient
from .sign import SignClient
from .speech_in import SpeechInClient
from .tts import TtsClient
from .visual import VisualClient


class Services:
    """The clients of one process. Create with `open()` (in the FastAPI lifespan or the eval CLI), close with
    `aclose()`. `transports` replaces the network per service (tests pass httpx.MockTransport here)."""

    def __init__(self, privacy: PrivacyClient, guardrails: GuardrailsClient, answer: AnswerClient,
                 health_timeout: float = 2.0, *, speech_in: SpeechInClient | None = None, tts: TtsClient | None = None,
                 sign: SignClient | None = None, visual: VisualClient | None = None):
        self.privacy, self.guardrails, self.answer = privacy, guardrails, answer
        self.voice: dict[str, ServiceClient] = {
            name: c for name, c in (("speech_in", speech_in), ("tts", tts), ("sign", sign), ("visual", visual))
            if c is not None}  # the optional services (a turn's text answer never needs them)
        self.speech_in, self.tts, self.sign, self.visual = speech_in, tts, sign, visual
        self.health_timeout = health_timeout

    @classmethod
    def open(cls, settings: Settings, transports: Mapping[str, httpx.AsyncBaseTransport] | None = None,
             clock: Clock = time.monotonic) -> Services:
        """Every client with its own pool and its own circuit breaker (state lives here, per app, never global).
        `clock` drives the breakers (tests pass a fake one)."""
        transports = transports or {}
        conf = settings.services()

        def make[C: ServiceClient](client: type[C], name: str) -> C:
            breaker = CircuitBreaker(settings.breaker.failures, settings.breaker.open_seconds, clock)
            return client(build_http(conf[name], transports.get(name)), conf[name].retries, breaker)

        return cls(make(PrivacyClient, "privacy"), make(GuardrailsClient, "guardrails"), make(AnswerClient, "answer"),
                   health_timeout=settings.health_timeout, speech_in=make(SpeechInClient, "speech_in"),
                   tts=make(TtsClient, "tts"), sign=make(SignClient, "sign"),
                   visual=make(VisualClient, "visual"))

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
           "SpeechInClient", "StepError", "TtsClient", "VisualClient"]
