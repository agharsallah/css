"""HTTP interface (port 8040): POST /v1/answer, GET /health, DELETE /v1/sessions/{id}. See docs/API.md."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

import anyio.to_thread
from fastapi import FastAPI, HTTPException

from . import calculator as calc
from .engine import AnswerEngine
from .models import AnswerRequest, AnswerResult, TimelineRequest


@lru_cache(maxsize=1)
def default_engine() -> AnswerEngine:
    return AnswerEngine.from_settings()


def create_app(engine: AnswerEngine | None = None, threads: int | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if threads:  # sync endpoints run in this pool; each waiting request holds one thread
            anyio.to_thread.current_default_thread_limiter().total_tokens = threads
        yield

    app = FastAPI(
        lifespan=lifespan,
        title="answer-engine",
        description="The voicebot's Brain: grounded answers about Swiss basic health insurance, for screen and "
                    "speech. Input is masked text that passed the guardrails.",
        version="0.1.0",
    )

    def get() -> AnswerEngine:
        return engine or default_engine()

    @app.post("/v1/answer", response_model=AnswerResult)
    def answer(request: AnswerRequest) -> AnswerResult:
        return get().answer(request)

    @app.post("/v1/timeline")
    def timeline(request: TimelineRequest) -> dict[str, object]:
        """ "My year": the calculator run bill after bill, for the chart next to the spoken answer."""
        e = get()
        try:
            return calc.year_timeline(e.params, [b.model_dump() for b in request.bills], request.franchise,
                                      age_group=request.age_group, multimed=request.multimed)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.delete("/v1/sessions/{session_id}", status_code=204)
    def forget(session_id: str) -> None:
        if not get().forget(session_id):
            raise HTTPException(status_code=404, detail="unknown or expired session")

    @app.get("/health")
    def health() -> dict[str, object]:
        e = get()
        knowledge = e.knowledge.health() if e.knowledge is not None else {"status": "disabled"}
        llm = e.client.configured
        ok = llm and knowledge.get("status") in ("ok", "degraded", "disabled")
        return {"status": "ok" if ok else "degraded", "llm_configured": llm, "knowledge": knowledge,
                "models": e.settings.models.model_dump(), "memory": e.settings.memory.backend,
                "prompt_version": e.prompts.version, "cache": e.cache.stats() if e.cache else None}

    return app


def app_factory() -> FastAPI:
    from .settings import get_settings

    return create_app(threads=get_settings().server.threads)
