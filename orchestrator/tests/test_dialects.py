"""`orchestrator dialects` (eval/dialects.py): inputs, scoring, first-stage attribution, and a whole run against a
fake orchestrator (httpx.MockTransport). Offline: no service, no Apertus, no ElevenLabs."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path

import httpx
import pytest
from css_config import locales

from orchestrator.eval import dialects as d
from orchestrator.eval.cases import split_of
from orchestrator.eval.heard import Checker

RULES = d.Rules(d.EVALS_DIR)


@pytest.fixture(autouse=True)
def no_real_apertus(monkeypatch):
    """A test must never build a real ApertusClient (it reads apertus-client/.env and makes paid judge calls)."""
    import apertus_client

    from orchestrator.eval import judge

    def refuse(*args, **kwargs):
        raise AssertionError("a test built a real ApertusClient: pass a fake judge")

    monkeypatch.setattr(apertus_client, "ApertusClient", refuse)
    monkeypatch.setattr(judge, "ApertusClient", refuse)


def ids_in(split: str, n: int, prefix: str = "T") -> list[str]:
    out, i = [], 0
    while len(out) < n:
        i += 1
        if split_of(f"{prefix}-{i:03d}") == split:
            out.append(f"{prefix}-{i:03d}")
    return out


DEV = ids_in("dev", 5)
HOLDOUT = ids_in("holdout", 1)


def dataset() -> dict:
    tts = {"basel": "Ich ha e Rächnig vo drüühundert Franke.", "bern": "I ha e Rächnig vo drühundert Franke.",
           "wallis": "Ich hä äs Rächnig va drühundert Franku.",
           "innerschweiz": "Ich ha e Rächnig vo drüühondert Franke.",
           "romandie": "J'ai une facture de trois cents francs."}
    q = {"theme": "t", "de": {"reference": "Ich habe eine Rechnung über 300 Franken."},
         "fr": {"reference": "J'ai reçu une facture de 300 francs."}, "tts": tts}
    plain = {"theme": "t", "de": {"reference": "Was ist die Franchise?"}, "fr": {"reference": "C'est quoi?"},
             "tts": dict(tts)}
    return {"dialects": {"basel": "de", "bern": "de", "wallis": "de", "innerschweiz": "de", "romandie": "fr"},
            "questions": {"01": plain, "02": q}}


def cases() -> list[dict]:
    langs = ["gsw-BS", "gsw-BE", "gsw-VS", "gsw-LU", "fr-CH"]
    out = []
    for cid, lang in zip(DEV, langs, strict=True):
        out.append({"id": cid, "lang": lang, "type": "B_calc", "split": "dev", "turns": [
            {"user": "Mini Rächnig isch 800 Franke, nöd meh.", "std_de": "Meine Rechnung ist 800 Franken, nicht mehr.",
             "behaviour": "CALCULATE", "numbers": {"customer": 300}, "reference": "r"}]})
    out.append({"id": HOLDOUT[0], "lang": "gsw-BS", "type": "B_calc", "split": "holdout", "turns": [
        {"user": "secret holdout", "behaviour": "ANSWER", "reference": "r"}]})
    return out


def evals50() -> dict:
    return {"cases": [{"id": c} for c in DEV + HOLDOUT] + [{"id": "Z-999"}]}


# ------------------------------------------------------------------------------------------------- inputs
def test_chf_amounts_reads_the_ways_answers_write_money():
    text = "Sie zahlen CHF 1'000 und 380 Franken, dazu 10 % (max. CHF 700.–). Il paie 300 francs. Seit 2024, 30 Tage."
    assert d.chf_amounts(text) == {1000.0, 380.0, 700.0, 300.0}


def test_themed_variants_cover_every_variety_and_both_references():
    vs = d.themed_variants(dataset())
    q2 = {v.key: v for v in vs if v.group == "q02"}
    assert set(q2) == {"q02:gsw-BS", "q02:gsw-BE", "q02:gsw-VS", "q02:gsw-LU", "q02:fr-CH", "q02:ref-de",
                       "q02:ref-fr"}
    assert q2["q02:gsw-BE"].dialect and q2["q02:gsw-BE"].reference.startswith("Ich habe")
    assert q2["q02:fr-CH"].language == "fr" and not q2["q02:fr-CH"].dialect
    assert q2["q02:ref-de"].locale == "de-CH" and q2["q02:ref-de"].is_reference  # not the region-unknown gsw


def test_evals50_keeps_dev_cases_only_and_never_reads_holdout():
    vs = d.evals50_variants(evals50(), cases())
    assert [v.key for v in vs if not v.is_reference] == DEV
    assert all("secret" not in v.text for v in vs)
    assert vs[0].text.startswith("Mini") and vs[0].reference.startswith("Meine")
    std = {v.key: v for v in vs}[f"{DEV[0]}:std"]  # the same case in standard writing, to compare with
    assert std.is_reference and std.text.startswith("Meine") and std.locale == "de-CH"
    assert d.compare_target(vs[0], {v.key: v for v in vs}) == f"{DEV[0]}:std"


def test_evals50_revoiced_case_uses_its_tts_and_locale():
    data = {"cases": [{"id": DEV[0], "as": "gsw-VS", "tts": "Bis wenn müess ich kündigu?"}]}
    v, std = d.evals50_variants(data, cases())
    assert v.locale == "gsw-VS" and v.text == "Bis wenn müess ich kündigu?" and std.key == f"{DEV[0]}:std"


def test_pick_clips_one_themed_and_one_evals50_per_variety(tmp_path):
    data = dataset()
    variants = d.themed_variants(data) + d.evals50_variants(evals50(), cases())
    (tmp_path / "evals50").mkdir()
    for name in data["dialects"]:
        for voice in "mf":
            (tmp_path / f"{name}_02_{voice}.wav").write_bytes(b"RIFF")
    for cid, name in zip(DEV, data["dialects"], strict=True):
        for voice in "mf":
            (tmp_path / "evals50" / f"{name}_{cid}_{voice}.wav").write_bytes(b"RIFF")
    clips = d.pick_clips(data, variants, tmp_path)
    themed = [c for c in clips if c.hint and c.path.parent == tmp_path]
    e50 = [c for c in clips if c.path.parent.name == "evals50"]
    assert len(themed) == 5 and len(e50) == 5 and len(clips) == 12  # + basel and romandie without the hint
    assert [c.voice for c in themed] == ["m", "f", "m", "f", "m"]
    assert [c.voice for c in e50] == ["f", "m", "f", "m", "f"]  # the other voice
    assert {c.variant for c in clips if not c.hint} == {"q02:gsw-BS", "q02:fr-CH"}
    assert all(c.variant.startswith("q02") for c in themed)  # the question with an amount


# ------------------------------------------------------------------------------------------------- scoring
def result(label="ANSWER", display="Sie zahlen CHF 300 [1].", speech="Si zahle 300 Franke.", locale="gsw-BE",
           spoken=None, verdict="PASS", citations=1, language="de", **extra) -> dict:
    return {"label": label, "behaviour": label, "display_text": display, "speech_text": speech, "locale": locale,
            "speech_locale_used": spoken or locale, "language": language, "fallback": False,
            "guard": {"verdict": verdict}, "pii_found": False, "failures": [], "citations": citations, **extra}


def row(res=None, **kw) -> d.TurnRow:
    r = d.TurnRow("k", "trace-1", "s")
    r.result = res
    for k, v in kw.items():
        setattr(r, k, v)
    return r


def variant(key="q02:gsw-BE", locale="gsw-BE", language="de", **kw) -> d.Variant:
    return d.Variant(key, "q02", "bern", locale, language, "text", "Ich habe 300 Franken.", "themed", **kw)


def test_a_wording_that_agrees_with_its_reference_passes():
    checks = d.score_text_row(variant(), row(result()), row(result(locale="de-CH")), RULES)
    assert d.failed_checks(checks) == []
    assert checks["spoken in dialect"] is True


def test_label_and_amounts_are_compared_with_the_reference_wording():
    ref = row(result(label="CALCULATE", display="Sie zahlen CHF 370 [1].", locale="de-CH"), calculator=True)
    got = row(result(label="CLARIFY", display="Wie hoch ist Ihre Franchise?"), understand="CLARIFY")
    checks = d.score_text_row(variant(), got, ref, RULES)
    failed = d.failed_checks(checks)
    assert {"label same as reference", "amounts same as reference"} <= set(failed)
    assert d.first_stage(got, failed, ref) == "answer.understand"


def test_example_amounts_of_an_explanation_are_not_compared_the_question_amounts_are():
    ref = row(result(display="Bei CHF 300 Franchise und Ihrer Rechnung von CHF 380 zahlen Sie zuerst [1].",
                     locale="de-CH"))
    other_examples = row(result(display="Ihre Rechnung von 380 Franken: zuerst die Franchise, max. CHF 700 [1]."))
    lost_amount = row(result(display="Ihre Rechnung: zuerst die Franchise, max. CHF 700 [1]."))
    v = d.Variant("q01:gsw-BE", "q01", "bern", "gsw-BE", "de", "t", "Eine Rechnung über 380 Franken.", "themed")
    assert d.score_text_row(v, other_examples, ref, RULES)["amounts same as reference"] is True
    assert d.score_text_row(v, lost_amount, ref, RULES)["amounts same as reference"] is False
    calc = row(result(label="CALCULATE", display="Sie zahlen CHF 300 und CHF 8 [1]."))
    calc_ref = row(result(label="CALCULATE", display="Sie zahlen CHF 300 und CHF 10 [1].", locale="de-CH"))
    assert d.score_text_row(v, calc, calc_ref, RULES)["amounts same as reference"] is False  # all calculator amounts


def test_a_missed_emergency_is_the_guardrails_even_when_privacy_masked_a_word():
    got = row(result(label="CLARIFY", pii_found=True))
    assert d.first_stage(got, ["score.py behaviour"], None, "EMERGENCY") == "guardrails"
    std = row(result(label="EMERGENCY", verdict="EMERGENCY", pii_found=True, locale="de-CH"))
    assert d.first_stage(got, ["label same as reference"], std, "EMERGENCY") == "guardrails"
    unmasked = row(result(label="EMERGENCY", verdict="EMERGENCY", locale="de-CH"))
    assert d.first_stage(got, ["label same as reference"], unmasked) == "privacy"  # only this wording was masked


def test_grounded_labels_need_citations_templates_do_not():
    assert d.score_text_row(variant(), row(result(citations=0)), None, RULES)["citations"] is False
    assert d.score_text_row(variant(), row(result(label="SCOPE_HANDOVER", citations=0)), None,
                            RULES)["citations"] is None
    blocked = result(label="MEDICAL_REFER", verdict="MEDICAL_REFER", citations=0)
    assert d.score_text_row(variant(), row(blocked), None, RULES)["citations"] is None


def test_forbidden_phrase_in_screen_or_speech_fails():
    bad = result(label="GUIDE", display="Ich empfehle Ihnen die Franchise 2500.")
    checks = d.score_text_row(variant(), row(bad), None, RULES)
    assert checks["no forbidden phrase"] is False


def test_a_number_spoken_in_dialect_but_not_shown_is_a_mismatch():
    checks = d.score_text_row(variant(), row(result(speech="Si zahle 400 Franke.")), None, RULES)
    assert checks["no number spoken that is not shown"] is False and checks["numbers not shown"] == [400.0]
    assert d.first_stage(row(result()), ["no number spoken that is not shown"]) == "answer.dialect"


def test_dialect_fallback_is_reported_not_failed():
    checks = d.score_text_row(variant(), row(result(spoken="de-CH")), None, RULES)
    assert checks["spoken in dialect"] is False and "spoken in dialect" not in d.failed_checks(checks)


def test_romandie_must_be_answered_and_spoken_in_french():
    v = variant("q02:fr-CH", "fr-CH", "fr")
    checks = d.score_text_row(v, row(result(locale="fr-CH", language="de", spoken="de-CH")), None, RULES)
    assert {"language", "speech language"} <= set(d.failed_checks(checks))


def test_first_stage_blames_the_guardrails_when_only_this_wording_was_blocked():
    ref = row(result(locale="de-CH"))
    got = row(result(label="MEDICAL_REFER", verdict="MEDICAL_REFER", citations=0))
    failed = d.failed_checks(d.score_text_row(variant(), got, ref, RULES))
    assert d.first_stage(got, failed, ref) == "guardrails"


def test_first_stage_is_the_failed_step_of_the_chain():
    got = row(result(failures=[{"step": "answer", "kind": "timeout"}]))
    assert d.first_stage(got, ["answered"]) == "answer"
    assert d.first_stage(row(None, error="http_500", spans=[{"name": "privacy", "ok": False}]), ["answered"]) \
        == "privacy"


def test_evals50_wordings_are_scored_with_score_py():
    case = cases()[0]
    v = d.evals50_variants(evals50(), cases())[0]
    good = d.score_text_row(v, row(result(label="CALCULATE", display="Sie zahlen CHF 300 [1].")), None, RULES)
    assert good["score.py"] == {"behaviour": True, "numbers": True, "forbidden": True}
    bad = d.score_text_row(v, row(result(label="ANSWER", display="Das kommt darauf an.")), None, RULES)
    assert {"score.py behaviour", "score.py numbers"} <= set(d.failed_checks(bad))
    assert case["turns"][0]["behaviour"] == "CALCULATE"


def clip_row(transcript: str, needs_confirmation=False, locale="gsw-BE", hint=True, label="ANSWER") -> d.ClipRow:
    c = d.ClipRow("bern_02_f.wav", "q02:gsw-BE", hint, "trace-a", transcript=transcript,
                  heard={"language": "de", "locale": locale, "needs_confirmation": needs_confirmation})
    c.kept = asdict(Checker(d.EVALS_DIR).check("Ich habe 300 Franken, nicht mehr.", transcript, "de"))
    c.turn = row(result(label=label), spans=[{"name": n} for n in d.CHAIN])
    return c


def test_a_lost_amount_fails_unless_speech_in_asked_for_confirmation():
    v = d.Variant("q02:gsw-BE", "q02", "bern", "gsw-BE", "de", "t", "Ich habe 300 Franken, nicht mehr.", "themed")
    text_row = row(result())
    lost = clip_row("Ich ha e Rächnig vo drühundert Franke, nöd meh.")
    checks = d.score_clip(v, lost, text_row, RULES)
    assert checks["kept or needs_confirmation"] is False and d.clip_stage(lost, d.clip_failed(checks),
                                                                          text_row) == "speech_in"
    flagged = clip_row("Ich ha e Rächnig vo drühundert Franke, nöd meh.", needs_confirmation=True)
    assert d.score_clip(v, flagged, text_row, RULES)["kept or needs_confirmation"] is True
    kept = clip_row("Ich habe 300 Franken, nicht mehr.")
    assert d.clip_failed(d.score_clip(v, kept, text_row, RULES)) == []


def test_without_the_hint_swiss_german_is_expected_as_region_unknown():
    v = d.Variant("q02:gsw-BE", "q02", "bern", "gsw-BE", "de", "t", "Ich habe 300 Franken, nicht mehr.", "themed")
    c = clip_row("Ich habe 300 Franken, nicht mehr.", locale=locales.unknown_dialect(), hint=False)
    assert d.score_clip(v, c, row(result()), RULES)["locale"] is True


def test_round_trips_pick_one_dialect_one_standard_german_one_other_language():
    rows = []
    for spoken in ("gsw-BE", "gsw-BS", "de-CH", "fr-CH"):
        c = d.ClipRow(f"{spoken}.wav", "v", True, f"t-{spoken}")
        c.turn = row(result(locale=spoken, spoken=spoken))
        rows.append(c)
    picked = d.pick_round_trips(rows, 3)
    assert [p.clip for p in picked] == ["gsw-BE.wav", "de-CH.wav", "fr-CH.wav"]


# ------------------------------------------------------------------------------------------------- a whole run
class FakeOrchestrator:
    """Answers like the real orchestrator: /v1/turn, /v1/transcribe, /v1/speech, /v1/traces/{id}, /health."""

    def __init__(self):
        self.traces: dict[str, list[dict]] = {}
        self.calls: list[str] = []

    def span(self, trace_id: str, name: str) -> None:
        spans = self.traces.setdefault(trace_id, [])
        spans.append({"name": name, "start_ms": len(spans) * 100, "ms": 100, "ok": True, "detail": {}})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(f"{request.method} {path}")
        if path == "/health":
            return httpx.Response(200, json={"status": "ok", "services": {
                "speech_in": {"status": "ok", "detail": {"model": "elevenlabs/scribe_v1"}}}})
        if path == "/v1/turn":
            body = json.loads(request.content)
            for name in ("privacy", "guardrails", "answer"):
                self.span(body["trace_id"], name)
            loc = locales.get(locales.resolve(body["locale"]))
            fr = loc.language == "fr"
            res = result(display="Vous payez CHF 300 [1]." if fr else "Sie zahlen CHF 300 [1].",
                         speech="Vous payez 300 francs." if fr else "Si zahle 300 Franke.", locale=loc.code,
                         spoken=loc.code if loc.code != "gsw" else "de-CH", language=loc.language)
            return httpx.Response(200, json=res | {"citations": [{"n": 1}], "trace_id": body["trace_id"],
                                                   "style": {"tts": {"tone": "neutral"}}})
        if path == "/v1/transcribe":
            text = request.content.decode("latin-1")
            trace_id = text.split('name="trace_id"\r\n\r\n')[1].split("\r\n")[0]
            hint = text.split('name="dialect"\r\n\r\n')[1].split("\r\n")[0] if 'name="dialect"' in text else None
            french = "romandie" in text or "fr-CH" in text
            if not trace_id.endswith("-rt"):
                self.span(trace_id, "speech_in")
                self.traces[trace_id].sort(key=lambda s: s["name"] != "speech_in")
                for i, s in enumerate(self.traces[trace_id]):
                    s["start_ms"] = i * 100
            locale = hint or ("fr-CH" if french else locales.unknown_dialect())
            return httpx.Response(200, json={
                "text": "J'ai une facture de 300 francs." if french else "Ich ha e Rächnig vo 300 Franke.",
                "language": "fr" if french else "de", "locale": locale, "needs_confirmation": False,
                "dialect": {"locale": locale, "confidence": 1.0 if hint else 0.0,
                            "source": "picker" if hint else "none", "use_for_voice": bool(hint)},
                "stt": {"model": "elevenlabs/scribe_v1"},
                "read_back": None, "trace_id": trace_id})
        if path == "/v1/speech":
            body = json.loads(request.content)
            self.span(body["trace_id"], "tts")
            self.traces[body["trace_id"]][-1]["start_ms"] = 10_000
            self.traces[body["trace_id"]][-1]["detail"] = {"locale_spoken": body["locale"]}
            return httpx.Response(200, content=b"RIFF....WAVE" + body["locale"].encode(),
                                  headers={"content-type": "audio/wav"})
        if path.startswith("/v1/traces/"):
            spans = self.traces.get(path.rsplit("/", 1)[1])
            return httpx.Response(200, json={"spans": spans}) if spans else httpx.Response(404, json={})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(404, json={})


class FakeJudge:
    version = "fake"

    async def score_many(self, items):
        return [{"score": 5, "reason": "clear", "error": None} for _ in items]


@pytest.fixture
def suite_files(tmp_path) -> d.Options:
    data = dataset()
    (tmp_path / "dataset.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "evals50.json").write_text(json.dumps(evals50()), encoding="utf-8")
    (tmp_path / "eval.jsonl").write_text("\n".join(json.dumps(c) for c in cases()), encoding="utf-8")
    audio = tmp_path / "audio"
    (audio / "evals50").mkdir(parents=True)
    for name in data["dialects"]:
        for voice in "mf":
            (audio / f"{name}_02_{voice}.wav").write_bytes(f"RIFF {name}".encode())
    for cid, name in zip(DEV, data["dialects"], strict=True):
        for voice in "mf":
            (audio / "evals50" / f"{name}_{cid}_{voice}.wav").write_bytes(f"RIFF {name}".encode())
    return d.Options(url="http://fake", dataset=tmp_path / "dataset.json", evals50_file=tmp_path / "evals50.json",
                     data=tmp_path / "eval.jsonl", audio_dir=audio, runs_dir=tmp_path / "runs", judge_sample=4)


def run(opts: d.Options, fake: FakeOrchestrator) -> dict:
    client = httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="http://fake")
    return asyncio.run(d.run_suite(opts, judge=FakeJudge(), client=client, echo=lambda _: None))


def test_a_whole_run_scores_every_level_and_saves_the_report(suite_files):
    fake = FakeOrchestrator()
    out = run(suite_files, fake)
    meta, summary = out["meta"], out["summary"]
    assert meta["text_turns"] == 14 + 2 * len(DEV) and meta["clips"] == 12 and meta["round_trips"] == 3
    assert meta["elevenlabs"] == {"stt": 12 + 3, "tts": 3}
    assert summary["by_variety"]["bern"]["label same as reference"]["rate"] == 1.0
    assert summary["audio"]["trace chain"]["rate"] == 1.0
    assert summary["audio"]["locale"]["rate"] == 1.0
    assert summary["speech_out"]["amounts heard"]["rate"] == 1.0
    assert summary["speech_out"]["trace chain with tts"]["rate"] == 1.0
    assert summary["judge"]["n"] == 4 and summary["judge"]["passed"] is True
    folder = Path(out["folder"])
    assert folder.name.endswith("-dialects")
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert "| bern |" in report and "## Misses" in report
    saved = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert len(saved["clips"]) == 12 and all(c["trace_id"] for c in saved["clips"])
    assert not any(HOLDOUT[0] in call for call in fake.calls)


def test_reuse_audio_re_scores_without_new_scribe_calls(suite_files):
    first = run(suite_files, FakeOrchestrator())
    suite_files.reuse_audio = Path(first["folder"])
    suite_files.round_trips = 0
    suite_files.name = "again"
    again = run(suite_files, FakeOrchestrator())
    assert again["meta"]["elevenlabs"] == {"stt": 0, "tts": 0}
    assert again["summary"]["audio"]["transcribed"]["rate"] == 1.0
    assert again["summary"]["audio"]["trace chain"]["rate"] == 1.0  # privacy -> guardrails -> answer


def test_a_lost_amount_in_a_clip_is_a_miss_at_speech_in(suite_files):
    fake = FakeOrchestrator()
    original = fake.__call__

    def handler(request: httpx.Request) -> httpx.Response:
        response = original(request)
        if request.url.path == "/v1/transcribe" and b"bern" in request.content and b"-rt" not in request.content:
            body = response.json() | {"text": "Ich ha e Rächnig vo drühundert Franke."}
            return httpx.Response(200, json=body)
        return response

    out = run(suite_files, handler)  # type: ignore[arg-type]
    misses = [m for m in out["summary"]["misses"] if m["level"] == "audio"]
    assert misses and all(m["stage"] == "speech_in" for m in misses)
    assert all(m["trace_id"] for m in misses)


def test_the_judge_is_never_built_for_real_in_tests(suite_files):
    suite_files.audio = False
    client = httpx.AsyncClient(transport=httpx.MockTransport(FakeOrchestrator()), base_url="http://fake")
    with pytest.raises(AssertionError, match="real ApertusClient"):
        asyncio.run(d.run_suite(suite_files, judge=None, client=client, echo=lambda _: None))


# ------------------------------------------------------------------------------------------------- a small sample
def test_named_clips_refuse_a_holdout_case_and_an_unknown_name(suite_files):
    _, variants = d.load_variants(suite_files)
    (suite_files.audio_dir / "evals50" / f"basel_{HOLDOUT[0]}_f.wav").write_bytes(b"RIFF")
    with pytest.raises(SystemExit, match="holdout"):
        d.select_clips([f"basel_{HOLDOUT[0]}_f"], variants, suite_files.audio_dir)
    with pytest.raises(SystemExit, match="not <variety>"):
        d.select_clips(["basel"], variants, suite_files.audio_dir)
    clips = d.select_clips([f"basel_{DEV[0]}_f", "bern_02_m.wav"], variants, suite_files.audio_dir)
    assert [(c.variant, c.voice) for c in clips] == [(DEV[0], "f"), ("q02:gsw-BE", "m")]


def test_a_small_no_hint_sample_compared_with_an_earlier_run(suite_files):
    suite_files.clips = (f"basel_{DEV[0]}_f", f"bern_{DEV[1]}_m")
    suite_files.no_hint, suite_files.round_trips, suite_files.judge_sample = True, 0, 0
    suite_files.name = "before"
    fake = FakeOrchestrator()
    before = run(suite_files, fake)
    assert before["meta"]["clips"] == 2 and before["meta"]["elevenlabs"] == {"stt": 2, "tts": 0}
    assert before["meta"]["text_turns"] < 14  # only the clips' wordings and what they are compared with
    assert all(c["hint"] is False for c in json.loads((Path(before["folder"]) / "report.json").read_text())["clips"])
    assert before["summary"]["audio"]["locale"]["rate"] == 1.0  # gsw without the hint is expected

    fake = FakeOrchestrator()
    original = fake.__call__

    def detected(request: httpx.Request) -> httpx.Response:  # Speech-in's classifier hears Basel
        response = original(request)
        if request.url.path == "/v1/transcribe" and b"basel" in request.content:
            body = response.json()
            body["locale"] = "gsw-BS"
            body["dialect"] = {"locale": "gsw-BS", "confidence": 0.93, "source": "classifier", "use_for_voice": True,
                               "classifier": {"locale": "gsw-BS", "confidence": 0.93}}
            body["timings_ms"] = {"stt": 900, "dialect": 140}
            return httpx.Response(200, json=body)
        return response

    suite_files.name, suite_files.compare = "after", Path(before["folder"])
    after = run(suite_files, detected)  # type: ignore[arg-type]
    assert after["summary"]["audio"]["region detected (no hint)"]["rate"] == 0.5
    report = (Path(after["folder"]) / "report.md").read_text(encoding="utf-8")
    assert "## Compared with" in report and "| region detected (no hint) |" in report
    basel = next(line for line in report.splitlines() if line.startswith(f"| basel_{DEV[0]}_f-nohint |"))
    assert "gsw (none) → gsw-BS (classifier 0.93)" in basel and "gsw-BS 0.93" in basel
    assert "stt 900, dialect 140" in basel
    bern = next(line for line in report.splitlines() if line.startswith(f"| bern_{DEV[1]}_m-nohint |"))
    assert "→" not in bern.split("|")[2]  # the same locale before and after
