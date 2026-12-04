"""HTTP interface (port 8040): POST /v1/answer, GET /health, DELETE /v1/sessions/{id}. See docs/API.md."""

from __future__ import annotations

from functools import lru_cache

from fastapi import FastAPI, HTTPException

from .engine import AnswerEngine
from .models import AnswerRequest, AnswerResult


@lru_cache(maxsize=1)
def default_engine() -> AnswerEngine:
    return AnswerEngine.from_settings()


def create_app(engine: AnswerEngine | None = None) -> FastAPI:
    app = FastAPI(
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
                "prompt_version": e.prompts.version}

    return app


def app_factory() -> FastAPI:
    return create_app()
