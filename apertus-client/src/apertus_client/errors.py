"""Every error the client raises is an ApertusError, so `except ApertusError` catches them all.

The subclasses let a module react differently when it needs to:

    ApertusError
    ├── ConfigError             no key / no URL: fix the .env, retrying will not help
    ├── GatewayError            the gateway refused the request (400, 401, 404...): `status` and `code` say why
    │   └── ContextLengthError  the conversation is too long for the model: shorten it (Conversation does)
    ├── UnavailableError        timeouts, 429 or 5xx, still failing after the retries: try later or fall back
    │   └── QuotaError          budget, credit, daily or monthly quota used up (402, some 429): not retried
    ├── ResponseError           the answer could not be read (not JSON when JSON was asked, unknown format)
    └── ToolLoopError           the model kept calling tools past `max_steps`

`code` is the Keera error code (https://docs.keera.ch/reference/errors), e.g. "invalid_api_key" or
"budget_exceeded". `request_id` is the gateway's X-Request-Id: give it to whoever runs the gateway to find the
request in its logs.
"""

# What to do about the codes a developer is most likely to meet. Added to the error message.
HINTS = {
    "wrong_base_url": "LLM_BASE_URL must end in /api/v1, e.g. https://gateway.keera.ch/api/v1",
    "not_found": "check LLM_BASE_URL: it must end in /api/v1",
    "missing_api_key": "set LLM_API_KEY in .env",
    "invalid_api_key": "LLM_API_KEY is not a known key: copy it again (it starts with keera_sk_)",
    "expired_api_key": "the key expired (default 90 days): rotate it with `keera key rotate \"<name>\"`",
    "revoked_api_key": "the key was revoked: create a new one",
    "model_not_found": "no such model, or this key may not use it: see client.list_models()",
    "filter_refused": "a gateway filter stopped the request, e.g. a password or secret in the text",
}

# Codes that mean "used up until a reset or a payment": retrying in a few seconds cannot help.
QUOTA_CODES = {
    "budget_exceeded",
    "credit_exhausted",
    "charge_due",
    "requests_quota_exceeded",
    "tokens_quota_exceeded",
}


class ApertusError(RuntimeError):
    """Base class: Apertus could not give a usable answer."""


class ConfigError(ApertusError):
    """The client is not configured (LLM_API_KEY or LLM_BASE_URL missing)."""


class GatewayError(ApertusError):
    """The gateway answered with an error that retrying will not fix."""

    def __init__(self, status: int, detail: str, code: str | None = None, request_id: str | None = None):
        hint = HINTS.get(code or "")
        message = f"gateway answered {status}" + (f" {code}" if code else "") + f": {detail}"
        if hint:
            message += f" ({hint})"
        if request_id:
            message += f" [request {request_id}]"
        super().__init__(message)
        self.status = status
        self.code = code
        self.request_id = request_id


class ContextLengthError(GatewayError):
    """The messages are longer than the model's context (400 context_length_exceeded)."""


class UnavailableError(ApertusError):
    """The gateway is down, slow or rate-limiting, even after the retries."""


class QuotaError(UnavailableError):
    """A budget, prepaid credit, or daily/monthly quota is used up. Not retried: it only resets later.

    A subclass of UnavailableError, so a module's "sorry, try later" fallback covers it too.
    """

    def __init__(self, status: int, detail: str, code: str | None = None, request_id: str | None = None):
        message = f"Apertus quota used up ({status} {code}): {detail}"
        if request_id:
            message += f" [request {request_id}]"
        super().__init__(message)
        self.status = status
        self.code = code
        self.request_id = request_id


class ResponseError(ApertusError):
    """The model's answer is not in the expected form."""


class ToolLoopError(ApertusError):
    """The model did not finish within the allowed number of tool rounds."""
