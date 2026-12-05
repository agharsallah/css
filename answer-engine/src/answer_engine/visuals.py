"""When an answer gets a visual (a chart or a few slides, drawn by extra_generation): the decision, never the drawing.

The Brain only decides. Its result carries a `VisualPlan` (form, hint, the calculator's numbers) or none, and never
waits for a picture: the orchestrator offers the plan to the UI, which asks for the visual (POST /v1/visual) once the
answer is on screen, while the voice speaks. The plan costs no model call of its own: the compose model proposes in
the JSON it writes anyway (`visual`, prompts/visual.md), and code decides.

Who proposes (first match wins):

    calculation  CALCULATE whose calculator result splits the bill (the customer and the insurer both pay a part):
                 a donut from the calculator's numbers. Two calculations for different franchises in one turn
                 (a what-if): a bar per franchise.
    model        the compose model proposed `bar`, `line`, `donut` or `slides` with a hint
    asked        the customer asked to see it (config/visual.yaml `cues`): `auto`, extra_generation picks the form

Code vetoes (config/engine.yaml `visual:`), in this order:

    disabled · a behaviour not in `behaviours` (CLARIFY and HANDOVER never get one; templates never reach here)
    a chart with fewer than `min_chart_amounts` numbers to draw · slides for an answer under `min_slides_words`
    and, unless the customer asked: the same visual as the last one (`repeat`), a deck within
    `slides_cooldown_turns` turns of the last deck (`cooldown`), `max_per_session` visuals already (`session_limit`)

Every decision, offered or not, is one trace step (`visual_plan`: offered, form, rule or the veto, asked, proposed),
so `answer-engine eval-visual` can score when visuals are offered and when they should not be.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .models import AnswerResult, VisualPlan
from .settings import VisualSettings
from .textutil import numbers

CHART_FORMS = ("bar", "line", "donut")
MODEL_FORMS = (*CHART_FORMS, "slides")
SLIM_KEYS = ("bill", "franchise", "franchise_part", "co_payment", "hospital_contribution", "customer", "insurer")
MARKER = re.compile(r"\s*\[\d+\]")
MEMO_KEEP = 20  # visuals remembered per session (what the limits look at; keep above max_per_session)


@dataclass(frozen=True)
class VisualRules:
    """config/visual.yaml: the cues that ask for a picture, and the hints sent with the calculator's numbers."""

    cues: dict[str, tuple[re.Pattern[str], ...]]
    hints: dict[str, dict[str, str]]

    def asked(self, language: str, texts: list[str]) -> bool:
        patterns = self.cues.get(language, ())
        text = " ".join(t for t in texts if t).lower()
        return any(p.search(text) for p in patterns)

    def hint(self, kind: str, language: str) -> str | None:
        by_language = self.hints.get(kind, {})
        return by_language.get(language) or by_language.get("de")


@lru_cache(maxsize=4)
def load_visual_rules(path: Path) -> VisualRules:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    cues = {lang: tuple(re.compile(r"(?<!\w)" + re.escape(str(c).lower())) for c in words)
            for lang, words in (data.get("cues") or {}).items()}
    return VisualRules(cues=cues, hints=data.get("hints") or {})


@dataclass(frozen=True)
class VisualDecision:
    plan: VisualPlan | None
    reason: str  # the rule that offered it, or the veto: disabled, behaviour, not_needed, too_few_amounts, ...
    asked: bool = False
    proposed: str | None = None  # the form the compose model proposed, if any

    def detail(self) -> dict[str, Any]:
        """The trace step's detail: names and forms only, never text."""
        return {"offered": self.plan is not None, "form": self.plan.form if self.plan else None,
                "rule": self.plan.rule if self.plan else None, "reason": self.reason, "asked": self.asked,
                "proposed": self.proposed, "data": bool(self.plan and self.plan.data)}


def proposal_of(raw: Any) -> tuple[str | None, str | None]:
    """The compose model's `visual` field -> (form, hint), leniently: anything else is no proposal."""
    if isinstance(raw, str):
        raw = {"form": raw}
    if not isinstance(raw, dict):
        return None, None
    form = str(raw.get("form") or "").strip().lower()
    if form not in MODEL_FORMS:
        return None, None
    hint = raw.get("hint")
    hint = " ".join(str(hint).split())[:300] if isinstance(hint, str) and hint.strip() else None
    return form, hint


def slim(calculation: dict[str, Any]) -> dict[str, Any]:
    """The calculator's numbers a picture may need (no codes, no caps, no zero hospital contribution)."""
    out = {k: calculation[k] for k in SLIM_KEYS if k in calculation}
    if not out.get("hospital_contribution"):
        out.pop("hospital_contribution", None)
    return out


def from_calculations(calculations: list[dict[str, Any]], rules: VisualRules,
                      language: str) -> tuple[str, Any, str | None] | None:
    """(form, data, hint) for the calculation rule, or None when the numbers make no picture."""
    if not calculations:
        return None
    bill = calculations[0].get("bill")
    by_franchise: dict[float, dict[str, Any]] = {}
    for c in calculations:
        if c.get("bill") == bill and c.get("franchise"):
            by_franchise.setdefault(c["franchise"], c)
    if len(by_franchise) >= 2:  # a what-if: the same bill under two or more franchises
        rows = [{"franchise": f, "customer": c["customer"], "insurer": c["insurer"]}
                for f, c in sorted(by_franchise.items())]
        return "bar", {"bill": bill, "by_franchise": rows}, rules.hint("comparison", language)
    first = calculations[0]
    if float(first.get("customer") or 0) > 0 and float(first.get("insurer") or 0) > 0:
        return "donut", slim(first), rules.hint("calculation", language)
    return None  # one side pays everything: a one-slice donut explains nothing


def memo_key(plan: VisualPlan) -> str:
    what = plan.data if plan.data is not None else (plan.hint or "").lower()
    return f"{plan.form}:{json.dumps(what, sort_keys=True, ensure_ascii=False)}"


def decide(settings: VisualSettings, rules: VisualRules, *, behaviour: str, language: str, display_text: str,
           calculations: list[dict[str, Any]], proposal: Any, texts: list[str],
           history: list[dict[str, Any]], turn: int) -> VisualDecision:
    """Offer a visual for this answer, or say why not. Pure: no model call, no I/O."""
    form, hint = proposal_of(proposal) if settings.model_proposals else (None, None)
    asked = settings.asked and rules.asked(language, texts)
    if not settings.enabled:
        return VisualDecision(None, "disabled", asked, form)
    if behaviour not in settings.behaviours:
        return VisualDecision(None, "behaviour", asked, form)

    plan: VisualPlan | None = None
    calc = from_calculations(calculations, rules, language) if settings.calculation else None
    if calc is not None:
        plan = VisualPlan(form=calc[0], rule="calculation", data=calc[1], hint=calc[2])
    elif form is not None:
        data = slim(calculations[0]) if calculations else None
        plan = VisualPlan(form=form, rule="model", hint=hint, data=data)
    elif asked:
        plan = VisualPlan(form="auto", rule="asked", hint=hint,
                          data=slim(calculations[0]) if calculations else None)
    if plan is None:
        return VisualDecision(None, "not_needed", asked, form)

    if plan.form in CHART_FORMS and plan.data is None:
        amounts = {n.value for n in numbers(display_text) if n.kind in ("amount", "percent")}
        if len(amounts) < settings.min_chart_amounts:
            return VisualDecision(None, "too_few_amounts", asked, form)
    if plan.form == "slides" and not asked and len(display_text.split()) < settings.min_slides_words:
        return VisualDecision(None, "too_short", asked, form)

    if not asked:  # the session limits keep it from becoming wallpaper; an explicit ask always gets through
        if history and history[-1].get("key") == memo_key(plan):
            return VisualDecision(None, "repeat", asked, form)
        if plan.form == "slides" and any(m.get("form") == "slides" and turn - int(m.get("turn", -99))
                                         <= settings.slides_cooldown_turns for m in history):
            return VisualDecision(None, "cooldown", asked, form)
        if len(history) >= settings.max_per_session:
            return VisualDecision(None, "session_limit", asked, form)
    return VisualDecision(plan, "asked" if asked and plan.rule == "asked" else plan.rule, asked, form)


def remember(history: list[dict[str, Any]], plan: VisualPlan, turn: int) -> None:
    """Note an offered visual in the session (what the limits look at); the oldest notes are dropped."""
    history.append({"turn": turn, "form": plan.form, "key": memo_key(plan)})
    del history[:-MEMO_KEEP]


def visual_request(result: AnswerResult, session_id: str | None = None) -> dict[str, Any] | None:
    """extra_generation's VisualRequest for an answer's plan (None: no plan). The orchestrator builds the same body
    (orchestrator/visuals.py): the answer's display_text without citation markers, its locale, the plan, and the
    first three https citations as the visual's sources."""
    plan = result.visual
    if plan is None:
        return None
    sources = [{"title": c.title[:60], "url": c.url} for c in result.citations
               if c.title.strip() and c.url.startswith("https://")][:3]
    body = {"text": MARKER.sub("", result.display_text).strip(), "locale": result.locale, "form": plan.form,
            "question": plan.question, "hint": plan.hint, "data": plan.data, "sources": sources,
            "session_id": session_id}
    return {k: v for k, v in body.items() if v not in (None, [])}
