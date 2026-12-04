"""HTTP API. Run: `uv run sign-api serve` (default http://127.0.0.1:8050, docs at /docs).

    POST   /v1/sign-in          landmarks of a clip -> glosses + German sentence (always confirm with the user)
    POST   /v1/compose          glosses picked one by one -> German sentence
    GET    /v1/vocabulary       the signs, with how many samples each has
    GET    /v1/samples          recorded samples (?gloss=FRANCHISE), with source and reference link
    GET    /v1/samples/{id}     one sample with its landmarks and where the sign starts/ends (to replay it)
    POST   /v1/samples          record one training sample for a gloss
    DELETE /v1/samples/{id}     remove a bad sample
    POST   /v1/eval             cross-validated accuracy on the recorded samples
    GET    /health
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .models import (
    ComposeRequest,
    ComposeResponse,
    EvalResponse,
    SampleDetail,
    SampleIn,
    SampleInfo,
    SignInRequest,
    SignInResponse,
    VocabularyResponse,
)
from .service import SignService
from .settings import get_settings


def create_app(service: SignService | None = None) -> FastAPI:
    service = service or SignService.from_settings()
    app = FastAPI(title="sign-api", version=__version__,
                  description="Sign language in: camera landmarks -> signs -> written German.")
    app.add_middleware(CORSMiddleware, allow_origins=service.settings.server.cors_origins,
                       allow_methods=["*"], allow_headers=["*"])
    app.state.service = service

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "locale": service.locale,
                "recognizer": service.recognizer.info(), "composer": service.composer.name}

    @app.post("/v1/sign-in", response_model=SignInResponse)
    def sign_in(request: SignInRequest) -> SignInResponse:
        try:
            return service.recognize(request)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/v1/compose", response_model=ComposeResponse)
    def compose(request: ComposeRequest) -> ComposeResponse:
        try:
            return service.compose(request)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/v1/vocabulary", response_model=VocabularyResponse)
    def vocabulary() -> VocabularyResponse:
        return service.vocabulary_info()

    @app.get("/v1/samples", response_model=list[SampleInfo])
    def list_samples(gloss: str | None = None) -> list[SampleInfo]:
        return service.store.list(gloss)

    @app.post("/v1/samples", response_model=SampleInfo, status_code=201)
    def add_sample(sample: SampleIn) -> SampleInfo:
        try:
            return service.add_sample(sample)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/v1/samples/{sample_id}", response_model=SampleDetail)
    def get_sample(sample_id: str) -> SampleDetail:
        detail = service.sample_detail(sample_id)
        if detail is None:
            raise HTTPException(404, f"no sample {sample_id}")
        return detail

    @app.delete("/v1/samples/{sample_id}", status_code=204)
    def delete_sample(sample_id: str) -> None:
        if not service.delete_sample(sample_id):
            raise HTTPException(404, f"no sample {sample_id}")

    @app.post("/v1/eval", response_model=EvalResponse)
    def evaluate() -> EvalResponse:
        return service.evaluate()

    return app


def app_factory() -> FastAPI:
    get_settings()
    return create_app()
