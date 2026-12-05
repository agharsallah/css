"""AnswerEngine: the Brain. One call = one customer turn.

    engine = AnswerEngine.from_settings()
    result = engine.answer(AnswerRequest(text="Franchise 300, Rechnung 1000 Franken: was zahle ich?",
                                         locale="gsw-BS", session_id="call-42"))
    result.speech_text, result.display_text, result.citations

Pipeline (README.md has the diagram):
  0. guard verdict not PASS -> localized template, no generation
  1. load session memory
  2. understand (8B, JSON): standalone question, behaviour hint, slots, search queries
  3. prefetch retrieval (deterministic) + calculator (deterministic) when the slots allow it
  4. compose (70B, tools, JSON) -> display_text + speech_text; 4b. dialect rendering for gsw-* (checked)
  5. deterministic checks -> one repair round -> fail closed (handover template)
  6. update memory
Any Apertus or knowledge-api failure -> the localized "cannot answer reliably" template, never an ungrounded answer.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from apertus_client import ApertusClient, ApertusError, ApertusSettings
from css_config import glossary, responses

from . import calculator as calc
from .budget import Budgeter
from .checks import (
    CheckContext,
    ComposedAnswer,
    check_dialect,
    check_dialect_wording,
    fact_violation,
    fact_violations,
    hard_failures,
    load_dialect_markers,
    load_fact_rules,
    load_rules,
    parse_answer,
    run_checks,
    unsupported_numbers,
)
from .evidence import Evidence, ToolFailed, ToolLog, TracedToolbox, build_tools, page_ids
from .knowledge import FallbackKnowledge, HttpKnowledge, Knowledge, KnowledgeError, StaticKnowledge
from .locale import LocaleContext
from .locale import resolve as resolve_locale
from .memory import CitedSource, MemoryStore, SessionState, Turn, make_store
from .models import (
    AnswerRequest,
    AnswerResult,
    CheckResult,
    DialectRequest,
    DialectResult,
    NextStep,
    ResponseStyle,
    Trace,
    TraceStep,
)
from .prompts import PromptLibrary
from .settings import Settings, get_settings
from .steps import (
    StepRunner,
    Understanding,
    compose,
    compose_content,
    compose_prompt,
    memory_block,
    render_dialect,
    repair,
    summarize,
    understand,
)
from .textutil import (
    clean_display,
    drop_restatements,
    drop_sentences_where,
    load_speech_rules,
    money,
    number_values,
    numbers,
    remap_citations,
    to_speech,
    trim_speech,
)
from .visuals import VisualPlan, decide, load_visual_rules, remember

log = logging.getLogger("answer_engine")


def protected_terms() -> list[str]:
    """Terms the dialect voice must keep as written: insurance terms that are also amount labels (css_config)."""
    return sorted(set(glossary.amount_labels("de")) & glossary.terms("de"))


@dataclass
class _CheckInputs:
    """What the checks of one turn compare against."""

    evidence: Evidence
    tool_log: ToolLog
    slots: dict[str, Any]
    request: AnswerRequest
    state: SessionState
    language: str
    result_sentence: dict[str, Any] | None = None


class SessionLocks:
    """One lock per conversation: the turns of one session run one after the other (a turn loads the memory, then
    saves it; two at once would lose one), turns of different sessions run in parallel. Locks are dropped when
    no turn holds or waits for them."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, tuple[threading.Lock, list[int]]] = {}

    @contextmanager
    def hold(self, session_id: str | None) -> Iterator[None]:
        if not session_id:
            yield
            return
        with self._guard:
            lock, users = self._locks.setdefault(session_id, (threading.Lock(), [0]))
            users[0] += 1
        try:
            with lock:
                yield
        finally:
            with self._guard:
                users[0] -= 1
                if users[0] == 0:
                    self._locks.pop(session_id, None)

    def __len__(self) -> int:
        with self._guard:
            return len(self._locks)


@dataclass
class _Turn:
    """Working state of one request."""

    request: AnswerRequest
    loc: LocaleContext
    state: SessionState
    run: StepRunner
    started: float


class AnswerEngine:
    def __init__(self, settings: Settings, *, client: ApertusClient, knowledge: Knowledge | None,
                 store: MemoryStore, prompts: PromptLibrary | None = None):
        self.settings = settings
        self.client = client
        self.knowledge = knowledge
        self.store = store
        self.prompts = prompts or PromptLibrary.load(settings.path(settings.prompts.manifest),
                                                     settings.path(settings.prompts.fewshot_file))
        self.budget = Budgeter(settings.budget.chars_per_token)
        self.params = calc.load_params(settings.path(settings.calculator.params_file), settings.calculator.year)
        self.rules = load_rules(settings.path(settings.checks.rules_file))
        self.fact_rules = load_fact_rules(settings.path(settings.checks.fact_rules_file))
        self.speech_rules = load_speech_rules(settings.path(settings.checks.speech_file))
        self.dialect_markers = load_dialect_markers(settings.path(settings.checks.dialect_markers_file))
        self.protected_terms = protected_terms()
        self.visual_rules = load_visual_rules(settings.path(settings.visual.cues_file))
        self.sessions = SessionLocks()

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> AnswerEngine:
        settings = settings or get_settings()
        base = ApertusSettings.from_env()
        client = ApertusClient(ApertusSettings(model=base.model, base_url=base.base_url, api_key=base.api_key,
                                               timeout=settings.timeouts.llm_seconds, max_retries=base.max_retries))
        store = make_store(settings.memory.backend, ttl_seconds=settings.memory.ttl_seconds,
                           max_sessions=settings.memory.max_sessions,
                           sqlite_path=settings.path(settings.memory.sqlite_path))
        return cls(settings, client=client, knowledge=make_knowledge(settings), store=store)

    # ---------- the one public call ----------

    def answer(self, request: AnswerRequest) -> AnswerResult:
        with self.sessions.hold(request.session_id):  # one turn per conversation at a time
            return self._answer(request)

    def _answer(self, request: AnswerRequest) -> AnswerResult:
        started = time.perf_counter()
        loc = resolve_locale(request.locale, self.settings.locale.default)
        trace = Trace(trace_id=request.trace_id or uuid.uuid4().hex[:12])
        session_id = request.session_id
        state = self.store.load(session_id) if session_id else SessionState(session_id="")
        run = StepRunner(self.client, self.settings, self.prompts, trace, self.budget, session=session_id,
                         started=started)
        turn = _Turn(request, loc, state, run, started)
        if not loc.resolved:
            trace.steps.append(TraceStep(name="locale", ok=False, detail={"fallback": loc.code}))

        guard = request.guard
        if guard and guard.verdict != "PASS":
            result = self._template(turn, guard.verdict, label=guard.verdict,
                                    emergency_number=guard.emergency_number or "144")
            return self._finish(turn, result)
        try:
            result = self._pipeline(turn)
        except (ApertusError, KnowledgeError, ToolFailed) as exc:
            log.warning("fail closed: %s", type(exc).__name__)
            trace.fail_reason = f"{type(exc).__name__}"
            result = self._template(turn, "error", label="HANDOVER")
        return self._finish(turn, result)

    def forget(self, session_id: str) -> bool:
        return self.store.delete(session_id)

    def render_speech(self, request: DialectRequest) -> DialectResult:
        """POST /v1/dialect: an answer's Standard German speech -> the same in `locale`'s dialect (step 4b alone, no
        memory). A standard locale, the unknown region or a failed rendering give the Standard German text back with
        the fallback locale, exactly as /v1/answer would have spoken it."""
        started = time.perf_counter()
        loc = resolve_locale(request.locale, self.settings.locale.default)
        trace = Trace(trace_id=request.trace_id or uuid.uuid4().hex[:12])
        run = StepRunner(self.client, self.settings, self.prompts, trace, self.budget, session=None, started=started)
        turn = _Turn(AnswerRequest(text=request.text, locale=loc.code, channel="voice", trace_id=trace.trace_id),
                     loc, SessionState(session_id=""), run, started)
        speech, speech_locale, checks = request.text, loc.written_locale, []
        if loc.is_dialect:
            try:
                speech, speech_locale, checks = self._dialect(turn, request.text)
            except ApertusError as exc:  # fail closed: the Standard German text, as for a failed rendering
                trace.fail_reason = type(exc).__name__
                checks = [CheckResult(name="dialect_fallback", ok=False, severity="soft",
                                      detail=f"Apertus unavailable: speaking {loc.written_locale}")]
        trace.total_ms = int((time.perf_counter() - started) * 1000)
        return DialectResult(speech_text=speech, locale=loc.code, speech_locale_used=speech_locale, checks=checks,
                             trace=trace)

    # ---------- steps 2-5 ----------

    def _pipeline(self, turn: _Turn) -> AnswerResult:
        s, req, loc, state, run = self.settings, turn.request, turn.loc, turn.state, turn.run

        # 2. understand
        params_values = {self.params.co_payment_cap_adult, self.params.co_payment_cap_child,
                         self.params.co_payment_cap_multimed_adult,
                         *self.params.franchise_options_adult, *self.params.franchise_options_child}
        u = understand(run, req.text, state, loc.language, {float(v) for v in params_values})
        if u.additional_bill and state.last_calculation and u.slots.get("bill") is not None:
            # a further bill in the same year: what the earlier bills paid counts (code, not the model)
            u.slots.update(state.last_calculation["paid"])
        slots = dict(state.slots)
        slots.update(u.slots)

        # behaviour + deterministic calculator
        behaviour, missing, calculations = u.behaviour, [], []
        if behaviour in ("ANSWER", "CLARIFY") and _completes_pending_calculation(state, u.slots, slots):
            behaviour = "CALCULATE"  # the reply gave what our clarifying question asked for
        elif behaviour == "CLARIFY" and _gives_valid_calculator_input(self.params, state, u.slots, slots):
            behaviour = "CALCULATE"  # nothing missing, nothing impossible: no reason left to ask (code decides)
        elif behaviour in ("ANSWER", "GUIDE") and _continues_calculation(self.params, state, u, slots):
            behaviour = "CALCULATE"  # a what-if or a simpler wording of the calculation just made (code decides)
        paid_after = None
        if behaviour == "CALCULATE":
            missing = calc.missing_slots(slots)
            if missing:
                behaviour = "CLARIFY"
            else:
                with run.step("calculator", None, inputs=sorted(k for k in slots if k in calc.SLOT_TO_ARG),
                              additional_bill=u.additional_bill) as rec:
                    try:
                        calculations.append(calc.from_slots(self.params, slots).as_dict())
                        paid_after = _paid_after(slots, calculations[0])
                    except ValueError as exc:
                        rec.ok, rec.detail["error"] = False, str(exc)
                        behaviour, missing = "CLARIFY", ["valid amounts"]
        elif behaviour == "CLARIFY":
            missing = calc.missing_slots(slots)

        # 3. prefetch retrieval
        evidence = Evidence()
        if s.retrieval.enabled and self.knowledge is not None:  # always: grounding never depends on the model
            exclude = [c.id for c in state.cited if c.id] if s.retrieval.exclude_cited else []
            evidence.add(self._prefetch(run, u.queries, loc.language, exclude))
        run.trace.retrieved_ids = evidence.ids

        # 4. compose with tools (each call traced; a second failing call ends the turn: ToolFailed)
        tool_log = ToolLog(calculations=calculations)
        tools = TracedToolbox(
            build_tools(knowledge=self.knowledge if s.retrieval.enabled else None, evidence=evidence,
                        params=self.params, lang=loc.language, top_k=s.retrieval.top_k,
                        max_chars=s.retrieval.max_chars, budget=self.budget,
                        source_tokens=s.budget.evidence_tokens // 2, log=tool_log, enabled=s.compose.tools,
                        trace_id=run.trace.trace_id),
            tool_log, record=run.trace.steps.append, offset_ms=run.offset_ms,
            max_failures=s.compose.max_tool_failures)
        injection = bool(req.guard and req.guard.injection_suspected)
        dialect_name = loc.name if loc.is_dialect else None
        prompt_args = dict(behaviour=behaviour, language=loc.language, written_locale=loc.written_locale,
                           dialect_name=dialect_name, missing=missing, injection=injection,
                           visual=s.visual.enabled and s.visual.model_proposals)
        prompt = compose_prompt(run, "compose", **prompt_args)
        memory = memory_block(state, self.budget, s.budget.memory_tokens)

        def content() -> str:
            sources_budget = max(0, s.budget.compose_total_tokens - self.budget.tokens(prompt)
                                 - self.budget.tokens(memory) - 600)
            chosen = self.budget.fit_items([evidence.render([n]) for n in evidence.numbers],
                                           min(s.budget.evidence_tokens, sources_budget))
            return compose_content(memory=memory, slots=slots, sources="\n".join(chosen),
                                   calculations=tool_log.calculations, behaviour=behaviour, language=loc.language,
                                   missing=missing, simplify=u.simplify, question=u.standalone_question,
                                   original=req.text, result_sentence=result_sentence)

        result_sentence = None
        if behaviour == "CALCULATE" and calculations:
            result_sentence = self._result_sentence(calculations[0], loc.language)
        inputs = _CheckInputs(evidence, tool_log, slots, req, state, loc.language, result_sentence)

        raw, called = compose(run, prompt, content(), tools)
        run.trace.tool_calls += called

        # 5. checks -> deterministic fixes -> one repair round -> fail closed
        answer, results = self._check_and_fix(raw, inputs)
        rounds = 0
        while (answer is None or hard_failures(results)) and rounds < s.checks.repair_rounds:
            rounds += 1
            failed = [r for r in results if not r.ok and r.severity == "hard"]
            repair_prompt = compose_prompt(run, "repair", failed=failed, **prompt_args)
            raw = repair(run, repair_prompt, content(), raw)
            answer, results = self._check_and_fix(raw, inputs)
        if answer is None or hard_failures(results):
            run.trace.fail_reason = "checks_failed"
            result = self._template(turn, "checks_failed", label="HANDOVER")
            result.checks = results
            return result

        # speech is already TTS-friendly and within limits (see _check); now the dialect
        speech, speech_locale = answer.speech_text, loc.written_locale
        if loc.is_dialect and req.channel == "voice":  # typed or signed input is not spoken: no dialect call
            speech, speech_locale, dialect_checks = self._dialect(turn, speech)
            results += dialect_checks

        # one citation per page: the same URL under two numbers is merged into the first number
        first_by_url: dict[str, int] = {}
        mapping = {}
        for n in evidence.numbers:
            c = evidence.citation(n)
            mapping[n] = first_by_url.setdefault((c.url or c.id).split("#")[0], n)
        if any(k != v for k, v in mapping.items() if k in answer.citations):
            answer.display_text = remap_citations(answer.display_text, mapping)
        cited = sorted({mapping.get(n, n) for n in answer.citations})
        citations = [c for n in cited if (c := evidence.citation(n))]
        final_behaviour = answer.behaviour
        if final_behaviour == "CALCULATE" and not tool_log.calculations:
            final_behaviour = "ANSWER"  # no calculator result: it cannot be a calculation
        label = "SCOPE_HANDOVER" if final_behaviour == "HANDOVER" else final_behaviour
        next_step = NextStep.model_validate(_next_step(answer.next_step))
        state.merge_slots(u.slots)
        if paid_after is not None:
            state.last_calculation = {"paid": paid_after}
        state.remember_sources([CitedSource(id=c.id, content_id=c.content_id, title=c.title, url=c.url)
                                for c in citations], s.memory.max_cited)
        visual = self._plan_visual(turn, final_behaviour, answer, tool_log.calculations, u.standalone_question)
        return AnswerResult(
            behaviour=final_behaviour, label=label, speech_text=speech, display_text=answer.display_text,
            citations=citations, numbers=_numbers(answer.display_text, tool_log.calculations),
            follow_up_question=answer.follow_up_question if final_behaviour == "CLARIFY" else None,
            next_step=next_step, uncertainty=answer.uncertainty or None, language=loc.language, locale=loc.code,
            speech_locale_used=speech_locale, checks=results, session_id=req.session_id,
            speech_text_standard=answer.speech_text if req.channel == "voice" else None, visual=visual,
        )

    def _plan_visual(self, turn: _Turn, behaviour: str, answer: ComposedAnswer, calculations: list[dict[str, Any]],
                     question: str) -> VisualPlan | None:
        """Whether this answer gets a visual (visuals.py: code, no model call), traced as `visual_plan`. An offer is
        noted in the session, so the limits (repeat, cooldown, max per session) see it next turn."""
        started = time.perf_counter()
        state, number = turn.state, turn.state.summarized_turns + len(turn.state.turns)
        decision = decide(self.settings.visual, self.visual_rules, behaviour=behaviour, language=turn.loc.language,
                          display_text=answer.display_text, calculations=calculations, proposal=answer.visual,
                          texts=[turn.request.text, question], history=state.visuals, turn=number)
        plan = decision.plan
        if plan is not None:
            plan = plan.model_copy(update={"question": (question or turn.request.text)[:1000]})
            remember(state.visuals, plan, number)
        turn.run.trace.steps.append(TraceStep(name="visual_plan", start_ms=turn.run.offset_ms(started),
                                              ms=int((time.perf_counter() - started) * 1000),
                                              detail=decision.detail()))
        return plan

    def _prefetch(self, run: StepRunner, queries: list[str], lang: str, exclude: list[str]) -> list:
        s = self.settings.retrieval
        with run.step("retrieve", None, queries=len(queries), backend=s.backend) as rec:
            def one(q: str):
                return self.knowledge.search(q, lang=lang, top_k=s.top_k, max_chars=s.max_chars, exclude_ids=exclude,
                                             trace_id=run.trace.trace_id)

            with ThreadPoolExecutor(max_workers=max(1, len(queries))) as pool:
                results = list(pool.map(one, queries))
            best: dict[str, Any] = {}
            for result in results:
                for p in result.passages:
                    if p.score >= s.min_score and (p.id not in best or p.score > best[p.id].score):
                        best[p.id] = p
            passages = sorted(best.values(), key=lambda p: p.score, reverse=True)[: s.max_sources]
            rec.detail.update(found=len(best), kept=len(passages), pages=page_ids(passages),
                              warnings=sorted({w for r in results for w in r.warnings}))
            sources = sorted({r.source for r in results if r.source})  # knowledge-api | static | static-fallback
            if sources:
                rec.detail["source"] = sources[0] if len(sources) == 1 else sources
            if reasons := sorted({r.fallback_reason for r in results if r.fallback_reason}):
                rec.detail["fallback_reason"] = reasons[0] if len(reasons) == 1 else reasons
        return passages

    def _result_sentence(self, calculation: dict[str, Any], language: str) -> dict[str, str]:
        texts = self.prompts.calc_result.get(language) or self.prompts.calc_result["de"]
        customer, insurer = calculation["customer"], calculation["insurer"]
        plain = lambda v: str(int(v)) if float(v) == int(v) else f"{float(v):.2f}"  # noqa: E731
        display = texts["display"].format(customer=money(customer, language), insurer=money(insurer, language))
        return {"display": display, "insurer": float(insurer),
                "speech": texts["speech"].format(customer=plain(customer), insurer=plain(insurer)),
                "customer": float(customer)}

    def _check(self, raw: Any, x: _CheckInputs) -> tuple[ComposedAnswer | None, list[CheckResult]]:
        """Normalise the answer (display cleanup, result sentence, TTS speech, trimming), then run the checks."""
        s = self.settings
        answer, schema = parse_answer(raw if isinstance(raw, dict) else {})
        if not isinstance(raw, dict):
            schema = CheckResult(name="schema", ok=False, detail="the answer was not a JSON object")
        if answer is None:
            return None, [schema]
        notes: list[CheckResult] = []
        answer.display_text = clean_display(answer.display_text)
        speech = to_speech(answer.speech_text, x.language, self.speech_rules)
        keep: set[float] = set()
        if x.result_sentence and answer.behaviour == "CALCULATE":
            r = x.result_sentence
            keep = {round(r["customer"], 2)}
            totals = {round(r["customer"], 2), round(r["insurer"], 2)}
            # the code-built opener goes first; any sentence of the model restating both totals is dropped
            body = drop_restatements(answer.display_text.replace(r["display"], ""), totals)
            if body != answer.display_text.replace(r["display"], "").strip():
                notes.append(CheckResult(name="result_restated", ok=False, severity="soft",
                                         detail="removed the model's restatement of the result sentence"))
            if r["display"] not in answer.display_text:
                notes.append(CheckResult(name="result_sentence", ok=False, severity="soft",
                                         detail="the calculator's result sentence was put first by code"))
            answer.display_text = f"{r['display']} {body}".strip()
            speech = f"{r['speech']} {drop_restatements(speech.replace(r['speech'], ''), totals)}".strip()
        answer.speech_text = trim_speech(speech, s.speech.max_words, s.speech.max_sentences, keep)
        results = [schema, *run_checks(answer, self._context(x, answer), self.rules), *notes]
        if answer.speech_text != speech:
            results.append(CheckResult(name="speech_trimmed", ok=False, severity="soft",
                                       detail="speech cut to the sentence/word limit before the checks"))
        return answer, results

    def _context(self, x: _CheckInputs, answer: ComposedAnswer) -> CheckContext:
        s = self.settings
        return CheckContext(
            source_numbers=x.evidence.numbers, source_texts=[p.text for p in x.evidence.passages],
            calculator=x.tool_log.calculations,
            user_texts=[x.request.text, *(t.user for t in x.state.turns), *(t.facts for t in x.state.turns)],
            slot_values=x.slots, behaviour=answer.behaviour, small_numbers_allowed=s.checks.small_numbers_allowed,
            max_words=s.speech.max_words, max_sentences=s.speech.max_sentences,
            display_max_words=s.speech.display_max_words, enabled=tuple(s.checks.enabled),
            language=x.language, fact_rules=self.fact_rules)

    def _check_and_fix(self, raw: Any, x: _CheckInputs) -> tuple[ComposedAnswer | None, list[CheckResult]]:
        """Check, then try the free deterministic fixes before an LLM repair round:
        1. only the speech failed (an example amount said aloud) -> speak the checked display text;
        2. some sentences state numbers found nowhere or break a directional fact rule -> remove those sentences
           (a shorter, grounded answer)."""
        answer, results = self._check(raw, x)
        if answer is None or not hard_failures(results) or not isinstance(raw, dict):
            return answer, results
        fixes = [("speech_rebuilt", "speech failed the checks: spoken from display_text instead",
                  dict(raw, speech_text=answer.display_text))]
        ctx = self._context(x, answer)
        unknown = unsupported_numbers(answer, ctx) if "numbers" in ctx.enabled else set()
        wrong = fact_violations(answer, x.language, self.fact_rules) if "facts" in ctx.enabled else {}
        if unknown or wrong:
            def bad(sentence: str) -> bool:
                return bool(number_values(sentence) & unknown) or bool(
                    fact_violation(sentence, x.language, self.fact_rules))

            display = drop_sentences_where(answer.display_text, bad)
            speech = drop_sentences_where(answer.speech_text, bad) or display
            if display:
                what = [f"unsupported numbers {sorted(unknown)}"] if unknown else []
                what += [f"fact rule {n}" for n in sorted(set(wrong.values()))]
                fixes.append(("sentences_removed", "removed sentences with " + ", ".join(what),
                              dict(raw, display_text=display, speech_text=speech)))
        for name, detail, candidate_raw in fixes:
            candidate, candidate_results = self._check(candidate_raw, x)
            if candidate is not None and not hard_failures(candidate_results):
                candidate_results.append(CheckResult(name=name, ok=False, severity="soft", detail=detail))
                return candidate, candidate_results
        return answer, results

    def _dialect(self, turn: _Turn, standard: str) -> tuple[str, str, list[CheckResult]]:
        s, loc, req = self.settings.speech, turn.loc, turn.request
        confidence = req.dialect.confidence if req.dialect and req.dialect.confidence is not None else 1.0
        if not s.dialect_enabled or confidence < s.min_dialect_confidence or loc.code == "gsw":
            reason = "dialect disabled" if not s.dialect_enabled else "low dialect confidence or unknown region"
            return standard, loc.written_locale, [CheckResult(name="dialect", ok=True, severity="soft",
                                                              detail=f"{reason}: Standard German speech")]
        checks: list[CheckResult] = []
        feedback = None
        avoid = self.dialect_markers.get(loc.code) or self.dialect_markers.get("*", {})
        meaning_kept = ""  # the last rendering that kept the meaning but did not sound native yet
        for _attempt in range(1 + s.dialect_retries):
            dialect = render_dialect(turn.run, standard, loc.code, self.protected_terms, feedback, avoid)
            dialect = to_speech(dialect, "de", self.speech_rules) if dialect else ""
            parity = check_dialect(standard, dialect, self.protected_terms)
            wording = check_dialect_wording(dialect, avoid)
            checks += [parity.model_copy(update={"severity": "soft"}), wording]
            if parity.ok and wording.ok:
                return dialect, loc.code, checks
            if parity.ok:
                meaning_kept = dialect
            feedback = "; ".join(r.detail for r in (parity, wording) if not r.ok)
        if meaning_kept:  # same meaning, a few words off: still far closer to the caller's dialect than Hochdeutsch
            return meaning_kept, loc.code, checks
        checks.append(CheckResult(name="dialect_fallback", ok=False, severity="soft",
                                  detail=f"dialect failed its checks twice: speaking {loc.written_locale}"))
        return standard, loc.written_locale, checks

    # ---------- templates, memory, result ----------

    def _template(self, turn: _Turn, key: str, *, label: str, emergency_number: str = "144") -> AnswerResult:
        loc = turn.loc
        key = responses.key_for(key)  # a verdict without its own entry: the catalogue's fallback (fail closed)
        r = responses.get(key, loc.language, emergency_number=emergency_number)
        turn.run.trace.steps.append(TraceStep(name="template", detail={"key": key}))
        return AnswerResult(
            behaviour=r.behaviour, label=label, speech_text=r.speech, display_text=r.display,
            numbers=_numbers(r.display, []), follow_up_question=r.speech if r.behaviour == "CLARIFY" else None,
            next_step=NextStep(type=r.next_step.type, label=r.next_step.label), language=loc.language,
            locale=loc.code, speech_locale_used=loc.written_locale, session_id=turn.request.session_id,
            fallback=True, style=ResponseStyle.of(r.style),
        )

    def _finish(self, turn: _Turn, result: AnswerResult) -> AnswerResult:
        run = turn.run
        if turn.request.channel == "text":
            result.speech_text = ""  # typed or signed input: shown, not spoken
        if turn.request.session_id:
            self._remember(turn, result)
        run.trace.total_ms = int((time.perf_counter() - turn.started) * 1000)
        result.trace = run.trace
        return result

    def _remember(self, turn: _Turn, result: AnswerResult) -> None:
        m, state = self.settings.memory, turn.state
        # a standard message (guard verdict, error) is remembered by its label, never as a source of facts
        state.turns.append(Turn(user=turn.request.text, answer=result.display_text, behaviour=result.behaviour,
                                template=result.label if result.fallback else None))
        state.pending_question = result.follow_up_question
        overflow = len(state.turns) - m.window_turns
        too_long = self.budget.tokens(memory_block(state, self.budget, 10**9)) > self.settings.budget.memory_tokens
        if overflow > 0 or (too_long and len(state.turns) > 2):
            cut = max(overflow, 1)
            old = state.turns[:cut]
            try:
                state.summary = summarize(turn.run, state.summary, [t.as_text() for t in old])
                state.turns = state.turns[cut:]
                state.summarized_turns += len(old)
            except ApertusError as exc:  # keep the turns; the summary is tried again next turn
                turn.run.trace.steps.append(TraceStep(name="memory", ok=False, detail={"error": type(exc).__name__}))
                del state.turns[: max(0, len(state.turns) - 2 * m.window_turns)]  # hard cap meanwhile
        self.store.save(state)


def _completes_pending_calculation(state: SessionState, new_slots: dict[str, Any], slots: dict[str, Any]) -> bool:
    """Our last turn asked for a missing calculator input, and this reply gives it: the turn is that calculation."""
    if not state.pending_question or not state.turns or state.turns[-1].behaviour != "CLARIFY":
        return False
    was_missing = set(calc.missing_slots(state.slots))
    return bool(was_missing & set(new_slots)) and not calc.missing_slots(slots)


def _gives_valid_calculator_input(params: calc.CostParams, state: SessionState, new_slots: dict[str, Any],
                                  slots: dict[str, Any]) -> bool:
    """This message gives or changes a calculator input, every required input is now known and the calculator finds
    nothing impossible in them (a standard franchise level, no more paid than the franchise). A clarifying question
    is only for a missing or impossible input."""
    changed = any(k in calc.SLOT_TO_ARG or k == "insurance_model" for k, v in new_slots.items()
                  if state.slots.get(k) != v)
    if not changed or calc.missing_slots(slots):
        return False
    try:
        return not calc.from_slots(params, slots).warnings
    except ValueError:
        return False


def _continues_calculation(params: calc.CostParams, state: SessionState, u: Understanding,
                           slots: dict[str, Any]) -> bool:
    """Our last turn was a calculation and this message changes one of its inputs ("and in the Multimed model?",
    "and if I worked?") or asks for it in simpler words: it is that calculation again, whatever the small model
    called it. A question that changes nothing and asks for no rewording keeps its label."""
    if not state.turns or state.turns[-1].behaviour != "CALCULATE":
        return False
    if u.simplify and not calc.missing_slots(slots):
        return True
    return _gives_valid_calculator_input(params, state, u.slots, slots)


def _paid_after(slots: dict[str, Any], calculation: dict[str, Any]) -> dict[str, float]:
    """What counts as already paid this year once this bill is paid (for a further bill in the conversation)."""
    def num(value: Any) -> float:
        return float(value or 0)

    def clean(value: float) -> float:
        return int(value) if value == int(value) else round(value, 2)

    return {"franchise_already_paid": clean(num(slots.get("franchise_already_paid"))
                                            + num(calculation["franchise_part"])),
            "co_payment_already_paid": clean(num(slots.get("co_payment_already_paid"))
                                             + num(calculation["co_payment"]))}


def _lang(req: AnswerRequest, settings: Settings) -> str:
    return resolve_locale(req.locale, settings.locale.default).language


def _next_step(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {"type": "none", "label": ""}
    kind = str(raw.get("type") or "none").lower()
    if kind not in ("advisor", "mycss", "priminfo", "doctor", "emergency", "none"):
        kind = "advisor" if "advis" in kind or "berat" in kind else "none"
    return {"type": kind, "label": str(raw.get("label") or "")[:80]}


def _numbers(display: str, calculations: list[dict[str, Any]]) -> dict[str, Any]:
    found = numbers(display)
    clean = lambda v: int(v) if v == int(v) else v  # noqa: E731
    return {
        "amounts": sorted({clean(n.value) for n in found if n.kind == "amount"}),
        "percentages": sorted({clean(n.value) for n in found if n.kind == "percent"}),
        "calculator": calculations[0] if calculations else None,
        "calculations": calculations[1:] if len(calculations) > 1 else [],
    }


def make_knowledge(settings: Settings) -> Knowledge | None:
    r = settings.retrieval
    if not r.enabled:
        return None
    if r.backend == "static":
        return StaticKnowledge(settings.path(r.static_file), settings.path(r.static_sources))
    http = HttpKnowledge(r.url, api_key=r.api_key, timeout=settings.timeouts.knowledge_seconds,
                         insurance_focus=r.insurance_focus, expand_context=r.expand_context)
    if r.fallback == "off":
        return http
    return FallbackKnowledge(http, StaticKnowledge(settings.path(r.static_file), settings.path(r.static_sources)),
                             cooldown_s=r.fallback_cooldown_seconds)
