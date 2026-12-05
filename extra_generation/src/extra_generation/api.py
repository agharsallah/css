"""HTTP interface (port 8045). See docs/API.md.

    POST /v1/visual            VisualRequest -> VisualResult   (Apertus writes the visual; 200 even without one)
    POST /v1/visual/validate   {visual, form} -> {ok, form, errors}   (no LLM: the UI's check, in Python)
    POST /v1/visual/review     {answer, visual, question?, locale?} -> Review   (the guard alone: rules, then 70B)
    GET  /v1/forms             what a caller may ask for, and when each form fits
    GET  /v1/schema            schema/visual.schema.json: the shape of VisualResult.visual
    GET  /health
"""

from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

from fastapi import FastAPI

from .generator import VisualGenerator, written_locale
from .models import (
    FORMS,
    FormInfo,
    Review,
    ReviewRequest,
    ValidateRequest,
    ValidateResult,
    VisualRequest,
    VisualResult,
)
from .prompts import ROOT
from .validate import form_errors, form_of, validate_visual

SCHEMA = ROOT / "schema" / "visual.schema.json"


@lru_cache(maxsize=1)
def default_generator() -> VisualGenerator:
    return VisualGenerator.from_env()


def create_app(generator: VisualGenerator | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if generator is None:  # the real service: open both Apertus connections now, in the background
            threading.Thread(target=lambda: default_generator().warm(), daemon=True).start()
        yield

    app = FastAPI(
        lifespan=lifespan,
        title="extra_generation",
        description="Educational visuals for an answer of the Brain: Apertus writes a chart or a short slide deck "
                    "as Visual JSON, checked exactly like the UI checks it, with every number taken from the "
                    "input. The result goes as is to renderVisual(el, visual).",
        version="0.1.0",
    )

    def get() -> VisualGenerator:
        return generator or default_generator()

    @app.post("/v1/visual", response_model=VisualResult)
    def visual(request: VisualRequest) -> VisualResult:
        """One visual for one answer. `ok: false` (with `reason`) is a normal answer: show the text alone."""
        return get().generate(request)

    @app.post("/v1/visual/validate", response_model=ValidateResult)
    def validate(request: ValidateRequest) -> ValidateResult:
        errors = validate_visual(request.visual) + form_errors(request.visual, request.form)
        return ValidateResult(ok=not errors, form=form_of(request.visual), errors=errors)

    @app.post("/v1/visual/review", response_model=Review)
    def review(request: ReviewRequest) -> Review:
        """The guard's verdict on a visual: PASS, or what is wrong and where. HANDOVER: it could not check."""
        g = get()
        if g.reviewer is None:
            return Review(verdict="HANDOVER", rule="review_off", issues=[])
        return g.reviewer.review(answer=request.answer, visual=request.visual, question=request.question,
                                 lang=written_locale(request.locale).language, trace_id=None)

    @app.get("/v1/forms", response_model=list[FormInfo])
    def forms() -> tuple[FormInfo, ...]:
        return FORMS

    @app.get("/v1/schema")
    def schema() -> dict[str, Any]:
        return json.loads(SCHEMA.read_text(encoding="utf-8"))

    @app.get("/health")
    def health() -> dict[str, Any]:
        g = get()
        configured = g.client.configured
        return {"status": "ok" if configured else "degraded", "llm_configured": configured,
                "model": g.settings.model, "prompt_version": g.prompts.version, "forms": g.prompts.forms,
                "grounding": g.settings.grounding, "max_attempts": g.settings.max_attempts,
                "deadline_s": g.settings.deadline, "cache": g.settings.cache,
                "review": {"by": "apertus" if g.reviewer is not None else "off",
                           "model": getattr(g.reviewer, "model", None),
                           "prompt_sha": getattr(getattr(g.reviewer, "prompt", None), "sha", None)}}

    return app


def app_factory() -> FastAPI:
    return create_app()
