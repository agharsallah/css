"""extra_generation: one educational visual (a chart or a few slides) for an answer, written by Apertus.

    from extra_generation import VisualGenerator, VisualRequest
    result = VisualGenerator.from_env().generate(VisualRequest(text="...", form="bar", data={...}))
    result.visual      # Visual JSON (schema/visual.schema.json) for renderVisual(el, json), or None

Over HTTP: `extra-generation serve` (port 8045), and extra_generation.client.VisualService from another module.
Files: models (the contract) · prompts (prompts/*.md) · generator (the Apertus call) · validate (the UI's check)
· grounding (numbers from the input only) · guard (a larger Apertus model checks the texts) · guard_eval
(scores the guard on guard/cases.jsonl) · api · client · settings. See README.md and docs/.
"""

from .generator import VisualGenerator, written_locale
from .grounding import allowed_numbers, grounding_errors
from .guard import VisualGuard, visual_texts
from .models import (
    FORMS,
    Form,
    Review,
    ReviewIssue,
    ValidateRequest,
    ValidateResult,
    VisualRequest,
    VisualResult,
    VisualTrace,
)
from .prompts import PromptLibrary
from .settings import Settings
from .validate import form_errors, form_of, validate_visual

__all__ = [
    "FORMS",
    "Form",
    "PromptLibrary",
    "Review",
    "ReviewIssue",
    "Settings",
    "ValidateRequest",
    "ValidateResult",
    "VisualGenerator",
    "VisualGuard",
    "VisualRequest",
    "VisualResult",
    "VisualTrace",
    "allowed_numbers",
    "form_errors",
    "form_of",
    "grounding_errors",
    "validate_visual",
    "visual_texts",
    "written_locale",
]
