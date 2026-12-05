"""Dependencies: the service container and the auth/rate-limit guard.

Rate-limit buckets are chosen so a client cannot mint new buckets:
  * auth enabled:  the validated API key (fingerprint). Failed logins are limited per client IP.
  * auth disabled: the client IP (hashed). A client-sent X-API-Key is ignored.
Behind a reverse proxy, run uvicorn with --proxy-headers and --forwarded-allow-ips=<proxy ip> (see docs).
"""

import hashlib
import hmac

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from tts_api.core.errors import RateLimitedError, UnauthorizedError
from tts_api.governance.audit import key_fingerprint

api_key_header = APIKeyHeader(
    name="X-API-Key", auto_error=False, description="Client API key (required when auth is enabled)."
)


def container(request: Request):
    return request.app.state.container


def _ip_bucket(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    return "ip:" + hashlib.sha256(host.encode()).hexdigest()[:12]  # no raw IPs in buckets or audit logs


def _key_valid(api_key: str | None, valid_keys: list[str]) -> bool:
    if not api_key:
        return False
    try:
        candidate = api_key.encode("ascii")
    except UnicodeEncodeError:
        return False
    # Compare against every key (no early exit) in constant time per key.
    results = [hmac.compare_digest(candidate, k.encode()) for k in valid_keys]
    return any(results)


def _limit(c, bucket: str) -> None:
    ok, retry = c.rate_limiter.allow(bucket)
    if not ok:
        raise RateLimitedError(
            f"Limit is {c.settings.rate_limit_per_minute} requests per minute.", headers={"Retry-After": str(retry)}
        )


def _authenticate(request: Request, api_key: str | None) -> str:
    c = request.app.state.container
    if c.settings.auth_enabled:
        if not _key_valid(api_key, c.settings.client_keys()):
            _limit(c, "authfail:" + _ip_bucket(request))  # throttles key guessing
            raise UnauthorizedError("Send a valid API key in the X-API-Key header.")
        cid = "key:" + key_fingerprint(api_key)
    else:
        cid = _ip_bucket(request)
    request.state.client_id = cid
    return cid


async def client_id(request: Request, api_key: str | None = Depends(api_key_header)) -> str:
    """Authenticate (if enabled) and rate-limit. Returns the client id used in audit logs."""
    cid = _authenticate(request, api_key)
    _limit(request.app.state.container, cid)
    return cid


async def client_id_unmetered(request: Request, api_key: str | None = Depends(api_key_header)) -> str:
    """Authenticate (if enabled) without counting towards the rate limit: polling a speech job and fetching its
    audio cost no synthesis, and a client polling every few hundred ms would otherwise use up its limit."""
    return _authenticate(request, api_key)
