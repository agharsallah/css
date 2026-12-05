"""Domain errors. The API layer maps them to RFC 9457 problem+json responses.

`detail` is safe to show to clients. `internal` holds diagnostic text (provider bodies, file paths) that goes
only to the audit log, never to the client.
"""


class TTSError(Exception):
    status = 500
    title = "Internal error"
    type = "internal-error"

    def __init__(self, detail: str, headers: dict[str, str] | None = None, internal: str | None = None):
        super().__init__(detail)
        self.detail = detail
        self.headers = headers
        self.internal = internal


class UnknownLocaleError(TTSError):
    status, title, type = 422, "Unknown locale", "unknown-locale"


class VoiceNotFoundError(TTSError):
    status, title, type = 422, "No matching voice", "voice-not-found"


class TextTooLongError(TTSError):
    status, title, type = 422, "Text too long", "text-too-long"


class EmptyTextError(TTSError):
    status, title, type = 422, "Empty text", "empty-text"


class ProviderUnavailableError(TTSError):
    status, title, type = 503, "Provider unavailable", "provider-unavailable"


class ProviderError(TTSError):
    """A provider failed. Build with ProviderError.upstream() so clients get a generic message."""

    status, title, type = 502, "Provider failed", "provider-error"

    def __init__(self, detail: str, headers=None, internal: str | None = None, provider: str | None = None):
        super().__init__(detail, headers, internal)
        self.provider = provider

    @classmethod
    def upstream(cls, provider: str, internal: str, status_code: int | None = None) -> "ProviderError":
        where = f"{provider}, status {status_code}" if status_code else provider
        return cls(f"Upstream TTS provider failed ({where}).", internal=internal, provider=provider)


class NotFoundError(TTSError):
    status, title, type = 404, "Not found", "not-found"


class UnauthorizedError(TTSError):
    status, title, type = 401, "Unauthorized", "unauthorized"


class RateLimitedError(TTSError):
    status, title, type = 429, "Too many requests", "rate-limited"
