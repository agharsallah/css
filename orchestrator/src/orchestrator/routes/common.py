"""Small helpers the routers share."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from ..voice import VoiceError, VoiceErrorBody, VoiceErrorInfo


def json_body[M: BaseModel](model: type[M]) -> Callable[[Request], Awaitable[M]]:
    """A dependency that reads the body as JSON whatever its Content-Type says (`curl -d` sends a form type)."""

    async def read(request: Request) -> M:
        try:
            return model.model_validate_json(await request.body())
        except ValidationError as exc:
            raise RequestValidationError(exc.errors(include_url=False, include_input=False)) from exc

    return read


def validate[M: BaseModel](model: type[M], data: dict[str, object]) -> M:
    """Form fields or query parameters into a model; a bad value is the usual 422."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False, include_input=False)) from exc


def voice_error(exc: VoiceError, trace_id: str | None = None, session_id: str | None = None) -> JSONResponse:
    """`{"error": {code, step, kind, status, trace_id, session_id}}`: codes only, the UI shows the localized text."""
    body = VoiceErrorBody(error=VoiceErrorInfo(code=exc.code, step=exc.step, kind=exc.kind, status=exc.status,
                                               trace_id=trace_id, session_id=session_id))
    return JSONResponse(status_code=exc.http_status, content=body.model_dump())
