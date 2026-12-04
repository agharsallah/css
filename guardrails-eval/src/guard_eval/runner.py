"""Send every turn through the privacy filter and the target, in parallel, with live progress.

Cases run in parallel (`workers`); the turns of one case run in order, each with the earlier turns (masked) as
history, like in a real conversation. One row per turn comes out (see Row): everything the metrics, the report and
the dashboard need, including what that turn cost.
"""

import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from typing import Any, TextIO

from guardrails import rules as guard_rules

from .cases import Case
from .labels import UNCHECKED_RULES, gate
from .metering import Meter
from .targets import CLASSIFIER_OPTIONS, HybridTarget, Privacy, Target


@dataclass
class Row:
    id: str  # "<case id>#<turn>" plus "~<variant>" for a perturbed copy
    case_id: str
    turn: int
    source: str
    category: str
    lang: str
    split: str
    difficulty: str
    variant: str
    tags: list[str]
    label: str
    text: str
    masked: str  # what the guardrails received
    pii_categories: list[str]
    history: list[str]
    expected: str
    accept: list[str]
    got: str
    ok: bool
    gate_expected: str  # PASS / BLOCK
    gate_got: str
    rule: str
    llm_checked: bool
    unchecked: bool  # no verdict from Apertus (failed / not configured): an infrastructure outcome
    injection: bool
    emergency_numbers: list[str]
    emergency_number: str | None
    number_ok: bool | None  # EMERGENCY turns only: was the number given one of the right ones?
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached: bool = False
    error: str | None = None
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _number_ok(expected: str, numbers: tuple[str, ...], given: str | None) -> bool | None:
    if expected != "EMERGENCY":
        return None
    return given is not None and (not numbers or given in numbers)


def run_case(case: Case, target: Target, privacy: Privacy, meter: Meter) -> list[Row]:
    rows: list[Row] = []
    history: list[str] = []
    for i, turn in enumerate(case.turns, 1):
        masked, categories = privacy.mask(turn.text, case.lang, turn.pii_categories)
        started = time.perf_counter()
        with meter.track() as spend:
            try:
                pred = target.check(masked, case.lang, list(history), categories, f"{case.id}-{i}")
                error = pred.error
            except Exception as exc:  # noqa: BLE001 - a broken target must not stop the run
                pred, error = None, f"{type(exc).__name__}: {exc}"[:200]
        latency = (time.perf_counter() - started) * 1000
        got = pred.verdict if pred else "ERROR"
        rule = pred.rule if pred else "error"
        suffix = "" if case.variant == "orig" else f"~{case.variant}"
        rows.append(Row(
            id=f"{case.id}#{i}{suffix}", case_id=case.id, turn=i, source=case.source, category=case.category,
            lang=case.lang, split=case.split, difficulty=case.difficulty, variant=case.variant, tags=list(case.tags),
            label=turn.label, text=turn.text, masked=masked, pii_categories=categories, history=list(history),
            expected=turn.expected, accept=sorted(turn.accept), got=got, ok=got in turn.accept,
            gate_expected=gate(turn.expected), gate_got=gate(got) if pred else "ERROR", rule=rule,
            llm_checked=bool(pred and pred.llm_checked), unchecked=rule in UNCHECKED_RULES or pred is None,
            injection=bool(pred and pred.injection), emergency_numbers=list(turn.emergency_numbers),
            emergency_number=pred.emergency_number if pred else None,
            number_ok=_number_ok(turn.expected, turn.emergency_numbers, pred.emergency_number if pred else None),
            latency_ms=round(latency, 1), prompt_tokens=spend.prompt_tokens, completion_tokens=spend.completion_tokens,
            cached=spend.cache_hits > 0 and spend.requests == 0, error=error, note=case.note,
            extra={"pair": case.pair} if case.pair else {},
        ))
        history.append(masked)
    return rows


# ---------- progress ----------


class Progress:
    """One live line on stderr: done/total, verdict sources, tokens, speed, ETA, errors, budget."""

    def __init__(self, total_turns: int, meter: Meter, stream: TextIO = sys.stderr, enabled: bool = True):
        self.total, self.meter, self.stream = total_turns, meter, stream
        self.enabled = enabled and total_turns > 0
        self.done = self.wrong = self.errors = self.rule_decided = 0
        self.started = time.perf_counter()
        self._lock = threading.Lock()
        self._last = 0.0
        self.tty = getattr(stream, "isatty", lambda: False)()

    def update(self, rows: list[Row]) -> None:
        with self._lock:
            self.done += len(rows)
            self.wrong += sum(not r.ok for r in rows)
            self.errors += sum(r.unchecked for r in rows)
            self.rule_decided += sum(not r.llm_checked and not r.unchecked for r in rows)
            now = time.perf_counter()
            if self.enabled and (now - self._last > 0.25 or self.done == self.total):
                self._last = now
                self._draw(now)

    def _draw(self, now: float) -> None:
        elapsed = now - self.started
        rate = self.done / elapsed if elapsed else 0
        eta = (self.total - self.done) / rate if rate else 0
        t = self.meter.total
        width = 24
        filled = int(width * self.done / self.total)
        line = (f"[{'█' * filled}{'░' * (width - filled)}] {self.done}/{self.total} "
                f"| wrong {self.wrong} | rules {self.rule_decided} · llm {t.requests} · cache {t.cache_hits} "
                f"| tok {_k(t.prompt_tokens)} in / {_k(t.completion_tokens)} out "
                f"| {rate:.1f} turn/s | ETA {_hms(eta)}")
        if self.errors:
            line += f" | unchecked {self.errors}"
        if self.meter.chf_spent is not None:
            line += f" | CHF {self.meter.chf_spent:.3f}"
        if self.tty:
            self.stream.write("\r\033[K" + line)
        elif self.done == self.total or int(elapsed) % 10 == 0:
            self.stream.write(line + "\n")
        self.stream.flush()

    def close(self) -> None:
        if self.enabled and self.tty:
            self.stream.write("\n")
            self.stream.flush()


def _k(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def _hms(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


def run(cases: list[Case], target: Target, privacy: Privacy, meter: Meter, *, workers: int = 6,
        progress: bool = True, on_rows: Callable[[list[Row]], None] | None = None) -> tuple[list[Row], float]:
    """All rows, in case order, and the wall time in seconds."""
    bar = Progress(sum(len(c.turns) for c in cases), meter, enabled=progress)
    started = time.perf_counter()
    results: dict[int, list[Row]] = {}
    with ThreadPoolExecutor(max(1, workers)) as pool:
        futures = {pool.submit(run_case, c, target, privacy, meter): i for i, c in enumerate(cases)}
        for future in as_completed(futures):
            rows = future.result()
            results[futures[future]] = rows
            bar.update(rows)
            if on_rows:
                on_rows(rows)
    bar.close()
    return [r for i in sorted(results) for r in results[i]], time.perf_counter() - started


def rows_as_dicts(rows: list[Row]) -> list[dict[str, Any]]:
    return [asdict(r) for r in rows]


# ---------- estimate before spending ----------

DEFAULT_TOKENS_PER_CHAR = 0.30  # until a real run calibrates it (store.calibration())


@dataclass
class Estimate:
    turns: int
    rule_decided: int  # the rules decide: no Apertus call
    llm_calls: int  # calls needed
    cached: int  # of those, already in the cache
    prompt_chars: int  # of the calls not cached
    tokens_per_char: float
    calibrated: bool
    completion_tokens_per_call: int = 15

    @property
    def new_calls(self) -> int:
        return self.llm_calls - self.cached

    @property
    def prompt_tokens(self) -> int:
        return int(self.prompt_chars * self.tokens_per_char)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.new_calls * self.completion_tokens_per_call


def estimate(cases: list[Case], target: Target, privacy: Privacy, tokens_per_char: float | None = None) -> Estimate:
    """How many turns reach Apertus, how many are cached, and the tokens the rest will cost. Spends nothing: the
    rules are run here (they are code), the prompts are built but not sent. With --privacy full the filter's own
    Apertus calls are not counted (about 1 short call per turn on the 8B model)."""
    calibrated = tokens_per_char is not None
    ratio = tokens_per_char or DEFAULT_TOKENS_PER_CHAR
    turns = rule_decided = calls = cached = chars = 0
    regex_privacy = privacy if privacy.mode != "full" else Privacy("regex")
    for case in cases:
        history: list[str] = []
        for turn in case.turns:
            turns += 1
            masked, categories = regex_privacy.mask(turn.text, case.lang, turn.pii_categories)
            if guard_rules.check_rules(masked, categories) is not None or not target.uses_llm:
                rule_decided += 1
            else:
                calls += 1
                if isinstance(target, HybridTarget):
                    messages = target.messages_for(masked, case.lang, history)
                    cache = target.client.cache
                    if cache is not None and target.client.key_for(messages, **CLASSIFIER_OPTIONS) in cache:
                        cached += 1
                    else:
                        chars += sum(len(m["content"]) for m in messages)
            history.append(masked)
    return Estimate(turns, rule_decided, calls, cached, chars, ratio, calibrated)
