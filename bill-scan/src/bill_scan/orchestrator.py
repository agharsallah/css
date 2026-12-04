"""The image path of the voicebot, step for step parallel to archi-pt2's sequence diagram.

  speech (archi-pt2)                               image (this module)
  1  User speaks                                   1  User photographs the bill and records the instruction
  2  Widget -> Orchestrator: audio                 2  Widget -> Orchestrator: photo + audio (or typed text)
  3  -> Speech-in: transcribe + dialect            3  -> Image-in: local OCR, mask, Apertus reads the fields
                                                      -> Speech-in: the instruction (text, locale, dialect)
  4  <- text, dialect, confidence                  4  <- fields, calculator check, franchise suggestion
  5  "Did I understand you correctly?"             5  "Did I read your bill correctly?" (editable)      read()
  6  -> Safety-in: mask PII, classify              6  -> Safety-in: privacy-filter + guardrails on      confirm()
  7  <- intent, slots                              7  <- verdict; the slots are the confirmed fields
  8  -> Brain: sources, calculator, answer         8  -> Brain: the same (calculator tool, CLARIFY)
  9  <- draft + sources + numbers                  9  <- draft + sources + numbers
  10 -> Safety-out: check draft                    10 -> Safety-out: amounts, result, sources, privacy
  11 OK: text + source cards, Speech-out           11 the same; FAIL twice: "can't answer reliably" + advisor

Follow-up turns (e.g. the answer to the Brain's clarifying question) go through steps 6-11 with turn().
Nothing personal leaves the machine before it is masked; the photo, the audio and the raw OCR text are
neither stored nor logged. A read is kept (masked fields only) for SCAN_TTL seconds, until confirmed.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from answer_engine.models import AnswerResult, DialectInfo
from apertus_client import ApertusClient, ApertusSettings
from pydantic import BaseModel, Field

from . import bill, extract, ocr, privacy, readback, safety_in, safety_out, services, steps
from .brain import Brain, language_of

log = logging.getLogger("bill_scan")

EXTRACT_MODEL = os.environ.get("BILL_SCAN_EXTRACT_MODEL") or "apertus-v1-5-70b"
MIN_OCR_CONFIDENCE = 0.8  # below this mean word confidence the read-back asks to check the amounts
SCAN_TTL = 1800
SAFETY_OUT_TRIES = 2  # "fails twice" -> handover


# ---------- results ----------

class ReadResult(BaseModel):
    """Step 5: what the screen shows for confirmation."""

    scan_id: str
    session_id: str
    trace_id: str
    locale: str
    instruction: str | None = Field(None, description="the transcribed or typed instruction, editable")
    instruction_source: str = "none"  # speech | text | none
    readback: str = Field(..., description="'Zur Kontrolle: ... Stimmt das so?' in the user's language")
    fields: list[dict[str, Any]] = Field(default_factory=list, description="editable: key, label, value, source")
    document: dict[str, Any] = Field(default_factory=dict, description="all fields read (masked)")
    rejected_fields: list[str] = Field(default_factory=list, description="returned by Apertus, not on the bill")
    check: dict[str, Any] | None = None
    suggestion: dict[str, Any] | None = None
    needs_confirmation: bool = True
    ocr: dict[str, Any] = Field(default_factory=dict)
    privacy: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class TurnResult(BaseModel):
    """Steps 6-11: the answer the widget shows and speaks."""

    session_id: str
    trace_id: str
    safety_in: dict[str, Any]
    calculation: dict[str, Any] = Field(default_factory=dict)
    question: str = ""
    answer: dict[str, Any]
    safety_out: list[dict[str, Any]] = Field(default_factory=list, description="one verdict per Brain draft")
    speech: dict[str, Any] = Field(default_factory=dict, description="text + locale for Speech-out (+ audio)")
    steps: dict[str, Any] | None = Field(None, description="calculation card: the split step by step, by code")


@dataclass
class _Read:
    fields: extract.BillFields
    suggestion: dict[str, Any] | None
    locale: str
    session_id: str
    instruction: str | None
    dialect: DialectInfo | None
    created: float = field(default_factory=time.time)


class ScanStore:
    def __init__(self, ttl: int = SCAN_TTL):
        self.ttl, self._data, self._lock = ttl, {}, threading.Lock()

    def put(self, scan_id: str, read: _Read) -> None:
        with self._lock:
            now = time.time()
            self._data = {k: v for k, v in self._data.items() if now - v.created < self.ttl}
            self._data[scan_id] = read

    def get(self, scan_id: str) -> _Read:
        with self._lock:
            read = self._data.get(scan_id)
        if read is None or time.time() - read.created >= self.ttl:
            raise KeyError(scan_id)
        return read


# ---------- the orchestrator ----------

@dataclass
class Orchestrator:
    client: ApertusClient
    brain: Brain
    store: ScanStore = field(default_factory=ScanStore)
    extract_model: str = EXTRACT_MODEL
    speak: bool = False  # call Speech-out (tts-api) for the answer

    @classmethod
    def from_settings(cls, *, speak: bool = False) -> Orchestrator:
        return cls(ApertusClient(ApertusSettings.from_env()), Brain.from_settings(), speak=speak)

    # steps 1-5
    def read(self, image: bytes, filename: str = "", *, locale: str = "de-CH", instruction: str | None = None,
             audio: bytes | None = None, audio_name: str = "instruction.webm", session_id: str | None = None,
             text_layer: bool = False, trace_id: str | None = None) -> ReadResult:
        trace_id = trace_id or uuid.uuid4().hex[:12]
        session_id = session_id or f"bill-{uuid.uuid4().hex[:12]}"
        warnings: list[str] = []
        dialect = None
        source = "text" if instruction else "none"

        # 3-4 Speech-in: the recorded instruction (locale and dialect come from the voice)
        if audio:
            heard = services.transcribe(audio, audio_name, hint=locale, trace_id=trace_id)
            instruction, source = heard.text, "speech"
            locale = heard.locale or locale
            dialect = DialectInfo(locale=heard.dialect_locale, confidence=heard.dialect_confidence)
        lang = language_of(locale)

        # 3-4 Image-in: local OCR -> mask -> Apertus reads -> grounded fields
        page = ocr.read_document(image, filename, text_layer=text_layer)
        masked, label_types = privacy.clean(page.text, lang, trace_id)
        if safety_in.document_injection(masked.clean_text):
            warnings.append("document_contains_instructions")  # treated as data; reported
        fields, rejected = extract.extract(self.client, masked.clean_text, model=self.extract_model)
        tool = bill.calculate(fields)
        if not tool["ok"] and tool["warnings"]:
            warnings += tool["warnings"]
        log.info("trace_id=%s read: ocr=%s pii=%s rejected=%s calc_ok=%s suggestion=%s", trace_id, page.engine,
                 ",".join(masked.categories) or "-", ",".join(rejected) or "-", tool["ok"], bool(tool["suggestion"]))

        scan_id = uuid.uuid4().hex[:16]
        self.store.put(scan_id, _Read(fields, tool["suggestion"], locale, session_id, instruction, dialect))
        unsure = page.mean_confidence is not None and page.mean_confidence < MIN_OCR_CONFIDENCE
        return ReadResult(
            scan_id=scan_id, session_id=session_id, trace_id=trace_id, locale=locale, instruction=instruction,
            instruction_source=source,
            readback=readback.sentence(fields, lang, tool["suggestion"], instruction, tool["check"]),
            fields=readback.editable_fields(fields, lang, tool["suggestion"]), document=fields.model_dump(),
            rejected_fields=rejected, check=tool["check"], suggestion=tool["suggestion"],
            # the read-back is always shown; this flag says the user must look closely before confirming
            needs_confirmation=bool(unsure or rejected or tool["suggestion"] or tool["missing"]
                                    or (tool["check"] and not tool["check"]["matches"])),
            ocr=page.as_dict(),
            privacy={"categories": sorted(set(masked.categories) | set(label_types)),
                     "llm_checked": masked.llm_checked},
            warnings=warnings,
        )

    # steps 6-11 for the bill
    def confirm(self, scan_id: str, *, edits: dict[str, Any] | None = None, instruction: str | None = None,
                accept_suggestion: bool = True, channel: str = "voice", trace_id: str | None = None) -> TurnResult:
        read = self.store.get(scan_id)
        trace_id = trace_id or uuid.uuid4().hex[:12]
        fields = readback.apply_edits(read.fields, edits or {}, read.suggestion, accept_suggestion)
        instruction = read.instruction if instruction is None else instruction
        return self._turn(read.session_id, read.locale, instruction, read.dialect, channel, trace_id, fields)

    # steps 6-11 for a later turn (e.g. the answer to "Welche Franchise haben Sie?")
    def turn(self, session_id: str, text: str, *, locale: str = "de-CH", dialect: DialectInfo | None = None,
             channel: str = "voice", trace_id: str | None = None) -> TurnResult:
        return self._turn(session_id, locale, text, dialect, channel, trace_id or uuid.uuid4().hex[:12], None)

    def _turn(self, session_id: str, locale: str, text: str | None, dialect: DialectInfo | None, channel: str,
              trace_id: str, fields: extract.BillFields | None) -> TurnResult:
        lang = language_of(locale)

        # 6-7 Safety-in on what the user said or typed
        guard_in = None
        if text and text.strip():
            history = [t.user for t in self.brain.engine.store.load(session_id).turns][-4:]
            guard_in = safety_in.check_instruction(text, lang, history=history, trace_id=trace_id)
        masked_text = guard_in.clean_text if guard_in else None
        guard = guard_in.guard if guard_in else None
        safety = ({"verdict": guard.verdict, "rule": guard_in.rule, "pii_categories": guard_in.pii_categories,
                   "injection_suspected": guard.injection_suspected, "llm_checked": guard_in.llm_checked}
                  if guard_in else {"verdict": "PASS", "rule": "no_instruction"})

        tool: dict[str, Any] = {}
        slots: dict[str, Any] = {}
        if fields is not None:
            tool = bill.calculate(fields)
            slots = bill.to_slots(fields)
            year = fields.year()
            doc = fields.model_dump()
        else:  # a follow-up: the bill's facts are in the session's slot memory
            slots = dict(self.brain.engine.store.load(session_id).slots)
            year, doc = None, {}
        card = steps.card(fields, tool, lang) if fields is not None else None

        # 8-10 Brain, then Safety-out; ask again once, then hand over
        verdicts, answer, question = [], None, masked_text or ""
        for _ in range(SAFETY_OUT_TRIES):
            if fields is not None and not verdicts:
                question, answer = self.brain.explain(fields, slots, locale=locale, session_id=session_id,
                                                      check=tool.get("check"), instruction=masked_text,
                                                      guard=guard, dialect=dialect, trace_id=trace_id,
                                                      channel=channel, calc_lines=card["lines"] if card else None)
            else:
                answer = self.brain.follow_up(question, locale=locale, session_id=session_id, guard=guard,
                                              dialect=dialect, trace_id=trace_id, channel=channel)
            calc_result = (tool.get("result") or (answer.numbers or {}).get("calculator"))
            all_slots = {**self.brain.engine.store.load(session_id).slots, **slots}
            allowed = safety_out.allowed_amounts(fields=doc, calculation={"result": calc_result, "tool": tool},
                                                 slots=all_slots,
                                                 params=bill.params_dict(year), user_texts=[question])
            totals = [v for k, v in all_slots.items() if k.startswith("statement_net") or k == "statement_you_pay"]
            statement_ok = tool["check"]["matches"] if tool.get("check") else None
            verdict = safety_out.check(answer, allowed=allowed, calculation=calc_result, statement_totals=totals,
                                       statement_matches=statement_ok)
            verdicts.append(verdict.as_dict())
            if verdict.ok:
                break
            log.info("trace_id=%s safety-out failed: %s", trace_id, ",".join(verdict.failed))
        else:
            answer = self.brain.handover(locale=locale, session_id=session_id)

        # 11 Speech-out
        speech = {"text": answer.speech_text, "locale": answer.speech_locale_used}
        if self.speak:
            try:
                speech["audio_mp3"] = services.speak(answer.speech_text, answer.speech_locale_used)
            except services.ServiceError as exc:
                speech["error"] = str(exc)  # the text answer is still shown
        return TurnResult(session_id=session_id, trace_id=trace_id, safety_in=safety,
                          calculation={**tool, "slots": slots} if fields is not None else {},
                          question=question, answer=_answer_dict(answer), safety_out=verdicts, speech=speech,
                          steps=card if answer.behaviour != "HANDOVER" else None)


def _answer_dict(answer: AnswerResult) -> dict[str, Any]:
    return answer.model_dump(exclude={"trace"})
