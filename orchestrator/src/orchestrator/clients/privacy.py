"""privacy-filter: POST /anonymize (contract: privacy-filter/README.md)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from .base import ServiceClient


class FilterRequest(BaseModel):
    text: str
    lang: str  # de | fr | it | en
    trace_id: str | None = None


class Entity(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str
    placeholder: str
    source: str


class FilterResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    clean_text: str
    pii_found: bool
    categories: list[str] = []
    entities: list[Entity] = []
    llm_checked: bool  # False: only the regex layer ran, so the text is not logged anywhere
    language: str | None = None
    trace_id: str | None = None


class PrivacyClient(ServiceClient):
    step = "privacy"

    async def anonymize(self, text: str, lang: str, trace_id: str | None = None) -> FilterResult:
        return await self.post_model("/anonymize", FilterRequest(text=text, lang=lang, trace_id=trace_id),
                                     FilterResult)

    def health_detail(self, body: dict[str, Any]) -> dict[str, Any]:
        return {k: body[k] for k in ("llm_configured",) if k in body}
