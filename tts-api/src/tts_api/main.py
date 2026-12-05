"""Application factory. Wires settings, catalog, providers and routes. Run: uvicorn tts_api.main:app"""

from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tts_api import __version__
from tts_api.api import problems
from tts_api.api.middleware import RequestIdMiddleware
from tts_api.api.routes_catalog import router as catalog_router
from tts_api.api.routes_health import router as health_router
from tts_api.api.routes_jobs import router as jobs_router
from tts_api.api.routes_speech import router as speech_router
from tts_api.catalog.schema import Catalog, load_catalog
from tts_api.core.settings import Settings, get_settings
from tts_api.governance.audit import AuditLog
from tts_api.governance.ratelimit import RateLimiter
from tts_api.providers.registry import ProviderRegistry
from tts_api.services.jobs import AudioCache, JobStore
from tts_api.services.synthesis import SynthesisService

DESCRIPTION = """
Text-to-speech for the CSS voicebot: **Swiss German dialects** (Basel, Bern, Wallis, Luzern, Zürich, Aargau,
Graubünden, St. Gallen), **Swiss Standard German**, **Standard German**, **French**, **Italian** and **English**.

* **Stream** (`POST /v1/speech/stream`) for live playback, or **download** (`POST /v1/speech`) a complete file.
* Choose **locale**, **gender**, **tone** and **professionalism**. Every compromise is reported in `X-TTS-*` headers.
* Dialect locales expect **dialect text** (Swiss German has no standard spelling). For safety-critical sentences
  set `safe_mode=true` to speak Swiss Standard German instead.
* Errors are [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) `application/problem+json`.

Provider choice is evidence-based (`research/testing-tts/REPORT.md`): ElevenLabs `eleven_v4` was the most
intelligible in every dialect; Piper SwissDial is the local, non-commercial fallback.
"""

TAGS = [
    {"name": "Speech", "description": "Synthesize audio: stream or download."},
    {"name": "Catalog", "description": "Discover locales, voices, tones and professionalism levels."},
    {"name": "Health", "description": "Liveness and provider status."},
]

EXPOSED_HEADERS = ["X-Request-ID", "X-TTS-Provider", "X-TTS-Voice", "X-TTS-Locale-Requested",
                   "X-TTS-Locale-Spoken", "X-TTS-Fallbacks", "X-TTS-Warnings", "Content-Disposition"]


@dataclass
class Container:
    """Everything a request handler needs. Built once per app; swap parts in tests."""

    settings: Settings
    catalog: Catalog
    registry: ProviderRegistry
    synthesis: SynthesisService
    audit: AuditLog
    rate_limiter: RateLimiter
    jobs: JobStore = field(default_factory=JobStore)
    audio_cache: AudioCache = field(default_factory=AudioCache)


def build_container(settings: Settings, registry: ProviderRegistry | None = None) -> Container:
    catalog = load_catalog(settings.catalog_path)
    registry = registry or ProviderRegistry.from_settings(settings)
    return Container(
        settings=settings,
        catalog=catalog,
        registry=registry,
        synthesis=SynthesisService(settings, catalog, registry),
        audit=AuditLog(settings.audit_log_path, settings.audit_log_text),
        rate_limiter=RateLimiter(settings.rate_limit_per_minute),
    )


def create_app(settings: Settings | None = None, registry: ProviderRegistry | None = None) -> FastAPI:
    settings = settings or get_settings()
    container = build_container(settings, registry)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await container.registry.aclose()

    app = FastAPI(
        title="CSS Voice TTS API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_middleware(RequestIdMiddleware)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"],
                           allow_headers=["*"], expose_headers=EXPOSED_HEADERS)
    problems.install(app)
    app.include_router(jobs_router)  # before speech_router: /v1/speech/jobs is more specific
    app.include_router(speech_router)
    app.include_router(catalog_router)
    app.include_router(health_router)
    return app


def app_factory() -> FastAPI:
    """Entry point for `uvicorn --factory tts_api.main:app_factory` (settings read at startup, not import)."""
    return create_app()
