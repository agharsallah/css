"""guardrails: POST /check (contract: guardrails/README.md, GuardRequest in guardrails/service.py)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .base import ServiceClient


class GuardRequest(BaseModel):
    text: str = Field(..., description="the masked message (privacy-filter's clean_text)")
    lang: str
    pii_categories: list[str] = []
    history: list[str] = Field(default_factory=list, description="earlier masked user messages, oldest first")
    trace_id: str | None = None


class GuardResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str  # PASS or a guardrails verdict (EMERGENCY, PII_HANDOVER, ..., HANDOVER)
    emergency_kind: str | None = None
    emergency_number: str | None = None
    rule: str = ""
    injection_suspected: bool = False
    llm_checked: bool = False
    trace_id: str | None = None


class GuardrailsClient(ServiceClient):
    step = "guardrails"

    async def check(self, request: GuardRequest) -> GuardResult:
        return await self.post_model("/check", request, GuardResult)
