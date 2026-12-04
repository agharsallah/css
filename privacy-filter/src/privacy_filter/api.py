"""HTTP interface for the other modules: POST /anonymize."""

from fastapi import FastAPI

from .anonymize import default_detector, filter_request
from .models import FilterRequest, FilterResult

app = FastAPI(
    title="privacy-filter",
    description="Removes personal data from a transcript before it goes to the rest of the voicebot.",
    version="0.1.0",
)


@app.post("/anonymize", response_model=FilterResult)
def anonymize(request: FilterRequest) -> FilterResult:
    """Send {"text", "lang"}, or the speech-to-text response as it is ("language", "trace_id" are read)."""
    return filter_request(request)


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "llm_configured": default_detector() is not None}
