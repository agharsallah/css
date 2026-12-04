import uuid

from starlette.middleware.base import BaseHTTPMiddleware

SAFE_ID = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Accept a caller's X-Request-ID (sanitized) or create one; echo it on every response."""

    async def dispatch(self, request, call_next):
        rid = request.headers.get("X-Request-ID", "")
        if not (0 < len(rid) <= 64 and set(rid) <= SAFE_ID):
            rid = uuid.uuid4().hex
        request.state.request_id = rid
        request.state.client_id = None
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
