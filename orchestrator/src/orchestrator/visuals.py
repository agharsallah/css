"""Visuals: answer-engine's plan offered with the turn, drawn by extra_generation on request (POST /v1/visual).

    offer()  in the turn, once the answer is there: answer-engine planned a chart or slides (AnswerResult.visual).
             The plan is kept here; the turn only says that one is coming (TurnResult.visual: form, rule). Withheld
             when visuals are off, the turn asked `visual: off`, the answer is a template, or extra_generation's
             circuit breaker is open (it failed again and again: no card that would only vanish).
    make()   POST /v1/visual {trace_id, session_id}: extra_generation draws the kept plan from the answer's own
             masked display_text, never from text the browser sends. One generation per turn: a second call waits
             for the first (and gets its result). Traced as phase `visual` of the turn's trace_id (span `visual`).

The answer never waits for a visual: the turn ends as before; the UI shows the answer, starts the speech and asks
for the visual at the same time. A visual that fails is no error to show: `ok: false` and a reason, the answer
stands alone. Logged: forms, rules, counts, verdicts, timings. Never the visual's texts.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from dataclasses import dataclass

from pydantic import ValidationError

from .clients import Services
from .clients.answer import AnswerResult, Citation
from .clients.base import StepError
from .clients.visual import Source, VisualRequest
from .models import VisualAsk, VisualOffer, VisualReply
from .resilience import Clock
from .settings import Settings
from .trace import Trace, TraceStore

MARKER = re.compile(r"\s*\[\d+\]")  # citation markers: the visual carries its sources itself


@dataclass
class _Kept:
    session_id: str
    request: VisualRequest
    offer: VisualOffer
    at: float
    task: asyncio.Task[VisualReply] | None = None


def sources(citations: list[Citation]) -> list[Source]:
    """The answer's first three https citations, as the visual's footer (extra_generation never writes sources)."""
    out = []
    for c in citations:
        if c.title.strip() and re.fullmatch(r"https://\S{1,292}", c.url):
            out.append(Source(title=c.title.strip()[:60], url=c.url))
    return out[:3]


class VisualService:
    def __init__(self, services: Services, store: TraceStore, settings: Settings, clock: Clock = time.monotonic):
        self.services, self.store, self.settings, self.clock = services, store, settings, clock
        self._kept: OrderedDict[str, _Kept] = OrderedDict()

    # ------------------------------------------------------------------------------------------------- offer
    def offer(self, trace_id: str, session_id: str, answer: AnswerResult,
              mode: str = "auto") -> tuple[VisualOffer | None, str | None]:
        """(the offer, None), or (None, why it was withheld); (None, None) when answer-engine planned none."""
        plan = answer.visual
        if plan is None:
            return None, None
        client = self.services.visual
        why = ("template" if answer.fallback else "disabled" if not self.settings.visuals or client is None
               else "client_off" if mode == "off" else "circuit_open" if client.breaker.snapshot().state == "open"
               else None)
        if why:
            return None, why
        try:
            request = VisualRequest(text=MARKER.sub("", answer.display_text).strip()[:4000], locale=answer.locale,
                                    form=plan.form, question=plan.question, data=plan.data, hint=plan.hint,
                                    sources=sources(answer.citations), session_id=session_id)
        except ValidationError:  # an empty text or a field over extra_generation's limits: nothing to draw from
            return None, "invalid_plan"
        offer = VisualOffer(form=plan.form, rule=plan.rule)
        self._keep(trace_id, _Kept(session_id, request, offer, self.clock()))
        return offer, None

    def _keep(self, trace_id: str, kept: _Kept) -> None:
        self._kept[trace_id] = kept
        self._kept.move_to_end(trace_id)
        while len(self._kept) > self.settings.visual_plans:
            self._kept.popitem(last=False)

    def _get(self, trace_id: str) -> _Kept | None:
        kept = self._kept.get(trace_id)
        if kept is not None and self.clock() - kept.at > self.settings.session_ttl_seconds:
            del self._kept[trace_id]
            return None
        return kept

    # -------------------------------------------------------------------------------------------------- make
    async def make(self, ask: VisualAsk) -> VisualReply | None:
        """The visual offered with that turn; None when no visual was offered for it (or the session differs, or it
        expired). Never raises for a failing extra_generation: `ok: false, reason: service_unavailable`."""
        kept = self._get(ask.trace_id)
        if kept is None or kept.session_id != ask.session_id:
            return None
        task = kept.task
        if task is None or (task.done() and (task.cancelled() or task.exception() is not None
                                             or task.result().reason == "service_unavailable")):
            kept.task = task = asyncio.create_task(self._generate(ask, kept))  # first call, or a retry after a failure
        # shielded: a caller that goes away does not cancel the generation another caller may wait for
        return await asyncio.shield(task)

    async def _generate(self, ask: VisualAsk, kept: _Kept) -> VisualReply:
        trace = Trace(ask.trace_id, ask.session_id, phase="visual", form=kept.offer.form, rule=kept.offer.rule,
                      chars=len(kept.request.text), data=kept.request.data is not None,
                      sources=len(kept.request.sources))
        client = self.services.visual
        try:
            if client is None:
                raise StepError("visual", "unreachable", detail="no visual service")
            with trace.span("visual", form_asked=kept.offer.form) as span:
                result = await client.generate(kept.request)
                span.model = result.trace.model
                span.detail.update(
                    ok=result.ok, form=result.form, reason=result.reason, cached=result.trace.cached,
                    attempts=len(result.trace.attempts), errors=len(result.errors),
                    review=result.review.verdict if result.review else None, review_model=result.trace.review_model,
                    prompt_version=result.trace.prompt_version, service_ms=result.trace.ms)
                trace.apertus_calls += len(result.trace.request_ids)
        except StepError as exc:
            reply = VisualReply(ok=False, reason="service_unavailable", trace_id=ask.trace_id,
                                session_id=ask.session_id)
            self.store.save(trace.finish(ok=False, result={"ok": False, "reason": reply.reason,
                                                           "error": {"step": exc.step, "kind": exc.kind}}))
            return reply
        except BaseException as exc:  # cancelled (shutdown) or a bug: still traced
            self.store.save(trace.finish(ok=False, result={"error": {"kind": type(exc).__name__}}))
            raise
        ok = result.ok and result.visual is not None
        reply = VisualReply(ok=ok, visual=result.visual if ok else None, form=result.form if ok else None,
                            reason=None if ok else result.reason or "invalid", trace_id=ask.trace_id,
                            session_id=ask.session_id)
        self.store.save(trace.finish(ok=True, result={"ok": reply.ok, "form": reply.form, "reason": reply.reason}))
        return reply

    async def aclose(self) -> None:
        """Cancel the generations still running (shutdown)."""
        running = [k.task for k in self._kept.values() if k.task is not None and not k.task.done()]
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
