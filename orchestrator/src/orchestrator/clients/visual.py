"""extra_generation: POST /v1/visual (contract: extra_generation/docs/API.md). One chart or slide deck for an answer.

Only what the orchestrator reads is modelled; the Visual JSON itself (`visual`) is passed to the UI untouched, which
validates it again before drawing (extra_generation/web/src/validate.ts).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .base import ServiceClient


class Source(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    url: str = Field(pattern=r"^https://\S+$", max_length=300)


class VisualRequest(BaseModel):
    """What extra_generation gets: the answer (masked display_text), its locale and answer-engine's plan."""

    text: str = Field(min_length=1, max_length=4000)
    locale: str
    form: str = "auto"
    question: str | None = Field(None, max_length=1000)
    data: dict[str, Any] | list[Any] | None = None
    hint: str | None = Field(None, max_length=300)
    sources: list[Source] = Field(default_factory=list, max_length=10)
    session_id: str | None = Field(None, max_length=128)


class VisualReview(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str
    model: str | None = None


class VisualTrace(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model: str | None = None
    review_model: str | None = None
    prompt_version: str | None = None
    attempts: list[dict[str, Any]] = Field(default_factory=list)
    ms: int = 0
    cached: bool = False
    request_ids: list[str] = Field(default_factory=list)


class VisualResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ok: bool
    visual: dict[str, Any] | None = None
    form: str | None = None
    locale: str | None = None
    reason: str | None = None
    errors: list[str] = Field(default_factory=list)
    review: VisualReview | None = None
    trace: VisualTrace = Field(default_factory=VisualTrace)


class VisualClient(ServiceClient):
    step = "visual"

    async def generate(self, request: VisualRequest) -> VisualResult:
        return await self.post_model("/v1/visual", request, VisualResult)

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        review = body.get("review") or {}
        return {"llm_configured": body.get("llm_configured"), "model": body.get("model"),
                "review_model": review.get("model") if isinstance(review, dict) else None}
