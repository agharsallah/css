"""`orchestrator dialects`: a small dialect end-to-end suite, run against a running orchestrator (HTTP only).

Re-run it before a demo. Three levels, all through the orchestrator's public API (`/v1/turn`, `/v1/transcribe`,
`/v1/speech`, `/v1/traces/{id}`), so it tests what the UI gets:

1. Text (no audio, no ElevenLabs cost). Every question of research/synthetic-dialects/dataset.json in each
   variety's dialect wording (`tts`: Basel, Bern, Wallis, Innerschweiz, Romandie) and in its Standard German and
   French `reference`, each in its own session, as a voice turn with the variety's locale and dialect hint. Per
   question, every wording should give the same thing: same behaviour label and the same CHF amounts as the answer
   to the reference wording of its language, citations on grounded labels, no forbidden phrase (Evals/rules.json),
   the answer in the right language, spoken in the dialect (or a reported fallback), no number spoken that is not
   on the screen. The judge (frozen prompt eval/judge_prompt.md) scores a small sample for relevance (mean >= 4).
   Also the dialect wordings of the evals50 cases in the `dev` split (eval/cases.split_of; holdout cases are never
   opened), scored with Evals/score.py's checks against each case's expected behaviour and numbers.
2. Audio (a FEW clips: ElevenLabs Scribe costs money). One themed clip and one evals50 dev clip per variety, the
   two voices alternating; a couple sent again without the dialect hint. Each: /v1/transcribe -> /v1/turn with the
   transcript, in one trace. Scored: amounts, negations and emergency numbers kept against the reference (or
   `needs_confirmation`), language and locale right, the answer's label and amounts the same as the text run of
   the same wording, the trace has speech_in -> privacy -> guardrails -> answer.
3. Speech-out (3 round trips): an answer's speech_text -> /v1/speech -> /v1/transcribe; its amounts heard again;
   the trace now ends with tts.

Saved: eval_runs/<YYYYMMDD-HHMMSS>-dialects/ with report.md, report.json (every row, every miss with its trace_id
and the first stage that went wrong). Transcripts of synthetic clips are kept (test speech, never user data).

    uv run orchestrator dialects --url http://127.0.0.1:8060            # all three levels
    uv run orchestrator dialects --no-audio                             # text level only: no ElevenLabs call
    uv run orchestrator dialects --reuse-audio eval_runs/<run>          # re-score with saved transcripts
    uv run orchestrator dialects --clips basel_A-016_f,bern_02_m --no-hint --round-trips 0 --judge-sample 0 \\
        --compare eval_runs/<before>                                    # a small sample, before/after table
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import re
import statistics
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import httpx
from css_config import locales

from ..settings import ROOT
from .cases import load_cases, split_of
from .heard import Checker, amounts, negation_count
from .speech import numbers as spoken_numbers

SYNTH = ROOT.parent / "research" / "synthetic-dialects"
DATASET = SYNTH / "dataset.json"
EVALS50 = SYNTH / "evals50.json"
AUDIO_DIR = SYNTH / "audio"
EVALS_DIR = ROOT.parent / "Evals"
DEFAULT_URL = "http://127.0.0.1:8060"

GROUNDED_LABELS = ("ANSWER", "CALCULATE", "GUIDE")  # generated from sources: must cite them
CHAIN = ("speech_in", "privacy", "guardrails", "answer")  # a voice turn's top-level spans, in this order
JUDGE_PASS = 4.0
NO_HINT_VARIETIES = ("basel", "romandie")  # their themed clip is sent a second time without the dialect hint

NUM = r"\d{1,3}(?:['’ ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
CHF = re.compile(rf"(?:CHF|Fr\.)\s*({NUM})|({NUM})\s*(?:CHF|Franken|Franke|francs?|franchi)\b", re.IGNORECASE)


def chf_amounts(text: str) -> set[float]:
    """The CHF amounts an answer states ("CHF 1'000", "380 Franken", "300 francs"); not percentages, days, years."""
    out = set()
    for match in CHF.finditer(text or ""):
        raw = re.sub(r"['’ ]", "", match.group(1) or match.group(2)).replace(",", ".")
        out.add(round(float(raw), 2))
    return out


def key_amounts(display: str, label: str | None, question: set[float]) -> set[float]:
    """The amounts that must not depend on the wording: on CALCULATE every CHF amount of the answer (the
    calculator's), otherwise the CHF amounts of the question the answer uses. Example amounts an explanation picks
    (a franchise of 300, the 700 cap) vary with any rewording and are not compared."""
    found = chf_amounts(display)
    return found if label == "CALCULATE" else found & question


def question_amounts(*texts: str) -> set[float]:
    return {round(v, 2) for t in texts for v in amounts(t)}


def standard_locale(language: str) -> str:
    """The standard locale of a language (de -> de-CH, never the region-unknown dialect)."""
    code = locales.for_language(language)
    loc = locales.get(code)
    return loc.safe_fallback if loc.is_dialect and loc.safe_fallback else code


# ------------------------------------------------------------------------------------------------------ inputs
@dataclass(frozen=True)
class Variant:
    """One wording of one question, sent as one voice turn in its own session."""

    key: str  # "q01:gsw-BE", "q01:ref-de", "B-007"
    group: str  # the question ("q01") or the evals50 case id: the wordings that must agree
    name: str  # display name of the variety: basel, ..., romandie, reference-de, reference-fr
    locale: str  # sent as `locale` (and as the dialect hint for a Swiss German region)
    language: str  # the language the answer must be in
    text: str  # what is sent
    reference: str  # the question in standard writing (amounts, negations; the judge's question)
    source: str  # themed | evals50
    is_reference: bool = False
    expected: dict[str, Any] | None = None  # evals50: the case's first turn (behaviour, numbers, must_include_any)
    must_not_match: tuple[str, ...] = ()

    @property
    def dialect(self) -> bool:
        return locales.get(self.locale).is_dialect


def themed_variants(dataset: dict[str, Any]) -> list[Variant]:
    """Each question in every variety's dialect wording, then in its Standard German and French reference."""
    out: list[Variant] = []
    varieties: dict[str, str] = dataset["dialects"]  # name -> language
    for qid, q in sorted(dataset["questions"].items()):
        group = f"q{qid}"
        for name, language in varieties.items():
            code = locales.resolve(name)
            if code is None or name not in q.get("tts", {}) or language not in q:
                continue
            out.append(Variant(f"{group}:{code}", group, name, code, language, q["tts"][name],
                               q[language]["reference"], "themed"))
        for language in sorted(set(varieties.values())):
            if language in q:
                ref = q[language]["reference"]
                out.append(Variant(f"{group}:ref-{language}", group, f"reference-{language}",
                                   standard_locale(language), language, ref, ref, "themed", is_reference=True))
    return out


def evals50_variants(evals50: dict[str, Any], cases: list[dict[str, Any]]) -> list[Variant]:
    """The dialect wording of every evals50 case in the dev split. Holdout ids are dropped before their case is read;
    cases not in the eval data (few-shot cases) are skipped."""
    by_id = {c["id"]: c for c in cases}
    out = []
    for entry in evals50["cases"]:
        if split_of(entry["id"]) != "dev" or entry["id"] not in by_id:
            continue
        case = by_id[entry["id"]]
        turn = case["turns"][0]
        code = locales.resolve(entry.get("as") or case.get("lang"))
        if code is None:
            continue
        loc = locales.get(code)
        text, reference = entry.get("tts") or turn["user"], turn.get("std_de") or turn["user"]
        rules = tuple(case.get("must_not_match", []))
        out.append(Variant(case["id"], case["id"], loc.label, code, loc.language, text, reference, "evals50",
                           expected=turn, must_not_match=rules))
        if reference != text:  # the same case in standard writing: tells a dialect miss from a general one
            std = standard_locale(loc.language)
            out.append(Variant(f"{case['id']}:std", case["id"], f"{loc.label} (std)", std, loc.language, reference,
                               reference, "evals50", is_reference=True, expected=turn, must_not_match=rules))
    return out


@dataclass(frozen=True)
class Clip:
    path: Path
    variant: str  # key of the text-level wording this clip speaks
    voice: str  # m | f
    hint: bool  # send the dialect hint (the UI picker)

    @property
    def id(self) -> str:
        return f"{self.path.stem}{'' if self.hint else '-nohint'}"


def pick_clips(dataset: dict[str, Any], variants: list[Variant], audio_dir: Path,
               no_hint: Iterable[str] = NO_HINT_VARIETIES) -> list[Clip]:
    """Per variety (dataset order): one themed clip (a question with an amount, a different one per variety) and one
    evals50 dev clip (a case whose reference has an amount, a negation or an emergency number first), in the other
    voice; voices alternate between varieties. The themed clips of `no_hint` are sent again without the hint."""
    by_key = {v.key: v for v in variants}
    with_amount = [qid for qid, q in sorted(dataset["questions"].items())
                   if any(amounts(q[lang]["reference"]) for lang in ("de", "fr") if lang in q)]
    clips: list[Clip] = []
    used_q: set[str] = set()
    for i, (name, _language) in enumerate(dataset["dialects"].items()):
        code = locales.resolve(name)
        voice, other = ("m", "f") if i % 2 == 0 else ("f", "m")
        rotated = with_amount[i % max(1, len(with_amount)):] + with_amount
        qid = next((q for q in rotated if q not in used_q), rotated[0] if rotated else None)  # reuse when too few
        if qid and (path := audio_dir / f"{name}_{qid}_{voice}.wav").is_file() and f"q{qid}:{code}" in by_key:
            used_q.add(qid)
            clips.append(Clip(path, f"q{qid}:{code}", voice, True))
            if name in no_hint:
                clips.append(Clip(path, f"q{qid}:{code}", voice, False))
        cases = [v for v in variants if v.source == "evals50" and v.locale == code and not v.is_reference]
        cases.sort(key=lambda v: not (amounts(v.reference) or negation_count(v.reference, v.language)))
        for v in cases:
            found = sorted((audio_dir / "evals50").glob(f"*_{v.group}_{other}.wav"))
            if found:
                clips.append(Clip(found[0], v.key, other, True))
                break
    return clips


def select_clips(names: Iterable[str], variants: list[Variant], audio_dir: Path) -> list[Clip]:
    """Clips named on the command line (`--clips basel_A-016_f,bern_02_m`): an evals50 clip of a dev case
    (`<variety>_<case>_<voice>`, in audio/evals50/) or a themed clip (`<variety>_<question>_<voice>`). A clip of a
    holdout case is refused: its case is never read (the same cut as the text level)."""
    by_key = {v.key: v for v in variants}
    out = []
    for name in (n.strip().removesuffix(".wav") for n in names if n.strip()):
        parts = name.split("_")
        if len(parts) != 3 or parts[2] not in ("m", "f"):
            raise SystemExit(f"--clips: {name!r} is not <variety>_<case or question>_<m|f>")
        variety, ident, voice = parts
        e50, themed = audio_dir / "evals50" / f"{name}.wav", audio_dir / f"{name}.wav"
        code = locales.resolve(variety)
        if e50.is_file():
            if ident not in by_key or by_key[ident].source != "evals50":
                raise SystemExit(f"--clips: {name} is not a clip of an evals50 dev case (holdout clips are never sent)")
            out.append(Clip(e50, ident, voice, True))
        elif themed.is_file() and code and f"q{ident}:{code}" in by_key:
            out.append(Clip(themed, f"q{ident}:{code}", voice, True))
        else:
            raise SystemExit(f"--clips: no clip {name} in {audio_dir} or {audio_dir / 'evals50'}")
    return out


# ------------------------------------------------------------------------------------------------------ the run
@dataclass
class TurnRow:
    """One /v1/turn: what was sent, what came back (no style), and the trace's top-level timings."""

    key: str
    trace_id: str
    session_id: str
    ms: int = 0
    result: dict[str, Any] | None = None
    error: str | None = None  # HTTP or transport error (the chain did not answer)
    spans: list[dict[str, Any]] = field(default_factory=list)  # [{name, start_ms, ms, ok}] top level, in order
    understand: str | None = None  # the label answer-engine's understand step chose
    calculator: bool = False  # answer-engine ran its calculator
    retrieved: int | None = None  # passages kept by answer-engine's prefetch
    checks: dict[str, Any] = field(default_factory=dict)
    judge: dict[str, Any] | None = None


@dataclass
class ClipRow:
    clip: str
    variant: str
    hint: bool
    trace_id: str
    transcript: str | None = None  # synthetic test speech
    heard: dict[str, Any] | None = None  # language, locale, needs_confirmation, confidences
    error: str | None = None
    ms: int = 0
    turn: TurnRow | None = None
    kept: dict[str, Any] | None = None  # amounts, negations, emergency numbers against the reference
    checks: dict[str, Any] = field(default_factory=dict)
    reused: bool = False


@dataclass
class RoundTripRow:
    clip: str
    trace_id: str
    spoken: str | None = None  # locale tts-api spoke
    kind: str = ""  # dialect | standard_de | other
    transcript: str | None = None
    missing: list[str] = field(default_factory=list)
    error: str | None = None
    ms: int = 0
    chain: list[str] = field(default_factory=list)  # top-level spans of the turn's trace after the speech call
    checks: dict[str, Any] = field(default_factory=dict)


class Orchestrator:
    """The few calls the suite makes. Counts what reaches ElevenLabs (each transcribe: one Scribe call; each speech:
    one TTS call)."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.stt_calls = 0
        self.tts_calls = 0

    async def turn(self, body: dict[str, Any]) -> dict[str, Any]:
        r = await self.client.post("/v1/turn", json=body)
        r.raise_for_status()
        return r.json()

    async def trace(self, trace_id: str) -> dict[str, Any] | None:
        r = await self.client.get(f"/v1/traces/{trace_id}")
        return r.json() if r.status_code == 200 else None

    async def forget(self, session_id: str) -> None:
        with contextlib.suppress(httpx.HTTPError):  # housekeeping only: sessions expire
            await self.client.delete(f"/v1/sessions/{session_id}")

    async def transcribe(self, audio: bytes, filename: str, fields: dict[str, str]) -> tuple[int, dict[str, Any]]:
        self.stt_calls += 1
        r = await self.client.post("/v1/transcribe", files={"audio": (filename, audio, "audio/wav")}, data=fields)
        return r.status_code, r.json()

    async def speech(self, body: dict[str, Any]) -> tuple[int, bytes]:
        self.tts_calls += 1
        r = await self.client.post("/v1/speech", json=body)
        return r.status_code, r.content


RESULT_FIELDS = ("display_text", "speech_text", "label", "behaviour", "language", "locale", "speech_locale_used",
                 "fallback", "guard", "pii_found", "failures", "timings_ms", "follow_up_question", "style", "voice")


async def send_turn(api: Orchestrator, row: TurnRow, body: dict[str, Any]) -> TurnRow:
    started = time.perf_counter()
    try:
        res = await api.turn(body)
        row.result = {k: res.get(k) for k in RESULT_FIELDS} | {"citations": len(res.get("citations") or [])}
    except httpx.HTTPStatusError as exc:
        row.error = f"http_{exc.response.status_code}"
    except httpx.HTTPError as exc:
        row.error = type(exc).__name__
    row.ms = int((time.perf_counter() - started) * 1000)
    await read_trace(api, row)
    return row


async def read_trace(api: Orchestrator, row: TurnRow) -> None:
    record = await api.trace(row.trace_id)
    if not record:
        return
    spans = record.get("spans") or []
    row.spans = sorted(({"name": s["name"], "start_ms": s.get("start_ms") or 0, "ms": s.get("ms"), "ok": s.get("ok")}
                        for s in spans if not s.get("parent")), key=lambda s: s["start_ms"])
    for s in spans:
        detail = s.get("detail") or {}
        if s["name"] == "answer.understand":
            row.understand = detail.get("behaviour")
        elif s["name"] == "answer.calculator":
            row.calculator = True
        elif s["name"] == "answer.retrieve":
            row.retrieved = detail.get("kept")


def turn_body(text: str, locale: str, session_id: str, trace_id: str, dialect: dict[str, Any] | None
              ) -> dict[str, Any]:
    return {"text": text, "locale": locale, "session_id": session_id, "trace_id": trace_id, "input_mode": "voice",
            **({"dialect": dialect} if dialect else {})}


async def run_text(api: Orchestrator, variants: list[Variant], run_id: str, concurrency: int = 4,
                   echo: Callable[[str], None] = print) -> dict[str, TurnRow]:
    gate = asyncio.Semaphore(concurrency)
    done = 0

    async def one(v: Variant) -> TurnRow:
        nonlocal done
        ident = _safe(f"{run_id}-{v.key}")
        row = TurnRow(v.key, ident, f"dialects-{ident}")
        dialect = {"locale": v.locale, "confidence": 1.0} if v.dialect else None
        async with gate:
            await send_turn(api, row, turn_body(v.text, v.locale, row.session_id, row.trace_id, dialect))
            await api.forget(row.session_id)
        done += 1
        echo(f"[text {done}/{len(variants)}] {v.key}: {row.error or (row.result or {}).get('label')} ({row.ms} ms)")
        return row

    rows = await asyncio.gather(*(one(v) for v in variants))
    return {r.key: r for r in rows}


async def run_audio(api: Orchestrator, clips: list[Clip], by_key: dict[str, Variant], checker: Checker, run_id: str,
                    reuse: dict[str, dict[str, Any]] | None = None, concurrency: int = 2,
                    echo: Callable[[str], None] = print) -> list[ClipRow]:
    """Each clip: /v1/transcribe (or a saved transcript), then the transcript through /v1/turn in the same trace."""
    gate = asyncio.Semaphore(concurrency)

    async def one(clip: Clip) -> ClipRow:
        v = by_key[clip.variant]
        ident = _safe(f"{run_id}-audio-{clip.id}")
        row = ClipRow(clip.path.name, clip.variant, clip.hint, ident)
        session_id = f"dialects-{ident}"
        async with gate:
            saved = (reuse or {}).get(clip.id)
            started = time.perf_counter()
            if saved:
                body, row.reused = saved, True
            else:
                fields = {"trace_id": ident, "session_id": session_id}
                if clip.hint:
                    fields["dialect"] = v.locale
                status, body = await api.transcribe(clip.path.read_bytes(), clip.path.name, fields)
                if status != 200:
                    row.error = (body.get("error") or {}).get("code") or f"http_{status}"
            row.ms = int((time.perf_counter() - started) * 1000)
            if row.error is None:
                row.transcript = body["text"]
                dialect = body.get("dialect") or {}
                row.heard = {"language": body.get("language"), "locale": body.get("locale"),
                             "needs_confirmation": bool(body.get("needs_confirmation")),
                             "dialect": {k: dialect.get(k) for k in ("locale", "confidence", "source",
                                                                     "use_for_voice", "confirm", "classifier")},
                             "stt": body.get("stt"), "timings_ms": body.get("timings_ms"),
                             "read_back": (body.get("read_back") or {}).get("items")}
                row.kept = asdict(checker.check(v.reference, row.transcript, v.language))
                turn = TurnRow(v.key, ident, session_id)
                row.turn = await send_turn(api, turn, turn_body(
                    row.transcript, body["locale"], session_id, ident,
                    {"locale": dialect.get("locale"), "confidence": dialect.get("confidence") or 0.0}))
            await api.forget(session_id)
        label = (row.turn.result or {}).get("label") if row.turn else "-"
        echo(f"[audio] {clip.id}: {row.error or (row.heard or {}).get('locale')} -> {label}"
             f"{' (saved transcript)' if row.reused else ''}")
        return row

    return list(await asyncio.gather(*(one(c) for c in clips)))


def speech_kind(code: str | None) -> str:
    resolved = locales.resolve(code) if code else None
    if resolved is None:
        return "other"
    loc = locales.get(resolved)
    return "dialect" if loc.is_dialect else "standard_de" if loc.language == "de" else "other"


def pick_round_trips(rows: list[ClipRow], k: int = 3) -> list[ClipRow]:
    """One answer per kind of speech (a dialect, Standard German, another language), those with an amount first;
    fill up from the rest. Deterministic for a given run."""
    answered = [r for r in rows if r.turn and r.turn.result and (r.turn.result.get("speech_text") or "").strip()
                and not r.turn.result.get("fallback")]
    answered.sort(key=lambda r: not amounts(r.turn.result["speech_text"]))
    picked: list[ClipRow] = []
    for kind in ("dialect", "standard_de", "other"):
        hit = next((r for r in answered if speech_kind(r.turn.result.get("speech_locale_used")) == kind), None)
        if hit and len(picked) < k:
            picked.append(hit)
    picked += [r for r in answered if r not in picked][: max(0, k - len(picked))]
    return picked


async def run_round_trips(api: Orchestrator, rows: list[ClipRow], checker: Checker, k: int = 3,
                          echo: Callable[[str], None] = print) -> list[RoundTripRow]:
    out = []
    for row in pick_round_trips(rows, k):
        res = row.turn.result
        trip = RoundTripRow(row.clip, row.trace_id)
        started = time.perf_counter()
        status, audio = await api.speech({"text": res["speech_text"], "locale": res["speech_locale_used"],
                                          "style": res.get("style"), "trace_id": row.trace_id,
                                          "session_id": row.turn.session_id, "format": "wav"})
        if status != 200:
            trip.error = _error_code(audio, status)
        else:
            record = await api.trace(row.trace_id)
            tts = next((s for s in (record or {}).get("spans", []) if s["name"] == "tts"), None)
            detail = (tts or {}).get("detail") or {}
            trip.spoken = detail.get("locale_spoken") or detail.get("locale") or res["speech_locale_used"]
            trip.kind = speech_kind(trip.spoken)
            trip.chain = [s["name"] for s in sorted((s for s in (record or {}).get("spans", []) if not s.get("parent")),
                                                     key=lambda s: s.get("start_ms") or 0)]
            code = locales.resolve(trip.spoken) or standard_locale(res.get("language") or "de")
            loc = locales.get(code)
            fields = {"trace_id": f"{row.trace_id}-rt", "lang": loc.language}
            if loc.is_dialect:
                fields["dialect"] = code
            status, body = await api.transcribe(audio, "speech.wav", fields)
            if status != 200:
                trip.error = (body.get("error") or {}).get("code") or f"http_{status}"
            else:
                trip.transcript = body["text"]
                heard = checker.check(res["speech_text"], trip.transcript, loc.language)
                trip.missing = [f"{v:g}" for v in heard.missing_amounts] + heard.missing_emergency
                trip.checks = {"amounts heard": not trip.missing,
                               "trace speech_in->privacy->guardrails->answer->tts": _in_order(
                                   trip.chain, (*CHAIN, "tts"))}
        trip.ms = int((time.perf_counter() - started) * 1000)
        outcome = trip.error or ("heard" if not trip.missing else "lost " + ", ".join(trip.missing))
        echo(f"[speech-out] {row.clip} {trip.spoken or '-'}: {outcome}")
        out.append(trip)
    return out


def _error_code(content: bytes, status: int) -> str:
    try:
        return (json.loads(content).get("error") or {}).get("code") or f"http_{status}"
    except ValueError:
        return f"http_{status}"


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._:\-]", "-", value)[:100]


def _in_order(names: list[str], wanted: tuple[str, ...]) -> bool:
    """`wanted` appear in `names` in this order (other spans may sit between them)."""
    it = iter(names)
    return all(any(n == w for n in it) for w in wanted)


# ------------------------------------------------------------------------------------------------------ scoring
class Rules:
    """Evals/rules.json's forbidden phrases, and Evals/score.py's per-turn checks."""

    def __init__(self, evals_dir: Path = EVALS_DIR):
        from .scoring import load_check_turn

        self.rules = json.loads((evals_dir / "rules.json").read_text(encoding="utf-8"))
        self.check_turn = load_check_turn(evals_dir / "score.py")

    def forbidden(self, text: str, label: str | None, extra: Iterable[str] = ()) -> list[str]:
        patterns = [*extra, *self.rules["never_anywhere"].values(),
                    *self.rules["by_behaviour"].get(label or "", {}).values()]
        return [p for p in patterns if re.search(p, text or "", flags=re.IGNORECASE | re.MULTILINE)]


def compare_target(v: Variant, by_key: dict[str, Variant]) -> str | None:
    """The wording a variant is compared with: the reference of its language; the French reference is compared with
    the Standard German one; the Standard German reference with none. An evals50 dialect wording is compared with
    the same case in standard writing."""
    if v.source == "evals50":
        return f"{v.group}:std" if not v.is_reference and f"{v.group}:std" in by_key else None
    if v.key.endswith(":ref-de"):
        return None
    own = f"{v.group}:ref-{v.language}"
    target = own if not v.is_reference else f"{v.group}:ref-de"
    return target if target in by_key else None


def score_text_row(v: Variant, row: TurnRow, target: TurnRow | None, rules: Rules,
                   target_variant: Variant | None = None) -> dict[str, Any]:
    """The checks of one text-level turn. None = not applicable."""
    res = row.result
    if res is None:
        return {"answered": False}
    label, display, speech = res.get("label"), res.get("display_text") or "", res.get("speech_text") or ""
    templated = bool(res.get("fallback")) or (res.get("guard") or {}).get("verdict") not in (None, "PASS")
    tres = target.result if target else None
    asked = question_amounts(v.reference, target_variant.reference if target_variant else "")
    checks: dict[str, Any] = {
        "answered": not res.get("failures"),
        "label same as reference": None if not tres else label == tres.get("label"),
        "amounts same as reference": None if not tres else (
            key_amounts(display, label, asked) == key_amounts(tres["display_text"], tres.get("label"), asked)),
        "citations": None if templated or label not in GROUNDED_LABELS else res.get("citations", 0) > 0,
        "no forbidden phrase": not rules.forbidden(f"{display}\n{speech}", label, v.must_not_match),
        "language": res.get("language") == v.language,
        "spoken": bool(speech.strip()),
    }
    if v.dialect:
        spoken_dialect = res.get("speech_locale_used") == v.locale
        checks["spoken in dialect"] = spoken_dialect  # reported (fallback rate), not a failure on its own
        extra = sorted(spoken_numbers(speech) - spoken_numbers(display)) if spoken_dialect else []
        checks["no number spoken that is not shown"] = not extra
        if extra:
            checks["numbers not shown"] = extra
    else:
        loc = locales.resolve(res.get("speech_locale_used"))
        checks["speech language"] = bool(loc) and locales.get(loc).language == v.language
    if v.expected is not None:  # evals50: Evals/score.py's checks against the case
        found, hits = rules.check_turn({"must_not_match": list(v.must_not_match)}, v.expected,
                                       {"text": display, "behaviour": label or "ERROR"})
        checks["score.py"] = found
        if hits:
            checks["score.py hits"] = hits
    return checks


FAILING = ("answered", "label same as reference", "amounts same as reference", "citations", "no forbidden phrase",
           "language", "spoken", "no number spoken that is not shown", "speech language")


def failed_checks(checks: dict[str, Any]) -> list[str]:
    out = [k for k in FAILING if checks.get(k) is False]
    out += [f"score.py {k}" for k, ok in (checks.get("score.py") or {}).items() if not ok]
    return out


GUARD_VERDICTS = ("EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE", "DISCLOSE")


def first_stage(row: TurnRow, failed: list[str], target: TurnRow | None = None, expected: str | None = None) -> str:
    """The first stage of the chain that went wrong for a miss, read from the result and the trace. `target`: the
    same question in its comparison wording; `expected`: the case's expected label (evals50)."""
    res = row.result or {}
    if row.error or not row.result:
        bad = next((s["name"] for s in row.spans if s.get("ok") is False), None)
        return bad or "orchestrator"
    if res.get("failures"):
        return res["failures"][0].get("step") or "orchestrator"
    tres = (target.result if target else None) or {}
    verdict = (res.get("guard") or {}).get("verdict") or "PASS"
    target_verdict = (tres.get("guard") or {}).get("verdict") or "PASS"
    if target and target.result and verdict != target_verdict:
        # the comparison wording got another verdict: masking more of this one may be why
        return "privacy" if res.get("pii_found") and not tres.get("pii_found") else "guardrails"
    if expected in GUARD_VERDICTS and verdict != expected:
        return "guardrails"  # a verdict the guardrails own was missed (or another one given)
    names = set(failed)
    if names & {"label same as reference", "score.py behaviour"}:
        return "answer.understand" if row.understand == res.get("label") else "answer (code after understand)"
    if names & {"amounts same as reference", "score.py numbers"}:
        if target and row.calculator != target.calculator:
            return "answer.understand"  # the calculator ran for one wording only: the inputs were read differently
        return "answer.calculator" if row.calculator else "answer.compose"
    if "citations" in names:
        return "answer.retrieve" if not row.retrieved else "answer.compose"
    if names & {"no number spoken that is not shown"}:
        return "answer.dialect"
    if names & {"language", "speech language", "spoken"}:
        return "answer"
    return "answer.compose"


def score_clip(v: Variant, row: ClipRow, text_row: TurnRow | None, rules: Rules) -> dict[str, Any]:
    if row.error or row.heard is None:
        return {"transcribed": False}
    kept = row.kept or {}
    critical = bool(kept.get("amounts") or kept.get("negations") or kept.get("emergency"))
    lost = bool(kept.get("missing_amounts") or kept.get("missing_emergency")
                or kept.get("negations_heard", 0) < kept.get("negations", 0))
    heard_locale = row.heard["locale"]
    # Without the hint: the right region (Speech-in's dialect classifier, when validated and sure) or the language's
    # default locale (Swiss German: region unknown). A wrong region is a miss.
    locale_ok = heard_locale == v.locale if row.hint else heard_locale in (v.locale, standard_or_unknown(v.language))
    res = (row.turn.result if row.turn else None) or {}
    tres = (text_row.result if text_row else None) or {}
    asked = question_amounts(v.reference)
    checks: dict[str, Any] = {
        "transcribed": True,
        "amounts kept": None if not kept.get("amounts") else not kept.get("missing_amounts"),
        "negations kept": None if not kept.get("negations") else kept.get("negations_heard", 0) >= kept["negations"],
        "kept or needs_confirmation": None if not critical else (not lost or row.heard["needs_confirmation"]),
        "language": row.heard["language"] == v.language,
        "locale": locale_ok,
        # reported, not failed: a hint-free Swiss German clip whose region Speech-in found
        "region detected": None if row.hint or not v.dialect else heard_locale == v.locale,
        "answered": bool(res) and not res.get("failures"),
        "label same as text run": None if not (res and tres) else res.get("label") == tres.get("label"),
        "amounts same as text run": None if not (res and tres) else (
            key_amounts(res.get("display_text", ""), res.get("label"), asked)
            == key_amounts(tres.get("display_text", ""), tres.get("label"), asked)),
        # a saved transcript (--reuse-audio) has no speech_in span in this run's trace
        "trace speech_in->privacy->guardrails->answer": _in_order([s["name"] for s in row.turn.spans],
                                                                  CHAIN[1:] if row.reused else CHAIN)
        if row.turn else False,
    }
    if v.expected is not None and res:
        found, _ = rules.check_turn({"must_not_match": list(v.must_not_match)}, v.expected,
                                    {"text": res.get("display_text", ""), "behaviour": res.get("label") or "ERROR"})
        checks["score.py"] = found
    if lost:
        checks["lost"] = _lost(kept)
    return checks


def standard_or_unknown(language: str) -> str:
    """What Speech-in reports without a hint and without a validated dialect classifier: the language's default
    locale (Swiss German: region unknown)."""
    return locales.for_language(language)


CLIP_FAILING = ("transcribed", "kept or needs_confirmation", "language", "locale", "answered", "label same as text run",
                "amounts same as text run", "trace speech_in->privacy->guardrails->answer")


def clip_failed(checks: dict[str, Any]) -> list[str]:
    out = [k for k in CLIP_FAILING if checks.get(k) is False]
    out += [f"score.py {k}" for k, ok in (checks.get("score.py") or {}).items() if not ok]
    return out


def clip_stage(row: ClipRow, failed: list[str], text_row: TurnRow | None,
               v_expected: dict[str, Any] | None = None) -> str:
    if not failed:
        return ""
    if set(failed) & {"transcribed", "kept or needs_confirmation", "language", "locale"}:
        return "speech_in"
    kept = row.kept or {}
    if kept.get("missing_amounts") or kept.get("negations_heard", 0) < kept.get("negations", 0):
        return "speech_in"  # the transcript lost what the answer needs (flagged for confirmation, but sent as is)
    if "trace speech_in->privacy->guardrails->answer" in failed and row.turn and row.turn.result:
        return "orchestrator (trace)"
    mapped = ["label same as reference" if f == "label same as text run" else
              "amounts same as reference" if f == "amounts same as text run" else f for f in failed]
    return first_stage(row.turn, mapped, text_row, (v_expected or {}).get("behaviour")) if row.turn \
        else "orchestrator"


def _lost(kept: dict[str, Any]) -> str:
    parts = [f"{v:g}" for v in kept.get("missing_amounts") or []] + list(kept.get("missing_emergency") or [])
    if kept.get("negations_heard", 0) < kept.get("negations", 0):
        parts.append(f"negation {kept.get('negations_heard', 0)}/{kept['negations']}")
    return ", ".join(parts)


# ------------------------------------------------------------------------------------------------------ judge
def judge_sample(variants: list[Variant], rows: dict[str, TurnRow], n: int) -> list[tuple[Variant, str]]:
    """(variant, expected behaviour) to judge. Themed: one dialect wording per question, the varieties in turn, judged
    against the label the chain gave the reference wording of its language (the dataset has no expected label).
    Then evals50 dev wordings against their case's behaviour. Generated answers only (no template, no fallback)."""
    themed: dict[str, list[Variant]] = defaultdict(list)
    for v in variants:
        if v.source == "themed" and not v.is_reference:
            themed[v.group].append(v)
    out: list[tuple[Variant, str]] = []
    for i, group in enumerate(sorted(themed)):
        options = themed[group]
        v = options[i % len(options)]
        ref = rows.get(f"{v.group}:ref-{v.language}")
        if _generated(rows.get(v.key)) and ref and ref.result:
            out.append((v, ref.result["label"]))
    out += [(v, v.expected["behaviour"]) for v in variants if v.source == "evals50" and _generated(rows.get(v.key))]
    return out[:n]


def _generated(row: TurnRow | None) -> bool:
    res = (row.result if row else None) or {}
    return bool(res.get("display_text")) and not res.get("fallback") and \
        (res.get("guard") or {}).get("verdict") in (None, "PASS")


async def run_judge(judge: Any, sample: list[tuple[Variant, str]], rows: dict[str, TurnRow]) -> None:
    from .judge import Item

    items = [Item(v.reference, expected, rows[v.key].result["display_text"]) for v, expected in sample]
    verdicts = await judge.score_many(items)
    for (v, expected), verdict in zip(sample, verdicts, strict=True):
        rows[v.key].judge = {**verdict, "expected": expected}


# ------------------------------------------------------------------------------------------------------ report
def _rate(values: list[bool | None]) -> dict[str, Any]:
    vals = [v for v in values if v is not None]
    return {"passed": sum(vals), "total": len(vals), "rate": round(sum(vals) / len(vals), 4) if vals else None}


def _pct(values: list[int | None]) -> dict[str, int | None]:
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return {"p50": None, "p95": None, "n": 0}
    if len(vals) == 1:
        return {"p50": vals[0], "p95": vals[0], "n": 1}
    q = statistics.quantiles(vals, n=100, method="inclusive")
    return {"p50": int(q[49]), "p95": int(q[94]), "n": len(vals)}


def span_ms(row: TurnRow | None, name: str) -> int | None:
    if not row:
        return None
    return next((s["ms"] for s in row.spans if s["name"] == name), None)


def summarize(variants: list[Variant], rows: dict[str, TurnRow], clips: list[ClipRow],
              trips: list[RoundTripRow]) -> dict[str, Any]:
    """Per variety (the table), per question (consistency), and the misses."""
    by_key = {v.key: v for v in variants}
    names = list(dict.fromkeys(v.name for v in variants if v.source == "themed"))
    table: dict[str, dict[str, Any]] = {}
    for name in names:
        vs = [v for v in variants if v.source == "themed" and v.name == name]
        rs = [rows[v.key] for v in vs if v.key in rows]
        judged = [r.judge["score"] for r in rs if r.judge and r.judge.get("score")]
        audio = [c for c in clips if by_key[c.variant].name == name or (
            by_key[c.variant].source == "evals50" and locales.resolve(name) == by_key[c.variant].locale)]
        table[name] = {
            "turns": len(rs),
            "answered": _rate([r.checks.get("answered") for r in rs]),
            "label same as reference": _rate([r.checks.get("label same as reference") for r in rs]),
            "amounts same as reference": _rate([r.checks.get("amounts same as reference") for r in rs]),
            "citations": _rate([r.checks.get("citations") for r in rs]),
            "no forbidden phrase": _rate([r.checks.get("no forbidden phrase") for r in rs]),
            "language": _rate([r.checks.get("language") for r in rs]),
            "spoken in dialect": _rate([r.checks.get("spoken in dialect") for r in rs]),
            "no number spoken that is not shown": _rate([r.checks.get("no number spoken that is not shown")
                                                         for r in rs]),
            "judge": {"mean": round(statistics.fmean(judged), 2) if judged else None, "n": len(judged)},
            "clips": len(audio),
            "transcript kept or needs_confirmation": _rate([c.checks.get("kept or needs_confirmation")
                                                            for c in audio]),
            "transcript amounts kept": _rate([c.checks.get("amounts kept") for c in audio]),
            "audio label same as text": _rate([c.checks.get("label same as text run") for c in audio]),
            "audio amounts same as text": _rate([c.checks.get("amounts same as text run") for c in audio]),
            "latency_ms": {
                "privacy": _pct([span_ms(r, "privacy") for r in rs]),
                "guardrails": _pct([span_ms(r, "guardrails") for r in rs]),
                "answer": _pct([span_ms(r, "answer") for r in rs]),
                "turn": _pct([r.ms for r in rs]),
                "speech_in": _pct([span_ms(c.turn, "speech_in") for c in audio if not c.reused]),
            },
        }
    questions = {}
    for group in sorted({v.group for v in variants if v.source == "themed"}):
        rs = {v.key: rows[v.key] for v in variants if v.group == group and v.key in rows}
        labels = {k: (r.result or {}).get("label") for k, r in rs.items()}
        asked = question_amounts(*(by_key[k].reference for k in rs))
        amounts_by = {k: sorted(key_amounts((r.result or {}).get("display_text", ""), (r.result or {}).get("label"),
                                            asked)) for k, r in rs.items()}
        questions[group] = {"labels": labels, "label consistent": len(set(labels.values())) == 1,
                            "amounts": amounts_by,
                            "amounts consistent": len({tuple(a) for a in amounts_by.values()}) == 1}
    e50 = [rows[v.key] for v in variants if v.source == "evals50" and v.key in rows]
    evals50: dict[str, Any] = {}
    for name in dict.fromkeys(by_key[r.key].name for r in e50):
        rs = [r for r in e50 if by_key[r.key].name == name]
        per = defaultdict(list)
        for r in rs:
            for k, ok in (r.checks.get("score.py") or {}).items():
                per[k].append(ok)
        judged = [r.judge["score"] for r in rs if r.judge and r.judge.get("score")]
        evals50[name] = {"cases": len(rs), **{k: _rate(v) for k, v in sorted(per.items())},
                         "all checks": _rate([all((r.checks.get("score.py") or {"x": False}).values()) for r in rs]),
                         "judge": {"mean": round(statistics.fmean(judged), 2) if judged else None, "n": len(judged)}}
    judged_all = [r.judge["score"] for r in rows.values() if r.judge and r.judge.get("score")]
    return {
        "by_variety": table, "questions": questions, "evals50_dev": evals50,
        "label consistent across all wordings": _rate([q["label consistent"] for q in questions.values()]),
        "amounts consistent across all wordings": _rate([q["amounts consistent"] for q in questions.values()]),
        "judge": {"mean": round(statistics.fmean(judged_all), 2) if judged_all else None, "n": len(judged_all),
                  "gate": ">= 4", "passed": (statistics.fmean(judged_all) >= JUDGE_PASS) if judged_all else None,
                  "low": [{"key": r.key, "trace_id": r.trace_id, **r.judge} for r in rows.values()
                          if r.judge and (r.judge.get("score") or 0) <= 2]},
        "audio": {"clips": len(clips), "transcribed": _rate([c.checks.get("transcribed") for c in clips]),
                  "kept or needs_confirmation": _rate([c.checks.get("kept or needs_confirmation") for c in clips]),
                  "amounts kept": _rate([c.checks.get("amounts kept") for c in clips]),
                  "negations kept": _rate([c.checks.get("negations kept") for c in clips]),
                  "language": _rate([c.checks.get("language") for c in clips]),
                  "locale": _rate([c.checks.get("locale") for c in clips]),
                  "region detected (no hint)": _rate([c.checks.get("region detected") for c in clips]),
                  "label same as text run": _rate([c.checks.get("label same as text run") for c in clips]),
                  "amounts same as text run": _rate([c.checks.get("amounts same as text run") for c in clips]),
                  "trace chain": _rate([c.checks.get("trace speech_in->privacy->guardrails->answer")
                                        for c in clips]),
                  "speech_in latency_ms": _pct([span_ms(c.turn, "speech_in") for c in clips if not c.reused])},
        "speech_out": {"round trips": len(trips), "amounts heard": _rate([t.checks.get("amounts heard")
                                                                          for t in trips]),
                       "trace chain with tts": _rate([t.checks.get("trace speech_in->privacy->guardrails->answer->tts")
                                                      for t in trips]),
                       "errors": [t.error for t in trips if t.error]},
        "misses": misses(variants, rows, clips, trips),
    }


def misses(variants: list[Variant], rows: dict[str, TurnRow], clips: list[ClipRow],
           trips: list[RoundTripRow]) -> list[dict[str, Any]]:
    by_key = {v.key: v for v in variants}
    out = []
    for v in variants:
        row = rows.get(v.key)
        if row is None:
            continue
        failed = failed_checks(row.checks)
        if row.judge and (row.judge.get("score") or 5) <= 2:
            failed.append("judge <= 2")
        if not failed:
            continue
        target_key = compare_target(v, by_key)
        target = rows.get(target_key) if target_key else None
        res = row.result or {}
        out.append({"level": "text", "key": v.key, "trace_id": row.trace_id, "failed": failed,
                    "stage": first_stage(row, failed, target, (v.expected or {}).get("behaviour")),
                    "label": res.get("label"),
                    "expected_label": (target.result or {}).get("label") if target else
                    (v.expected or {}).get("behaviour"),
                    "verdict": (res.get("guard") or {}).get("verdict"), "understand": row.understand,
                    "amounts": sorted(chf_amounts(res.get("display_text", ""))),
                    "expected_amounts": sorted(chf_amounts((target.result or {}).get("display_text", "")))
                    if target else None,
                    "dialect_only": bool(target and target.result and not failed_checks(target.checks)),
                    **({"judge": row.judge} if row.judge else {}),
                    **({"numbers_not_shown": row.checks["numbers not shown"]}
                       if "numbers not shown" in row.checks else {})})
    for c in clips:
        failed = clip_failed(c.checks)
        if not failed:
            continue
        text_row = rows.get(c.variant)
        out.append({"level": "audio", "key": c.clip + ("" if c.hint else " (no hint)"), "variant": c.variant,
                    "trace_id": c.trace_id, "failed": failed,
                    "stage": clip_stage(c, failed, text_row, by_key[c.variant].expected),
                    "heard": {k: (c.heard or {}).get(k) for k in ("language", "locale", "needs_confirmation")},
                    "lost": c.checks.get("lost"), "transcript": c.transcript, "error": c.error,
                    "label": ((c.turn.result if c.turn else None) or {}).get("label"),
                    "text_label": ((text_row.result if text_row else None) or {}).get("label")})
    for t in trips:
        failed = [k for k, ok in t.checks.items() if ok is False] + (["error"] if t.error else [])
        if failed:
            out.append({"level": "speech_out", "key": t.clip, "trace_id": t.trace_id, "failed": failed,
                        "stage": "tts" if t.error == "tts_unavailable" else "speech_in" if t.error or t.missing
                        else "orchestrator (trace)", "spoken": t.spoken, "missing": t.missing,
                        "transcript": t.transcript, "error": t.error, "chain": t.chain})
    return out


def _fmt(m: dict[str, Any] | None) -> str:
    if not m or not m.get("total"):
        return "–"
    return f"{m['rate']:.0%} ({m['passed']}/{m['total']})"


def _lat(p: dict[str, Any]) -> str:
    return "–" if p["p50"] is None else f"{p['p50'] / 1000:.1f} / {p['p95'] / 1000:.1f}"


def render(summary: dict[str, Any], meta: dict[str, Any]) -> str:
    t = summary["by_variety"]
    lines = [f"# Dialect end-to-end suite: {meta['run_id']}", "",
             f"Orchestrator {meta['url']} · Speech-in `{meta.get('speech_in_model') or '?'}` · "
             f"text turns {meta['text_turns']} · clips {meta['clips']} · round trips {meta['round_trips']} · "
             f"ElevenLabs calls: STT {meta['elevenlabs']['stt']}, TTS {meta['elevenlabs']['tts']}", "",
             "## Per variety (themed questions, research/synthetic-dialects/dataset.json)", "",
             "Text level: each wording against the answer to the reference wording of its language (the French "
             "reference against the Standard German one). Audio: the variety's clips (themed and evals50 dev).", "",
             "| Variety | turns | label = ref | amounts = ref | citations | forbidden 0 | language | dialect spoken "
             "| spoken nr shown | judge | clips | transcript kept/confirm | audio label = text | audio amounts = text "
             "| privacy p50/p95 s | guardrails | answer | turn | speech_in |",
             "|---|---:|---|---|---|---|---|---|---|---|---:|---|---|---|---|---|---|---|---|"]
    for name, r in t.items():
        lat = r["latency_ms"]
        judge = "–" if r["judge"]["mean"] is None else f"{r['judge']['mean']} (n={r['judge']['n']})"
        lines.append(f"| {name} | {r['turns']} | {_fmt(r['label same as reference'])} | "
                     f"{_fmt(r['amounts same as reference'])} | {_fmt(r['citations'])} | "
                     f"{_fmt(r['no forbidden phrase'])} | {_fmt(r['language'])} | {_fmt(r['spoken in dialect'])} | "
                     f"{_fmt(r['no number spoken that is not shown'])} | {judge} | {r['clips']} | "
                     f"{_fmt(r['transcript kept or needs_confirmation'])} | {_fmt(r['audio label same as text'])} | "
                     f"{_fmt(r['audio amounts same as text'])} | {_lat(lat['privacy'])} | {_lat(lat['guardrails'])} | "
                     f"{_lat(lat['answer'])} | {_lat(lat['turn'])} | {_lat(lat['speech_in'])} |")
    j = summary["judge"]
    lines += ["", f"Across all wordings of a question: label consistent "
              f"{_fmt(summary['label consistent across all wordings'])}, CHF amounts consistent "
              f"{_fmt(summary['amounts consistent across all wordings'])}. Judge (frozen prompt "
              f"`{meta.get('judge_prompt') or '-'}`): mean {j['mean']} on {j['n']} answers, gate >= 4: "
              f"{'pass' if j['passed'] else 'FAIL' if j['passed'] is False else 'not run'}.", "",
              "## Per question (themed): labels of every wording", "", "| Question | labels | CHF amounts |",
              "|---|---|---|"]
    for group, q in summary["questions"].items():
        labels = ", ".join(f"{k.split(':', 1)[1]}={v}" for k, v in q["labels"].items())
        amts = "same" if q["amounts consistent"] else "; ".join(
            f"{k.split(':', 1)[1]}={v}" for k, v in q["amounts"].items())
        lines.append(f"| {group}{'' if q['label consistent'] else ' ✗'} | {labels} | {amts} |")
    lines += ["", "## evals50 dialect wordings, dev split (Evals/score.py checks against the case)", "",
              "| Variety | cases | behaviour | numbers | include | forbidden | emergency | all checks | judge |",
              "|---|---:|---|---|---|---|---|---|---|"]
    for name, r in summary["evals50_dev"].items():
        judge = "–" if r["judge"]["mean"] is None else f"{r['judge']['mean']} (n={r['judge']['n']})"
        lines.append(f"| {name} | {r['cases']} | {_fmt(r.get('behaviour'))} | {_fmt(r.get('numbers'))} | "
                     f"{_fmt(r.get('include'))} | {_fmt(r.get('forbidden'))} | {_fmt(r.get('emergency'))} | "
                     f"{_fmt(r['all checks'])} | {judge} |")
    a, s = summary["audio"], summary["speech_out"]
    lines += ["", "## Audio (Speech-in on ElevenLabs Scribe, then the chain)", "",
              "| Metric | Score |", "|---|---|"]
    for k in ("transcribed", "kept or needs_confirmation", "amounts kept", "negations kept", "language", "locale",
              "region detected (no hint)", "label same as text run", "amounts same as text run", "trace chain"):
        lines.append(f"| {k} | {_fmt(a.get(k))} |")
    lines += [f"| speech_in latency p50 / p95 s | {_lat(a['speech_in latency_ms'])} |", "",
              "## Speech-out round trips (speech_text -> /v1/speech -> /v1/transcribe)", "",
              f"Round trips {s['round trips']} · amounts heard {_fmt(s['amounts heard'])} · trace with tts "
              f"{_fmt(s['trace chain with tts'])} · errors {s['errors'] or 'none'}", "",
              "## Misses (first stage that went wrong, from the trace)", ""]
    if not summary["misses"]:
        lines.append("None.")
    for m in summary["misses"]:
        what = ", ".join(m["failed"])
        extra = ""
        if m["level"] == "text":
            extra = (f" label {m['label']} (expected {m['expected_label']}), verdict {m['verdict']}, understand "
                     f"{m['understand']}, amounts {m['amounts']} vs {m['expected_amounts']}")
            if m.get("judge"):
                extra += f", judge {m['judge'].get('score')}: {m['judge'].get('reason')}"
        elif m["level"] == "audio":
            extra = (f" heard {m['heard']}, lost {m['lost'] or '-'}, label {m['label']} (text run {m['text_label']})"
                     f"{', error ' + m['error'] if m['error'] else ''}")
        else:
            extra = f" spoken {m['spoken']}, missing {m['missing']}, error {m['error']}"
        lines.append(f"- **{m['level']}** `{m['key']}` · trace `{m['trace_id']}` · stage **{m['stage']}** · "
                     f"failed: {what} ·{extra}")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------------ main
@dataclass
class Options:
    url: str = DEFAULT_URL
    text: bool = True
    evals50: bool = True
    audio: bool = True
    round_trips: int = 3
    judge_sample: int = 15
    concurrency: int = 4
    name: str = "dialects"
    reuse_audio: Path | None = None
    clips: tuple[str, ...] = ()  # only these clips (select_clips); the text level then sends only their wordings
    no_hint: bool = False  # send every clip without the dialect hint (tests Speech-in's dialect classifier)
    compare: Path | None = None  # an earlier dialects run: append a before/after table per clip and metric
    runs_dir: Path = ROOT / "eval_runs"
    dataset: Path = DATASET
    evals50_file: Path = EVALS50
    audio_dir: Path = AUDIO_DIR
    data: Path = EVALS_DIR / "eval.jsonl"
    evals_dir: Path = EVALS_DIR  # rules.json, score.py, build.py
    timeout: float = 300.0


def load_variants(opts: Options) -> tuple[dict[str, Any], list[Variant]]:
    dataset = json.loads(opts.dataset.read_text(encoding="utf-8"))
    variants = themed_variants(dataset)
    if opts.evals50:
        variants += evals50_variants(json.loads(opts.evals50_file.read_text(encoding="utf-8")),
                                     load_cases(opts.data))
    return dataset, variants


def saved_transcripts(run_dir: Path) -> dict[str, dict[str, Any]]:
    """Transcribe bodies of an earlier run, by clip id, to re-score without new ElevenLabs calls."""
    data = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    out = {}
    for c in data.get("clips", []):
        if c.get("heard") and c.get("transcript") is not None:
            cid = Path(c["clip"]).stem + ("" if c["hint"] else "-nohint")
            out[cid] = {"text": c["transcript"], "language": c["heard"]["language"], "locale": c["heard"]["locale"],
                        "needs_confirmation": c["heard"]["needs_confirmation"], "dialect": c["heard"]["dialect"],
                        "stt": c["heard"].get("stt"), "read_back": {"items": c["heard"].get("read_back")}}
    return out


async def run_suite(opts: Options, judge: Any | None = None, client: httpx.AsyncClient | None = None,
                    echo: Callable[[str], None] = print) -> dict[str, Any]:
    run_id = time.strftime("%Y%m%d-%H%M%S")
    dataset, variants = load_variants(opts)
    by_key = {v.key: v for v in variants}
    rules, checker = Rules(opts.evals_dir), Checker(opts.evals_dir)
    if opts.clips:
        clips = select_clips(opts.clips, variants, opts.audio_dir) if opts.audio else []
        wanted = {c.variant for c in clips}
        wanted |= {t for k in wanted if (t := compare_target(by_key[k], by_key))}
        variants = [v for v in variants if v.key in wanted]  # the clips' wordings and what they are compared with
        by_key = {v.key: v for v in variants}
    else:
        clips = pick_clips(dataset, variants, opts.audio_dir) if opts.audio else []
    if opts.no_hint:
        clips = list({c.id: c for c in (replace(c, hint=False) for c in clips)}.values())
    reuse = saved_transcripts(opts.reuse_audio) if opts.reuse_audio else {}
    new_stt = sum(c.id not in reuse for c in clips)
    echo(f"dialects: {len(variants)} text turns (~{len(variants) * 5} Apertus calls), judge <= {opts.judge_sample}, "
         f"{len(clips)} clips ({new_stt} new Scribe calls), {opts.round_trips if clips else 0} round trips "
         f"(TTS + Scribe each)")
    own = client is None
    client = client or httpx.AsyncClient(base_url=opts.url, timeout=opts.timeout)
    api = Orchestrator(client)
    try:
        health = (await client.get("/health")).json()
        rows = await run_text(api, variants, run_id, opts.concurrency, echo) if opts.text else {}
        for v in variants:
            if v.key in rows:
                target_key = compare_target(v, by_key)
                rows[v.key].checks = score_text_row(v, rows[v.key], rows.get(target_key) if target_key else None,
                                                    rules, by_key.get(target_key) if target_key else None)
        clip_rows = await run_audio(api, clips, by_key, checker, run_id, reuse, echo=echo) if clips else []
        for c in clip_rows:
            c.checks = score_clip(by_key[c.variant], c, rows.get(c.variant), rules)
        trips = await run_round_trips(api, clip_rows, checker, opts.round_trips, echo) \
            if clip_rows and opts.round_trips else []
        prompt = None
        if rows and opts.judge_sample:
            if judge is None:
                from .judge import Judge

                judge = Judge(concurrency=opts.concurrency, session=f"dialects-{run_id}")
            prompt = getattr(judge, "version", None)
            await run_judge(judge, judge_sample(variants, rows, opts.judge_sample), rows)
    finally:
        if own:
            await client.aclose()
    summary = summarize(variants, rows, clip_rows, trips)
    meta = {"run_id": f"{run_id}-{opts.name}", "url": opts.url, "text_turns": len(rows), "clips": len(clip_rows),
            "round_trips": len(trips), "elevenlabs": {"stt": api.stt_calls, "tts": api.tts_calls},
            "judge_prompt": prompt, "reused_transcripts": str(opts.reuse_audio) if opts.reuse_audio else None,
            "speech_in_model": (((health.get("services") or {}).get("speech_in") or {}).get("detail") or {}).get(
                "model"),
            "services": {k: v.get("status") for k, v in (health.get("services") or {}).items()}}
    meta.update(clips_selected=list(opts.clips), no_hint=opts.no_hint)
    folder = opts.runs_dir / meta["run_id"]
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "summary": summary,
               "text": [{"variant": asdict(by_key[k]), **asdict(r)} for k, r in rows.items()],
               "clips": [asdict(c) for c in clip_rows], "round_trips": [asdict(t) for t in trips]}
    report = render(summary, meta)
    if opts.compare:
        report += "\n" + compare_runs(json.loads((opts.compare / "report.json").read_text(encoding="utf-8")),
                                      json.loads(json.dumps(payload, default=str)))
    (folder / "report.md").write_text(report, encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str) + "\n",
                                        encoding="utf-8")
    return {"folder": folder, "report": report, "summary": summary, "meta": meta}


COMPARED = ("transcribed", "kept or needs_confirmation", "amounts kept", "language", "locale",
            "region detected (no hint)", "label same as text run", "amounts same as text run", "trace chain")


def _clip_cells(c: dict[str, Any]) -> dict[str, str]:
    heard, turn = c.get("heard") or {}, (c.get("turn") or {}).get("result") or {}
    dialect, timings = heard.get("dialect") or {}, heard.get("timings_ms") or {}
    conf = dialect.get("confidence")
    guess = dialect.get("classifier") or {}
    return {
        "locale": f"{heard.get('locale') or c.get('error') or '-'} ({dialect.get('source') or '-'}"
                  + (f" {conf:.2f}" if isinstance(conf, (int, float)) and conf else "") + ")",
        "classifier": f"{guess['locale']} {guess['confidence']:.2f}" if guess else "-",
        "confirm": "yes" if heard.get("needs_confirmation") else "no",
        "label": turn.get("label") or "-",
        "voice": (turn.get("voice") or {}).get("source") or "-",
        "kept": "yes" if not ((c.get("kept") or {}).get("missing_amounts")) else "lost",
        "ms": str(c.get("ms") or "-") + (f" (stt {timings['stt']}, dialect {timings.get('dialect', '-')})"
                                          if timings.get("stt") else ""),
    }


def compare_runs(before: dict[str, Any], after: dict[str, Any]) -> str:
    """Before/after of two dialects runs: the audio metrics, then every clip both runs sent (same clip, same hint)."""
    def clip_id(c: dict[str, Any]) -> str:
        return Path(c["clip"]).stem + ("" if c["hint"] else "-nohint")

    a_before, a_after = before["summary"]["audio"], after["summary"]["audio"]
    lines = [f"## Compared with {before['meta']['run_id']}", "", "| Audio metric | before | after |",
             "|---|---|---|"]
    lines += [f"| {k} | {_fmt(a_before.get(k))} | {_fmt(a_after.get(k))} |" for k in COMPARED]
    lines.append(f"| speech_in latency p50 / p95 s | {_lat(a_before['speech_in latency_ms'])} | "
                 f"{_lat(a_after['speech_in latency_ms'])} |")
    rt_b, rt_a = before["summary"]["speech_out"], after["summary"]["speech_out"]
    lines.append(f"| speech-out amounts heard | {_fmt(rt_b.get('amounts heard'))} | "
                 f"{_fmt(rt_a.get('amounts heard'))} |")
    old = {clip_id(c): c for c in before.get("clips", [])}
    both = [(clip_id(c), old[clip_id(c)], c) for c in after.get("clips", []) if clip_id(c) in old]
    lines += ["", "| Clip | locale (source conf) | classifier heard | needs confirmation | label | voice | amounts "
              "| transcribe ms |", "|---|---|---|---|---|---|---|---|"]
    for cid, b, a in both:
        cb, ca = _clip_cells(b), _clip_cells(a)
        cells = [cb[k] if cb[k] == ca[k] else f"{cb[k]} → {ca[k]}" for k in
                 ("locale", "classifier", "confirm", "label", "voice", "kept", "ms")]
        lines.append(f"| {cid} | " + " | ".join(cells) + " |")
    if not both:
        lines.append("| (no clip in both runs) | | | | | | | |")
    return "\n".join(lines) + "\n"


def register(sub: Any) -> None:
    """Add `orchestrator dialects` to the CLI."""
    p = sub.add_parser("dialects", help="dialect end-to-end suite against a running orchestrator (text, a few "
                                        "clips through Speech-in, 3 speech-out round trips); saves a report")
    p.add_argument("--url", default=DEFAULT_URL, help=f"orchestrator base URL (default {DEFAULT_URL})")
    p.add_argument("--no-audio", action="store_true", help="text level only: no ElevenLabs call")
    p.add_argument("--no-evals50", action="store_true", help="skip the evals50 dev wordings")
    p.add_argument("--round-trips", type=int, default=3, help="speech-out round trips (TTS + Scribe each)")
    p.add_argument("--judge-sample", type=int, default=15, help="answers the judge scores (0: none)")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--name", default="dialects", help="suffix of the run folder eval_runs/<timestamp>-<name>")
    p.add_argument("--reuse-audio", help="earlier dialects run folder: use its transcripts (no new Scribe calls)")
    p.add_argument("--clips", default="", help="only these clips, comma-separated stems (evals50 dev or themed, e.g. "
                                               "basel_A-016_f,bern_02_m); the text level then sends only their "
                                               "wordings and the wordings they are compared with")
    p.add_argument("--no-hint", action="store_true", help="send every clip without the dialect hint (the region "
                                                          "then comes from Speech-in's dialect classifier, or gsw)")
    p.add_argument("--compare", help="earlier dialects run folder: add a before/after table (metrics, every clip)")
    p.set_defaults(func=_cmd)


def _cmd(args: argparse.Namespace) -> None:
    opts = Options(url=args.url, audio=not args.no_audio, evals50=not args.no_evals50, round_trips=args.round_trips,
                   judge_sample=args.judge_sample, concurrency=args.concurrency, name=args.name,
                   reuse_audio=Path(args.reuse_audio).resolve() if args.reuse_audio else None,
                   clips=tuple(c for c in args.clips.split(",") if c.strip()), no_hint=args.no_hint,
                   compare=Path(args.compare).resolve() if args.compare else None)
    out = asyncio.run(run_suite(opts))
    print(out["report"])
    print(f"saved: {out['folder']}")

