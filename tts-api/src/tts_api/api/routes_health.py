from fastapi import APIRouter, Depends, Response

from tts_api import __version__
from tts_api.api.deps import container
from tts_api.core.models import HealthOut

router = APIRouter(tags=["Health"])


@router.get(
    "/healthz",
    response_model=HealthOut,
    summary="Health and provider status (no auth)",
    description="200 when at least one provider is enabled, 503 (`degraded`) when none is, so container "
    "healthchecks fail for an instance that cannot synthesize anything.",
    responses={503: {"model": HealthOut, "description": "No provider enabled"}},
)
def health(response: Response, c=Depends(container)):
    providers = c.registry.status()
    ok = any(providers.values())
    if not ok:
        response.status_code = 503
    return HealthOut(status="ok" if ok else "degraded", version=__version__,
                     catalog_version=c.catalog.catalog_version, providers=providers)
