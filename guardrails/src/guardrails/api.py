"""HTTP interface: POST /check.

Send the privacy filter's output as it is (clean_text, categories, language, trace_id), plus `history`,
or simply {"text": "...", "language": "de"}.
"""

from fastapi import FastAPI

from .labels import VERDICTS, GuardResult
from .service import GuardRequest, check, default_classifier

app = FastAPI(
    title="guardrails",
    description="Input guardrails: emergency, personal data, medical, out of scope, jailbreak... before answering.",
    version="0.1.0",
)


@app.post("/check", response_model=GuardResult)
def check_endpoint(request: GuardRequest) -> GuardResult:
    return check(request)


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "llm_configured": default_classifier() is not None, "verdicts": list(VERDICTS)}
