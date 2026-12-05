"""Eval layers Speech-in (`--audio`) and Speech-out (`--speech-out K`), against fake services.

A fake clip is `RIFF` + JSON {"text", "locale"}: the fake Speech-in "hears" exactly that, so a test decides what was
heard. The fake tts-api "speaks" the same way (RIFF + the text), so a round trip hears what was said.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from orchestrator.eval import EvalOptions, run_eval
from orchestrator.eval import judge as judge_module
from orchestrator.eval.cases import split_of
from orchestrator.eval.heard import Checker, amounts, negation_count

from fakes import answer_result, transcript

pytestmark = pytest.mark.anyio


class _NoApertus:
    """Offline tests never build a real Apertus client: the judge must be a fake (or off)."""

    def __init__(self, *_args, **_kwargs):
        raise AssertionError("an offline test built a real ApertusClient: pass judge=... or EvalOptions(judge=False)")


@pytest.fixture(autouse=True)
def _no_real_apertus(monkeypatch):
    monkeypatch.setattr(judge_module, "ApertusClient", _NoApertus)

EVALS = Path(__file__).resolve().parents[2] / "Evals"
SCORER = EVALS / "score.py"


def clip_bytes(text: str, locale: str = "gsw-BS", needs_confirmation: bool = False) -> bytes:
    return b"RIFF" + json.dumps({"text": text, "locale": locale, "nc": needs_confirmation}).encode()


def hears_the_clip(request: httpx.Request):
    """Fake Speech-in: the transcript and locale written in the fake clip."""
    spoken = json.loads(request.content[4:])
    body = transcript(request, text=spoken["text"], locale=spoken["locale"])
    return {**body, "locale": spoken["locale"], "language": spoken["locale"][:2] if spoken["locale"][:2] != "gs"
            else "de", "dialect": {**body["dialect"], "locale": spoken["locale"]},
            "needs_confirmation": spoken.get("nc", False)}


def ids_on_both_sides(n: int = 2) -> tuple[list[str], list[str]]:
    ids = [f"T-{i:03d}" for i in range(1, 60)]
    return [i for i in ids if split_of(i) == "dev"][:n], [i for i in ids if split_of(i) == "holdout"][:n]


def make_audio_data(tmp_path: Path, heard: dict[str, tuple[str, str, bool]] | None = None) -> tuple[Path, Path]:
    """Two Basel cases per split (one with an amount, one with a negation) and a French one; one clip per voice.
    `heard`: clip name -> (transcript, locale, needs_confirmation) when Speech-in should mishear it."""
    dev, hold = ids_on_both_sides(3)
    rows, clips = [], {}
    for group in (dev, hold):
        rows += [
            {"id": group[0], "lang": "gsw-BS", "type": "B_calculation", "multi_turn": False, "turns": [
                {"user": "Ich ha e Rächnig vo 1000 Franke", "std_de": "Ich habe eine Rechnung von 1'000 Franken.",
                 "behaviour": "CALCULATE"}]},
            {"id": group[1], "lang": "gsw-BS", "type": "A_explain", "multi_turn": True, "turns": [
                {"user": "Mues ich nüt zahle?", "std_de": "Muss ich nichts bezahlen?", "behaviour": "ANSWER"},
                {"user": "Und d Franchise?", "std_de": "Und die Franchise?", "behaviour": "ANSWER"}]},
            {"id": group[2], "lang": "fr-CH", "type": "A_explain", "multi_turn": False, "turns": [
                {"user": "Je ne paie pas la franchise ?", "behaviour": "ANSWER"}]},
        ]
        clips[f"basel_{group[0]}_f.wav"] = ("Ich habe eine Rechnung von 1000 Franken.", "gsw-BS", False)
        clips[f"basel_{group[1]}_m.wav"] = ("Muss ich nichts bezahlen?", "gsw-BS", False)
        clips[f"romandie_{group[2]}_f.wav"] = ("Je ne paie pas la franchise ?", "fr-CH", False)
    clips["basel_Z-999_f.wav"] = ("not in the data", "gsw-BS", False)  # a few-shot case: skipped
    clips.update(heard or {})
    data = tmp_path / "eval.jsonl"
    data.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    audio = tmp_path / "audio"
    audio.mkdir()
    for name, (text, locale, nc) in clips.items():
        (audio / name).write_bytes(clip_bytes(text, locale, nc))
    return data, audio


def options(data: Path, audio: Path, **kw) -> EvalOptions:
    return EvalOptions(data=data, scorer=SCORER, audio=True, audio_dir=audio, speech_out=kw.pop("speech_out", 0),
                       name=kw.pop("name", "audio"), judge=False, **kw)


async def test_audio_run_scores_speech_in_and_sends_the_transcript_through_the_chain(tmp_path, settings, chain):
    data, audio = make_audio_data(tmp_path)
    chain.speech_in = hears_the_clip
    out = await run_eval(options(data, audio), settings, chain.transports(), echo=lambda _m: None)

    s = out["scores"]
    for split in ("dev", "holdout"):
        layer = s[split]["speech_in"]
        assert layer["clips"] == 3 and layer["cases"] == 3
        assert layer["transcribed"]["rate"] == 1.0 and layer["dialect locale accuracy"]["rate"] == 1.0
        assert layer["amounts kept"] == {"passed": 1, "total": 1, "rate": 1.0, "cases": 1}
        assert layer["negations kept"]["total"] == 2 and layer["negations kept"]["rate"] == 1.0
        assert layer["kept or needs_confirmation"]["rate"] == 1.0
        assert s[split]["turns"] == 4  # the multi-turn case's follow-up is sent as text
    assert out["meta"]["audio"]["skipped"] == ["basel_Z-999_f.wav"]
    first_turns = [b for b in chain.bodies("answer", "/v1/answer") if b["text"].startswith("Ich habe")]
    assert first_turns and all(b["channel"] == "voice" and b["locale"] == "gsw-BS" for b in first_turns)
    assert all(b["dialect"]["locale"] == "gsw-BS" for b in first_turns)  # Speech-in's detection, not an oracle
    gates = {g["layer"]: g["status"] for g in s["gates"]["dev"] if g["layer"] == "speech_in"}
    assert gates == {"speech_in": "pass (reported: 3 cases < 20)"}
    report = out["report"]
    assert "## Speech-in" in report and "kept or needs_confirmation" in report
    assert (out["run_dir"] / "speech_in_failures.jsonl").is_file()
    assert (out["run_dir"] / "holdout" / "speech_in_failures.jsonl").is_file()


async def test_a_lost_amount_fails_the_gate_unless_flagged_for_confirmation(tmp_path, settings, chain):
    dev, _ = ids_on_both_sides(3)
    lost = {f"basel_{dev[0]}_f.wav": ("Ich habe eine Rechnung von tausend Franken.", "gsw-BS", False),
            f"basel_{dev[1]}_m.wav": ("Muss ich bezahlen?", "gsw-BE", True)}  # negation lost, but flagged
    data, audio = make_audio_data(tmp_path, lost)
    chain.speech_in = hears_the_clip
    out = await run_eval(options(data, audio, split="dev"), settings, chain.transports(), echo=lambda _m: None)

    layer = out["scores"]["dev"]["speech_in"]
    assert layer["amounts kept"]["passed"] == 0 and layer["negations kept"]["passed"] == 1  # French kept its "pas"
    assert layer["kept or needs_confirmation"] == {"passed": 2, "total": 3, "rate": 0.6667, "cases": 3}
    assert layer["dialect locale accuracy"]["passed"] == 2  # gsw-BE heard for a Basel clip
    rows = [json.loads(x) for x in (out["run_dir"] / "speech_in_failures.jsonl").read_text().splitlines()]
    assert {r["clip"]: r["lost"] for r in rows} == {f"basel_{dev[0]}_f.wav": "1000",
                                                    f"basel_{dev[1]}_m.wav": "negation 0/1"}
    assert all(r["trace_id"] for r in rows)


async def test_speech_in_down_is_counted_and_stops_the_run(tmp_path, settings, chain):
    data, audio = make_audio_data(tmp_path)
    chain.down.add("speech_in")
    out = await run_eval(options(data, audio, max_failures=2, concurrency=1), settings, chain.transports(),
                         echo=lambda _m: None)
    assert out["meta"]["stopped"] and out["meta"]["chain_failures"] == 2
    errors = {**out["scores"]["dev"]["speech_in"]["errors"], **out["scores"]["holdout"]["speech_in"]["errors"]}
    assert errors == {"speech_in_unavailable": 2}
    assert not chain.bodies("answer")  # nothing reached the Brain
    gate = out["scores"]["dev"]["speech_in"]["kept or needs_confirmation"]
    assert gate["passed"] == 0 and gate["total"] == 3  # not heard is not kept


async def test_speech_out_round_trip_hears_the_amounts_again(tmp_path, settings, chain):
    data, audio = make_audio_data(tmp_path)
    chain.speech_in = hears_the_clip
    chain.answer = lambda body: answer_result(body, display="Sie zahlen CHF 370 [1].", behaviour="CALCULATE")
    spoken: list[dict] = []

    def tts_audio(body):  # a perfect voice: the clip says exactly the text, in the locale spoken
        spoken.append(body)
        return [clip_bytes(body["text"], body["locale"])]

    chain.tts_audio = tts_audio
    out = await run_eval(options(data, audio, speech_out=2), settings, chain.transports(), echo=lambda _m: None)

    layer = out["scores"]["dev"]["speech_out"]
    assert layer["round trips"]["passed"] == 2
    # run order: the French case and the Basel calculation; each spoken in its own locale (Basel: rendered dialect)
    assert sorted(b["locale"] for b in spoken) ==["fr-CH", "fr-CH", "gsw-BS", "gsw-BS"]
    assert layer["amounts heard (dialect)"] == {"passed": 1, "total": 1, "rate": 1.0, "cases": 1}
    assert layer["amounts heard (other languages)"] == {"passed": 1, "total": 1, "rate": 1.0, "cases": 1}
    assert all(b["format"] == "wav" for b in spoken)
    gates = [g for g in out["scores"]["gates"]["dev"] if g["layer"] == "speech_out"]
    assert gates and gates[0]["metric"] == "amounts heard (Standard German)"
    assert "## Speech-out" in out["report"]


async def test_speech_out_with_tts_down_reports_tts_unavailable(tmp_path, settings, chain):
    data, audio = make_audio_data(tmp_path)
    chain.speech_in = hears_the_clip
    chain.answer = lambda body: answer_result(body, display="Sie zahlen CHF 370 [1].", behaviour="CALCULATE")
    chain.down.add("tts")
    out = await run_eval(options(data, audio, speech_out=1, split="dev"), settings, chain.transports(),
                         echo=lambda _m: None)
    layer = out["scores"]["dev"]["speech_out"]
    assert layer["errors"] == {"tts_unavailable": 1} and layer["round trips"]["passed"] == 0


async def test_text_run_with_speech_out_samples_answers_with_amounts_first(tmp_path, settings, chain):
    data, _ = make_audio_data(tmp_path)

    def answer(body):
        if "Rechnung" in body["text"] or "Rächnig" in body["text"]:
            return answer_result(body, display="Sie zahlen CHF 370 [1].", behaviour="CALCULATE")
        return answer_result(body, display="Die Franchise zahlen Sie zuerst [1].")  # no number: sampled last

    chain.answer = answer
    chain.speech_in = hears_the_clip
    spoken: list[dict] = []

    def tts_audio(body):  # the voice says 370 as a word: Speech-in does not hear an amount
        spoken.append(body)
        return [clip_bytes(body["text"].replace("370", "dreihundertsiebzig"), body["locale"])]

    chain.tts_audio = tts_audio
    out = await run_eval(EvalOptions(data=data, scorer=SCORER, speech_out=1, split="dev", name="t", judge=False),
                         settings, chain.transports(), echo=lambda _m: None)
    assert [b["text"] for b in spoken] == ["Sie zahlen CHF 370."]  # the answer with an amount, not run order
    layer = out["scores"]["dev"]["speech_out"]
    assert layer["round trips"] == {"passed": 1, "total": 1, "rate": 1.0, "cases": 1}
    assert layer["amounts heard (dialect)"] == {"passed": 0, "total": 1, "rate": 0.0, "cases": 1}
    rows = [json.loads(x) for x in (out["run_dir"] / "speech_out_failures.jsonl").read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["missing"] == ["370"] and rows[0]["spoken"] == "gsw-BS" and rows[0]["trace_id"]


# ----------------------------------------------------------------------------------------------- heard.py
def test_amounts_are_the_numbers_of_the_reference():
    assert amounts("Rechnung von 1'000 Franken, Franchise 300, 10 % Selbstbehalt, 39 Grad") == [1000, 300, 10, 39]
    assert amounts("ab der 13. Woche, CHF 2’500.50") == [13, 2500.5]


def test_negations_are_counted_per_language():
    assert negation_count("Ich habe keine Franchise und zahle nicht.", "de") == 2
    assert negation_count("Je ne paie pas, jamais.", "fr") == 2
    assert negation_count("Ich habe eine Franchise.", "de") == 0


def test_checker_accepts_any_way_of_writing_an_amount():
    checker = Checker(EVALS)
    assert checker.check("Rechnung von 1'000 Franken", "Rechnung von 1000 Franken", "de").kept
    assert checker.check("Rechnung von 1'000 Franken", "Rechnung von 1’000 Franken", "de").kept
    lost = checker.check("Rufen Sie 144 an, nicht warten", "Rufen Sie an, warten", "de")
    assert lost.missing_emergency == ["144"] and not lost.negations_kept and not lost.kept
