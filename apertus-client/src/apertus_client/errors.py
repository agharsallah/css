"""Every error the client raises is an ApertusError, so `except ApertusError` catches them all.

The subclasses let a module react differently when it needs to:

    ApertusError
    ├── ConfigError         no key / no URL: fix the .env, retrying will not help
    ├── GatewayError        the gateway refused the request (400, 401, 404...): `status` says which
    ├── UnavailableError    timeouts, 429 or 5xx, still failing after the retries: try later or fall back
    ├── ResponseError       the answer could not be read (not JSON when JSON was asked, unknown format)
    └── ToolLoopError       the model kept calling tools past `max_steps`
"""


class ApertusError(RuntimeError):
    """Base class: Apertus could not give a usable answer."""


class ConfigError(ApertusError):
    """The client is not configured (LLM_API_KEY or LLM_BASE_URL missing)."""


class GatewayError(ApertusError):
    """The gateway answered with an error that retrying will not fix."""

    def __init__(self, status: int, detail: str):
        super().__init__(f"gateway answered {status}: {detail}")
        self.status = status


class UnavailableError(ApertusError):
    """The gateway is down, slow or rate-limiting, even after the retries."""


class ResponseError(ApertusError):
    """The model's answer is not in the expected form."""


class ToolLoopError(ApertusError):
    """The model did not finish within the allowed number of tool rounds."""
