"""Text -> Apertus -> Visual JSON -> checked. The one place that calls the LLM.

    gen = VisualGenerator.from_env()
    result = gen.generate(VisualRequest(text="...", form="donut", data={...}))
    result.visual        # valid Visual JSON for renderVisual(el, json), or None (result.reason says why)

One generation:
1. the input is checked first: a chart without at least two numbers to draw is refused without an Apertus call;
2. the system prompt for the requested form (prompts/manifest.yaml) and the user message go to Apertus, JSON mode;
3. the answer is parsed and normalised (version, locale and sources are set by us, never by the model);
4. it is checked exactly like the UI checks it (validate.py), against the requested form, and every drawn number
   against the input (grounding.py);
5. a visual that passes the code checks is checked by the GUARD (guard.py): rules, then a different, larger Apertus
   model reads every text next to the answer (8B writes, 70B judges);
6. if anything fails, the errors or the guard's issues go back to the writer ("repair") with the rejected JSON in
   the conversation, up to EXTRA_GEN_MAX_ATTEMPTS, and no new round once EXTRA_GEN_DEADLINE has passed;
7. still invalid or still flagged, or the guard could not run: no visual (fail closed). The answer never waits
   for or depends on a visual.

Speed: the code checks run first (no judge call for a visual code already rejects); a request seen before is
answered from memory (EXTRA_GEN_CACHE); the guard keeps its verdicts too; short timeouts, one gateway retry.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from apertus_client import (
    ApertusClient,
    ApertusError,
    ApertusSettings,
    ResponseError,
    assistant,
    extract_json,
    system,
    user,
)
from css_config import locales

from . import templates
from .grounding import allowed_numbers, count_numbers, grounding_errors, listed
from .guard import GuardPrompt, Reviewer, VisualGuard
from .models import CHART_FORMS, Attempt, Review, VisualRequest, VisualResult, VisualTrace
from .prompts import PromptLibrary
from .settings import Settings
from .validate import LIMITS, form_errors, form_of, validate_visual

log = logging.getLogger("extra_generation")

# How each written language is named in the prompt, and its formal "you".
LANGUAGES = {
    "de": ("Swiss Standard German (no ß: write ss)", "Sie"),
    "fr": ("French as written in Switzerland", "vous"),
    "it": ("Italian as written in Switzerland", "Lei"),
    "en": ("English", "you"),
}


@dataclass(frozen=True)
class WrittenLocale:
    code: str  # the locale the visual's texts are in: de-CH for every gsw-* (like display_text)
    language: str


def written_locale(value: str | None) -> WrittenLocale:
    code = locales.resolve(value) or "de-CH"
    loc = locales.get(code)
    if loc.kind == "sign":  # sign language in: the visual is read, in the written language
        code = locales.for_language(loc.language) or "de-CH"
        loc = locales.get(code)
    if loc.is_dialect:  # gsw-* (and gsw from for_language("de")): written in Standard German
        code = loc.safe_fallback or "de-CH"
        loc = locales.get(code)
    return WrittenLocale(code=code, language=loc.language if loc.language in LANGUAGES else "de")


def _make(form: str, max_slides: int) -> str:
    if form == "auto":
        return f'the ONE visual that explains the answer best: a chart (bar, line or donut) or slides (at most ' \
               f'{max_slides}).'
    if form == "chart":
        return 'a chart ("kind": "chart"); pick "bar", "line" or "donut" from the shape of the numbers.'
    if form == "slides":
        return f'a slide deck ("kind": "slides") of at most {max_slides} slides.'
    return f'a {form} chart ("kind": "chart", "chart": {{"type": "{form}", ...}}).'


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w%']+", " ", text.lower()).split())


def _texts(value: Any, path: str = "$") -> list[tuple[str, str]]:
    """(path, text) of every string in a visual, codes left out."""
    if isinstance(value, dict):
        return [t for k, v in value.items() if k not in ("kind", "locale", "layout", "type", "unit", "url")
                for t in _texts(v, f"{path}.{k}")]
    if isinstance(value, list):
        return [t for i, v in enumerate(value) for t in _texts(v, f"{path}[{i}]")]
    return [(path, value)] if isinstance(value, str) else []


def _unwrap(data: Any) -> Any:
    """{"visual": {...}} or [{...}] -> {...}: tolerated wrappers around the one object we asked for."""
    if isinstance(data, list) and len(data) == 1:
        data = data[0]
    if isinstance(data, dict) and "kind" not in data and len(data) == 1:
        (only,) = data.values()
        if isinstance(only, dict) and "kind" in only:
            return only
    return data


class VisualGenerator:
    def __init__(self, client: ApertusClient, settings: Settings | None = None,
                 prompts: PromptLibrary | None = None, reviewer: Reviewer | None = None):
        """reviewer: the guard (None: no review, whatever settings.review says)."""
        self.client = client
        self.settings = settings or Settings()
        self.prompts = prompts or PromptLibrary.load()
        self.reviewer = reviewer
        self._results: OrderedDict[str, VisualResult] = OrderedDict()
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls, settings: Settings | None = None) -> VisualGenerator:
        settings = settings or Settings.from_env()
        base = dataclasses.replace(ApertusSettings.from_env(), model=settings.model, max_retries=settings.retries)
        client = ApertusClient(dataclasses.replace(base, timeout=settings.timeout))
        reviewer = None
        if settings.review == "apertus":  # its own client: the judge's own, shorter timeout
            judge = ApertusClient(dataclasses.replace(base, model=settings.review_model,
                                                      timeout=settings.review_timeout))
            prompt = GuardPrompt.load(settings.review_prompt) if settings.review_prompt else None
            reviewer = VisualGuard(judge, model=settings.review_model, prompt=prompt)
        return cls(client, settings, reviewer=reviewer)

    def warm(self) -> None:
        """Open the HTTPS connections now (GET /models), so the first visual does not pay the handshakes."""
        clients = [self.client, getattr(self.reviewer, "client", None)]
        for client in clients:
            if client is not None and client.configured:
                try:
                    client.list_models()
                except Exception as exc:  # a cold first call is all it costs
                    log.info("warm-up skipped: %s", type(exc).__name__)

    # ---------- the prompt ----------

    def context(self, request: VisualRequest) -> dict[str, Any]:
        loc = written_locale(request.locale)
        name, formal = LANGUAGES[loc.language]
        kind = "chart" if request.form in ("chart", *CHART_FORMS) else "slides" if request.form == "slides" else None
        return {
            "form": request.form, "kind": kind, "chart_type": request.form if request.form in CHART_FORMS else None,
            "written_locale": loc.code, "language_name": name, "formal_you": formal,
            "limits": LIMITS, "max_slides": request.max_slides, "make": _make(request.form, request.max_slides),
            "text": request.text.strip(), "question": (request.question or "").strip() or None,
            "hint": (request.hint or "").strip() or None,
            "data_json": json.dumps(request.data, ensure_ascii=False, indent=1) if request.data else None,
            "numbers": listed(allowed_numbers(request)),
        }

    def messages(self, request: VisualRequest) -> tuple[list[dict[str, Any]], str]:
        """The first request's messages and the prompt version (also what `extra-generation prompt` prints)."""
        ctx = self.context(request)
        system_text, version = self.prompts.system(request.form, ctx)
        return [system(system_text), user(self.prompts.user(ctx))], version

    # ---------- checks ----------

    def check(self, visual: Any, request: VisualRequest) -> list[str]:
        """Everything that stops this JSON from being shown for this request ([] = show it)."""
        errors = validate_visual(visual) + form_errors(visual, request.form, request.max_slides)
        errors += self.copied_errors(visual, request)
        if self.settings.grounding == "strict":
            errors += grounding_errors(visual, allowed_numbers(request))
        return errors

    def _copied(self, text: str, answer: str) -> bool:
        key = _norm(text)
        # generic sentences only: one with an amount is checked by grounding, and may match on the same numbers
        generic = len(key) >= 40 and not re.search(r"\d", text)
        return generic and key in self.prompts.example_texts() and key not in answer

    def drop_copied(self, visual: Any, request: VisualRequest) -> list[str]:
        """Remove copied bullets and points in code when their list keeps at least one item: cheaper than a repair
        round (~3 s), and what the repair would do anyway. Returns the removed paths."""
        if not isinstance(visual, dict):
            return []
        answer = _norm(f"{request.text} {request.question or ''}")
        dropped: list[str] = []
        for i, slide in enumerate(visual.get("slides") or []):
            if not isinstance(slide, dict):
                continue
            lists = [(f"$.slides[{i}].bullets", slide, "bullets")]
            lists += [(f"$.slides[{i}].{side}.points", slide[side], "points") for side in ("left", "right")
                      if isinstance(slide.get(side), dict)]
            for path, owner, field_name in lists:
                items = owner.get(field_name)
                if not isinstance(items, list):
                    continue
                keep = [x for x in items if not (isinstance(x, str) and self._copied(x, answer))]
                if keep and len(keep) < len(items):
                    dropped += [f"{path}[{j}]" for j, x in enumerate(items) if x not in keep]
                    owner[field_name] = keep
        return dropped

    def copied_errors(self, visual: Any, request: VisualRequest) -> list[str]:
        """A generic sentence (no amount, 40+ characters) taken word for word from a reference example and not said
        by the answer: the model copied it. Seen with 8B, which copied the reference deck's "Gut zu wissen" tips
        into unrelated decks."""
        answer = _norm(f"{request.text} {request.question or ''}")
        errors = []
        for path, text in _texts(visual):
            if self._copied(text, answer):
                errors.append(f"{path}: copied from the reference example, not from the answer: write only what "
                              "the ANSWER says, or remove it")
        return errors

    def normalise(self, data: Any, request: VisualRequest, locale: str) -> Any:
        """What we decide, not the model: version, locale, and the sources (the answer's citations)."""
        data = _unwrap(data)
        if not isinstance(data, dict):
            return data
        data["version"] = 1
        data["locale"] = locale
        data.pop("sources", None)
        if request.sources:
            data["sources"] = [s.model_dump() for s in request.sources[:3]]
        return data

    # ---------- one generation ----------

    def _cache_key(self, request: VisualRequest) -> str:
        reviewer = getattr(self.reviewer, "model", None), getattr(getattr(self.reviewer, "prompt", None), "sha", None)
        return json.dumps([request.model_dump(mode="json", exclude={"session_id"}), self.settings.model, reviewer,
                           self.prompts.version], sort_keys=True, ensure_ascii=False)

    def generate(self, request: VisualRequest) -> VisualResult:
        """One visual, or the reason there is none. A request seen before is answered from memory."""
        key = self._cache_key(request) if self.settings.cache else ""
        if key:
            with self._lock:
                hit = self._results.get(key)
                if hit is not None:
                    self._results.move_to_end(key)
            if hit is not None:
                result = hit.model_copy(deep=True)
                result.trace.cached, result.trace.ms, result.trace.request_ids = True, 0, []
                return result
        result = self._generate(request)
        # only final answers are kept: an outage (llm_unavailable, review_unavailable...) is tried again next time
        if key and (result.ok or result.reason in ("no_numbers", "invalid", "rejected_by_review")):
            with self._lock:
                self._results[key] = result
                while len(self._results) > self.settings.cache:
                    self._results.popitem(last=False)
        return result

    def _generate(self, request: VisualRequest) -> VisualResult:
        started = time.perf_counter()
        loc = written_locale(request.locale)
        trace = VisualTrace(model=self.settings.model)
        last_review: Review | None = None

        def done(**kwargs: Any) -> VisualResult:
            trace.ms = int((time.perf_counter() - started) * 1000)
            return VisualResult(locale=loc.code, trace=trace, review=last_review, **kwargs)

        if request.form in ("chart", *CHART_FORMS) and count_numbers(request) < 2:
            return done(ok=False, reason="no_numbers",
                        errors=["a chart needs at least two numbers in `text` or `data`; ask for slides instead"])
        if self.settings.templates and (built := templates.build(request, loc.language)) is not None:
            # the calculator's numbers: filled into reviewed texts (templates.py), checked like a written visual
            visual = self.normalise(built, request, loc.code)
            errors = self.check(visual, request)
            if not errors:
                trace.model, trace.review_model, trace.prompt_version = "template", None, templates.version()
                trace.attempts.append(Attempt(n=1, ms=int((time.perf_counter() - started) * 1000)))
                return done(ok=True, visual=visual, form=form_of(visual))
            log.warning("visual: the template failed its checks, the model writes it: %s", errors[:3])
        if not self.client.configured:
            return done(ok=False, reason="not_configured", errors=["LLM_API_KEY is not set"])

        messages, trace.prompt_version = self.messages(request)
        errors: list[str] = []
        reason = "invalid"
        for n in range(1, self.settings.max_attempts + 1):
            t0 = time.perf_counter()
            last = trace.attempts[-1].ms / 1000 if trace.attempts else 0.0
            if n > 1 and t0 - started + last > self.settings.deadline:  # another round would end past the deadline
                errors = [*errors, f"$: no repair round {n}: EXTRA_GEN_DEADLINE ({self.settings.deadline:g} s) "
                                   "would be passed"]
                log.info("visual: stopped before attempt %d (deadline)", n)
                break
            try:
                response = self.client.complete(messages, model=self.settings.model,
                                                temperature=self.settings.temperature,
                                                max_tokens=self.settings.max_tokens, json_mode=self.settings.json_mode,
                                                session=request.session_id)
            except ApertusError as exc:
                trace.attempts.append(Attempt(n=n, ms=int((time.perf_counter() - t0) * 1000), errors=[str(exc)]))
                log.warning("visual: Apertus failed on attempt %d: %s", n, type(exc).__name__)
                return done(ok=False, reason="llm_unavailable", errors=[str(exc)])
            trace.prompt_tokens += response.usage.prompt_tokens
            trace.completion_tokens += response.usage.completion_tokens
            if response.meta.request_id:
                trace.request_ids.append(response.meta.request_id)
            dropped: list[str] = []
            try:
                visual = self.normalise(extract_json(response.content), request, loc.code)
                dropped = self.drop_copied(visual, request)
                errors = self.check(visual, request)
            except ResponseError as exc:
                visual, errors = None, [f"$: {exc} (send one JSON object, nothing else)"]
            if response.truncated:
                errors.append(f"$: the answer was cut off at {self.settings.max_tokens} tokens: make it shorter")
            attempt = Attempt(n=n, ms=0, errors=errors, dropped=dropped)
            trace.attempts.append(attempt)
            reason = "invalid"
            if not errors and self.reviewer is not None:
                last_review = attempt.review = self.reviewer.review(
                    answer=request.text, visual=visual, question=request.question,
                    lang=loc.language, trace_id=request.session_id)
                trace.review_model = last_review.model or trace.review_model
                if last_review.verdict == "HANDOVER":  # the review did not run: fail closed, no repair can help
                    attempt.ms = int((time.perf_counter() - t0) * 1000)
                    return done(ok=False, reason="review_unavailable",
                                errors=[f"{i.path}: {i.problem}" for i in last_review.issues] or ["review failed"])
                if last_review.verdict != "PASS":
                    errors = attempt.errors = [f"{i.path}: {i.verdict}: {i.problem}" for i in last_review.issues]
                    reason = "rejected_by_review"
            attempt.ms = int((time.perf_counter() - t0) * 1000)
            if not errors:
                return done(ok=True, visual=visual, form=form_of(visual))
            log.info("visual: attempt %d rejected (%d errors, %s)", n, len(errors), reason)
            messages = [*messages, assistant(response.content),
                        user(self.prompts.repair(errors[:15], has_data=request.data is not None, form=request.form))]
        return done(ok=False, reason=reason, errors=errors)  # type: ignore[arg-type]
