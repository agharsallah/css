"""What the dashboard keeps of one trace: a small summary row per trace_id (its phases merged), and where its lines
are in the day files, so the full record is one seek away and is never kept in memory.

Trace format: orchestrator/README.md *Traces* (one JSON line per phase: speech_in, turn, tts).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from ..util import as_int, as_str, iso_to_ms, ms_to_iso

# eval sessions: eval-<YYYYMMDD-HHMMSS>-<case id>[...]; the dialect suite: dialects-<stamp>-<key>
_EVAL_CASE = re.compile(r"^(?:eval|dialects)-\d{8}-\d{6}-([A-Z]-\d{3})(?![0-9])")
# fields that can hold a case's or user's words: blanked in holdout traces (the no-overfitting rule)
TEXT_KEYS = frozenset({"text", "transcript", "sent", "reference", "display_text", "speech_text", "question"})
DEGRADED_TEMPLATES = frozenset({"error", "service_unavailable", "checks_failed"})


def split_of(case_id: str) -> str:
    """The orchestrator eval's fixed cut (eval/cases.py): dev when sha256(id) % 100 < 70, else holdout."""
    return "dev" if int(hashlib.sha256(case_id.encode("utf-8")).hexdigest(), 16) % 100 < 70 else "holdout"


def classify_session(session_id: str | None) -> tuple[str, str | None, bool]:
    """(source, case id, holdout) of a session id: live turns, eval runs, the dialect suite, and turns asked through
    mcp-server (an MCP client such as Claude: sessions `mcp-<id>`)."""
    if not session_id:
        return "live", None, False
    source = ("eval" if session_id.startswith("eval-") else "dialects" if session_id.startswith("dialects-")
              else "mcp" if session_id.startswith("mcp-") else "live")
    m = _EVAL_CASE.match(session_id)
    case_id = m.group(1) if m else None
    return source, case_id, bool(case_id and split_of(case_id) == "holdout")


@dataclass(slots=True)
class Loc:
    file: str
    offset: int
    length: int


@dataclass(slots=True)
class Signature:
    """One thing that went wrong in a trace: the service (span) and the kind."""

    service: str
    kind: str


@dataclass(slots=True)
class Row:
    trace_id: str
    session_id: str | None = None
    started_ms: int = 0
    end_ms: int = 0
    ok: bool = True
    phases: list[str] = field(default_factory=list)
    input_mode: str | None = None
    client: str | None = None  # input.client: who sent the turn (mcp-server: "mcp:<client>/<version>")
    locale: str | None = None
    dialect: str | None = None
    verdict: str | None = None
    label: str | None = None
    behaviour: str | None = None
    template: str | None = None
    fallback: bool = False
    pii_found: bool = False
    pii_categories: tuple[str, ...] = ()
    privacy_llm: bool = False
    guard_rule: str | None = None
    citations: int | None = None
    apertus_calls: int = 0
    tokens: int = 0
    failures: tuple[str, ...] = ()  # result.failures: "step:kind"
    errors: tuple[str, ...] = ()  # span errors: "span:kind"
    signatures: tuple[Signature, ...] = ()
    failed_checks: tuple[str, ...] = ()
    steps: dict[str, int] = field(default_factory=dict)  # span name -> ms
    tts_provider: str | None = None
    tts_fallbacks: int = 0
    speech_locale: str | None = None
    source: str = "live"
    case_id: str | None = None
    holdout: bool = False
    text: str | None = None  # the masked user text (only when privacy-filter fully ran); never for holdout
    locs: list[Loc] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)  # phase keys already merged (a file read twice adds nothing)

    @property
    def total_ms(self) -> int:
        return max(0, self.end_ms - self.started_ms)

    @property
    def degraded(self) -> bool:
        return bool(self.failures) or self.template in DEGRADED_TEMPLATES

    @property
    def status(self) -> str:
        return "error" if not self.ok else "degraded" if self.degraded or self.errors else "ok"

    def failure_kinds(self) -> set[str]:
        kinds = {f.split(":", 1)[-1] for f in self.failures} | {e.split(":", 1)[-1] for e in self.errors}
        return kinds | {s.kind for s in self.signatures}

    def summary(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id, "session_id": self.session_id, "started_at": ms_to_iso(self.started_ms),
            "started_ms": self.started_ms, "total_ms": self.total_ms, "ok": self.ok, "status": self.status,
            "phase": "+".join(self.phases), "input_mode": self.input_mode, "client": self.client,
            "locale": self.locale,
            "dialect": self.dialect, "verdict": self.verdict, "label": self.label, "behaviour": self.behaviour,
            "template": self.template, "fallback": self.fallback, "pii_found": self.pii_found,
            "pii_categories": list(self.pii_categories), "guard_rule": self.guard_rule, "citations": self.citations,
            "apertus_calls": self.apertus_calls, "tokens": self.tokens, "failures": list(self.failures),
            "errors": list(self.errors), "failed_checks": list(self.failed_checks), "steps": self.steps,
            "tts_provider": self.tts_provider, "tts_fallbacks": self.tts_fallbacks,
            "speech_locale": self.speech_locale, "source": self.source, "case_id": self.case_id,
            "holdout": self.holdout, "text": self.text,
        }


def phase_key(rec: dict[str, Any]) -> str:
    return f"{rec.get('phase') or 'turn'}@{rec.get('started_at')}"


def merge_phase(row: Row, rec: dict[str, Any], loc: Loc) -> bool:
    """Add one JSONL record (one phase) to its row. False when the same phase was already merged."""
    key = phase_key(rec)
    if key in row.seen:
        return False
    row.seen.add(key)
    row.locs.append(loc)
    phase = as_str(rec.get("phase")) or "turn"
    started = iso_to_ms(as_str(rec.get("started_at"))) or 0
    end = started + (as_int(rec.get("total_ms")) or 0)
    first = not row.phases
    row.started_ms = started if first else min(row.started_ms, started)
    row.end_ms = max(row.end_ms, end)
    row.phases.append(phase)
    row.phases.sort(key=lambda p: {"speech_in": 0, "turn": 1, "tts": 2}.get(p, 3))
    if row.session_id is None and as_str(rec.get("session_id")):
        row.session_id = rec["session_id"]
        row.source, row.case_id, row.holdout = classify_session(row.session_id)
    row.apertus_calls += as_int(rec.get("apertus_calls")) or 0
    info = rec.get("input") if isinstance(rec.get("input"), dict) else {}
    result = rec.get("result") if isinstance(rec.get("result"), dict) else {}
    ok = bool(rec.get("ok", True))
    if phase == "turn":
        row.ok = ok
        row.input_mode = as_str(info.get("input_mode")) or row.input_mode
        row.client = as_str(info.get("client"))
        row.locale = as_str(info.get("locale"))
        dialect = info.get("dialect")
        row.dialect = as_str(dialect.get("locale")) if isinstance(dialect, dict) else row.dialect
        row.verdict = as_str(result.get("verdict"))
        row.label = as_str(result.get("label"))
        row.behaviour = as_str(result.get("behaviour"))
        row.template = as_str(result.get("template"))
        row.fallback = bool(result.get("fallback"))
        row.pii_found = bool(result.get("pii_found"))
        row.citations = as_int(result.get("citations"))
        row.speech_locale = as_str(result.get("speech_locale_used"))
        row.failures = tuple(f"{f.get('step')}:{f.get('kind')}" for f in result.get("failures") or []
                             if isinstance(f, dict))
    else:
        if "turn" not in row.phases:
            row.ok = row.ok and ok
        row.input_mode = row.input_mode or ("voice" if phase == "speech_in" else None)
        if phase == "speech_in" and not row.dialect and as_str(result.get("locale")):
            row.dialect = result["locale"] if str(result["locale"]).startswith("gsw") else row.dialect
    _spans(row, rec.get("spans") or [])
    return True


def _spans(row: Row, spans: list[Any]) -> None:
    errors, sigs, checks = list(row.errors), list(row.signatures), set(row.failed_checks)
    for s in spans:
        if not isinstance(s, dict) or not as_str(s.get("name")):
            continue
        name = s["name"]
        detail = s.get("detail") if isinstance(s.get("detail"), dict) else {}
        row.steps[name] = row.steps.get(name, 0) + (as_int(s.get("ms")) or 0)
        if s.get("ok") is False or s.get("error"):
            kind = as_str(s.get("error")) or "error"
            errors.append(f"{name}:{kind}")
            sigs.append(Signature(name, kind))
        if name == "privacy":
            row.pii_categories = tuple(str(c) for c in detail.get("categories") or [])
            row.privacy_llm = bool(detail.get("llm_checked"))
            text = as_str(detail.get("text"))
            row.text = None if row.holdout else text[:400] if text else None
        elif name == "guardrails":
            row.guard_rule = as_str(detail.get("rule"))
        elif name == "answer":
            usage = detail.get("usage") if isinstance(detail.get("usage"), dict) else {}
            row.tokens += as_int(usage.get("total_tokens")) or 0
            checks.update(str(c) for c in detail.get("failed_checks") or [])
            if reason := as_str(detail.get("fail_reason")):
                sigs.append(Signature("answer", reason))
        elif name.startswith("answer.") and (err := as_str(detail.get("error"))):
            sigs.append(Signature(name, err))
        elif name == "tts":
            row.tts_provider = as_str(detail.get("provider"))
            fb = detail.get("fallbacks")
            row.tts_fallbacks += len(fb) if isinstance(fb, list) else (as_int(fb) or 0)
    if row.template == "checks_failed":
        sigs.append(Signature("answer", "checks_failed"))
    row.errors, row.failed_checks = tuple(errors), tuple(sorted(checks))
    # one signature per (service, kind) per trace
    uniq: dict[tuple[str, str], Signature] = {(g.service, g.kind): g for g in sigs}
    row.signatures = tuple(uniq.values())


# --- full records -------------------------------------------------------------------------------------------

def merge_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """The phases of one trace as one record, as the orchestrator's GET /v1/traces/{id} does (trace.merge):
    top-level spans on the first phase's time line, the turn's input/result at the top, the others under their
    phase name."""
    if len(records) == 1:
        return records[0]
    records = sorted(records, key=lambda r: str(r.get("started_at")))
    base = iso_to_ms(records[0].get("started_at")) or 0
    spans: list[dict[str, Any]] = []
    inputs: dict[str, Any] = {}
    results: dict[str, Any] = {}
    total = 0
    for r in records:
        shift = (iso_to_ms(r.get("started_at")) or base) - base
        for s in r.get("spans") or []:
            spans.append(s if s.get("parent") else {**s, "start_ms": (s.get("start_ms") or 0) + shift})
        total = max(total, shift + (r.get("total_ms") or 0))
        phase = r.get("phase") or "turn"
        if phase == "turn":
            inputs.update(r.get("input") or {})
            results.update(r.get("result") or {})
        else:
            inputs[phase] = r.get("input") or {}
            results[phase] = r.get("result") or {}
    turns = [r for r in records if (r.get("phase") or "turn") == "turn"]
    return {"trace_id": records[0].get("trace_id"),
            "session_id": next((r.get("session_id") for r in records if r.get("session_id")), None),
            "started_at": records[0].get("started_at"), "total_ms": total,
            "ok": all(bool(r.get("ok")) for r in (turns or records)), "input": inputs, "spans": spans,
            "result": results, "apertus_calls": sum(r.get("apertus_calls") or 0 for r in records),
            "phase": "+".join(r.get("phase") or "turn" for r in records)}


def redact(value: Any) -> Any:
    """Blank every text field (TEXT_KEYS) at any depth: a holdout case's words never reach the screen."""
    if isinstance(value, dict):
        return {k: ("[holdout: hidden]" if k in TEXT_KEYS and isinstance(v, str) else redact(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value
