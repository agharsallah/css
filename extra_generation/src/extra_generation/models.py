"""The API contract: what a caller sends (VisualRequest) and what it gets back (VisualResult). See docs/API.md.

The visual itself (VisualResult.visual) follows schema/visual.schema.json: it is exactly what the UI's
`renderVisual(el, json)` takes.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Form = Literal["auto", "chart", "slides", "bar", "line", "donut"]
"""What the caller wants drawn. "auto": the generator picks; "chart": any of bar/line/donut; else exactly that."""

Produced = Literal["bar", "line", "donut", "slides"]

Reason = Literal[
    "not_configured",       # no Apertus key: nothing was asked
    "no_numbers",           # a chart was asked, but the input holds fewer than two numbers to draw
    "llm_unavailable",      # Apertus timed out, refused or is over quota
    "invalid",              # still not a valid visual after the repair round(s): `errors` says why
    "rejected_by_review",   # valid, but the guard (guard.py) still flagged it after the repair round(s)
    "review_unavailable",   # the guard could not check it: fail closed, no visual
    "service_unavailable",  # (client only) extra_generation could not be reached
]

CHART_FORMS: tuple[str, ...] = ("bar", "line", "donut")


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=60)
    url: str = Field(pattern=r"^https://\S+$", max_length=300)


class VisualRequest(BaseModel):
    """Make one visual for one answer. Only `text` is required."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "text": "Bei einer Rechnung von CHF 1'000 und Franchise CHF 300 zahlen Sie CHF 370: CHF 300 Franchise und "
                "CHF 70 Selbstbehalt. Die CSS übernimmt CHF 630.",
        "locale": "de-CH",
        "form": "donut",
        "data": {"bill": 1000, "franchise_part": 300, "co_payment": 70, "customer": 370, "insurer": 630},
    }]})

    text: str = Field(min_length=1, max_length=4000,
                      description="The answer the visual goes with (display_text), already masked.")
    locale: str = Field("de-CH", description="Any spelling css_config resolves (gsw-BE, Bern, fr-CH ...). Dialects "
                                             "are written in Standard German (de-CH), like display_text.")
    form: Form = Field("auto", description="auto | chart | slides | bar | line | donut")
    question: str | None = Field(None, max_length=1000, description="The customer's question, masked (optional).")
    data: dict[str, Any] | list[Any] | None = Field(
        None, description="Computed numbers (calculator, /v1/timeline). With `text`, the ONLY source of amounts.")
    hint: str | None = Field(None, max_length=300,
                             description='What to show, in a few words, e.g. "Franchise 300 vs 2500 bei CHF 2000".')
    sources: list[Source] = Field(default_factory=list, max_length=10,
                                  description="The answer's citations; the first 3 are put on the visual.")
    max_slides: int = Field(5, ge=1, le=6, description="Upper bound for a slide deck.")
    session_id: str | None = Field(None, max_length=128, description="Groups the Apertus calls in the gateway logs.")


class ReviewIssue(BaseModel):
    path: str
    verdict: str
    problem: str


class Review(BaseModel):
    """The guard's verdict on one attempt (guard.py: rules, then a larger Apertus model)."""

    verdict: str = Field(description="PASS | UNSUPPORTED | MEDICAL_REFER | PII_HANDOVER | REFUSE | DISCLOSE | "
                                     "REDIRECT | HANDOVER (could not check)")
    rule: str = Field(description="what decided: a rule in code, apertus, or why it did not run")
    model: str | None = None
    llm_checked: bool = False
    issues: list[ReviewIssue] = Field(default_factory=list)
    ms: int = 0


class Attempt(BaseModel):
    n: int
    ms: int
    errors: list[str] = Field(default_factory=list, description="Why this attempt was rejected (empty: accepted).")
    dropped: list[str] = Field(default_factory=list, description="Bullets or points removed in code because they "
                                                                 "were copied from a reference example (no repair "
                                                                 "round needed).")
    review: Review | None = Field(None, description="The guard's verdict, when the checks in code passed.")


class VisualTrace(BaseModel):
    model: str | None = None
    review_model: str | None = Field(None, description="The guard's model (larger than the writer), or null when "
                                                       "the review is off.")
    prompt_version: str | None = None
    attempts: list[Attempt] = Field(default_factory=list)
    ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    request_ids: list[str] = Field(default_factory=list, description="Keera X-Request-Id of each Apertus call.")
    cached: bool = Field(False, description="The same request was answered before: no Apertus call this time.")


class VisualResult(BaseModel):
    """`visual` is valid (schema + one value per category + numbers from the input) or null. Never partly valid."""

    ok: bool
    visual: dict[str, Any] | None = Field(None, description="The Visual JSON: pass it to renderVisual(el, visual).")
    form: Produced | None = Field(None, description="What was made: bar | line | donut | slides.")
    locale: str | None = Field(None, description="The locale the visual is written in (de-CH for every gsw-*).")
    reason: Reason | None = None
    errors: list[str] = Field(default_factory=list)
    review: Review | None = Field(None, description="The last review (null when the review is off or never ran).")
    trace: VisualTrace = Field(default_factory=VisualTrace)


class ReviewRequest(BaseModel):
    """POST /v1/visual/review: the guard alone, on a visual made elsewhere (or stored)."""

    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=4000, description="The answer the visual goes with: the source of "
                                                                   "truth.")
    visual: dict[str, Any] = Field(description="The Visual JSON to check.")
    question: str | None = Field(None, max_length=1000)
    locale: str | None = Field(None, description="Any spelling; the written language is what counts.")


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visual: Any = Field(description="Any JSON: checked exactly as the UI checks it before drawing.")
    form: Form = "auto"


class ValidateResult(BaseModel):
    ok: bool
    form: Produced | None = None
    errors: list[str] = Field(default_factory=list)


class FormInfo(BaseModel):
    id: Form
    kind: Literal["chart", "slides", "any"]
    good_for: str
    needs_numbers: bool


FORMS: tuple[FormInfo, ...] = (
    FormInfo(id="auto", kind="any", needs_numbers=False,
             good_for="Let Apertus pick from the shape of the numbers (no numbers: slides)."),
    FormInfo(id="chart", kind="chart", needs_numbers=True, good_for="Any chart; Apertus picks bar, line or donut."),
    FormInfo(id="bar", kind="chart", needs_numbers=True,
             good_for="One amount per option: franchises, years, models (stacked: parts of a total)."),
    FormInfo(id="line", kind="chart", needs_numbers=True,
             good_for="An amount through time: the year so far, bill after bill, against the cap."),
    FormInfo(id="donut", kind="chart", needs_numbers=True,
             good_for="One total split into 2-5 parts: who pays which part of a bill."),
    FormInfo(id="slides", kind="slides", needs_numbers=False,
             good_for="A process, a rule or a choice in 1-6 slides (steps, bullets, compare, stat, chart)."),
)
