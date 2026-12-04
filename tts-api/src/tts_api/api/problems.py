"""RFC 9457 problem+json for every error: domain errors, validation, 404/405 and unexpected exceptions."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from tts_api.core.errors import TTSError

PROBLEM = "application/problem+json"
BASE = "https://docs.tts-api.local/problems/"
log = logging.getLogger("tts.errors")


class Problem(BaseModel):
    """RFC 9457 problem details."""

    type: str = Field(examples=[BASE + "unknown-locale"])
    title: str = Field(examples=["Unknown locale"])
    status: int = Field(examples=[422])
    detail: str = Field(examples=["Unknown locale 'gsw-XX'. Supported: de-CH, ..."])
    instance: str = Field(examples=["/v1/speech"])
    request_id: str | None = Field(None, description="Same value as the X-Request-ID header")
    errors: list[dict] | None = Field(None, description="Field errors (validation problems only)")


def problem(request: Request, status: int, type_: str, title: str, detail: str, headers=None, errors=None):
    body = Problem(
        type=BASE + type_, title=title, status=status, detail=detail, instance=request.url.path,
        request_id=getattr(request.state, "request_id", None), errors=errors,
    ).model_dump(exclude_none=True)
    return JSONResponse(body, status_code=status, media_type=PROBLEM, headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(TTSError)
    async def _tts(request: Request, exc: TTSError):
        return problem(request, exc.status, exc.type, exc.title, exc.detail, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        errors = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return problem(request, 422, "validation-error", "Invalid request", "Request validation failed.",
                       errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        slug = {404: "not-found", 405: "method-not-allowed"}.get(exc.status_code, "http-error")
        return problem(request, exc.status_code, slug, str(exc.detail), str(exc.detail),
                       headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        log.exception("unhandled error (request_id=%s)", getattr(request.state, "request_id", None))
        return problem(request, 500, "internal-error", "Internal error", "Unexpected error. Quote the request_id.")

    # Register the Problem schema in components (responses reference it under application/problem+json).
    default_openapi = app.openapi

    def openapi_with_problem():
        if app.openapi_schema:
            return app.openapi_schema
        spec = default_openapi()
        spec.setdefault("components", {}).setdefault("schemas", {})["Problem"] = Problem.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
        app.openapi_schema = spec
        return spec

    app.openapi = openapi_with_problem


def _resp(description: str) -> dict:
    # Schema under the media type actually returned (application/problem+json), not application/json.
    return {"description": description, "content": {PROBLEM: {"schema": {"$ref": "#/components/schemas/Problem"}}}}


PROBLEM_RESPONSES = {
    401: _resp("Missing or invalid API key"),
    422: _resp("Invalid request, unknown locale, no matching voice, empty or too long text"),
    429: {**_resp("Rate limit exceeded"), "headers": {"Retry-After": {"description": "Seconds to wait",
                                                                        "schema": {"type": "integer"}}}},
    502: _resp("The TTS provider failed (after failover, when provider=auto)"),
    503: _resp("No enabled provider for this request"),
}
