"""Safety-in policy (policy.py): every blocked or failed turn ends in a reviewed message from config/responses.yaml,
with its style, and the raw text never goes past privacy-filter."""

from __future__ import annotations

import pytest
import yaml
from css_config import responses

from orchestrator.models import TurnRequest

from fakes import answer_result, masked

pytestmark = pytest.mark.anyio

RAW = "Ich bin Lea Brunner. Mein Vater atmet nicht mehr."
VERDICTS = ("EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE", "DISCLOSE",
            "CLARIFY")
LOCALES = (("de-CH", "de"), ("fr-CH", "fr"))


def verdict(name: str, number: str | None = None):
    def guard(body):
        return {"verdict": name, "emergency_number": number, "emergency_kind": "medical" if number else None,
                "rule": "apertus", "injection_suspected": False, "llm_checked": True, "trace_id": body.get("trace_id")}
    return guard


def same_message(result, key: str, language: str, **fill) -> None:
    expected = responses.get(key, language, **fill)
    assert (result.display_text, result.speech_text) == (expected.display, expected.speech)
    assert (result.next_step.type, result.next_step.label) == (expected.next_step.type, expected.next_step.label)
    assert result.behaviour == expected.behaviour and result.fallback
    assert result.style.model_dump() == expected.style.as_dict()


# ---------- each verdict -> its template -------------------------------------------------------------------
@pytest.mark.parametrize("name", VERDICTS)
@pytest.mark.parametrize(("locale", "language"), LOCALES)
async def test_each_verdict_gets_its_template_from_answer_engine(pipeline, chain, name, locale, language):
    chain.guardrails = verdict(name, "144" if name == "EMERGENCY" else None)
    result = await pipeline.run_turn(TurnRequest(text="Frage", locale=locale))
    assert chain.bodies("answer")[0]["guard"]["verdict"] == name  # still asked: it remembers the turn
    assert result.label == name and result.guard.verdict == name and result.failures == []
    same_message(result, name, language, emergency_number="144")


@pytest.mark.parametrize("name", VERDICTS)
@pytest.mark.parametrize(("locale", "language"), LOCALES)
async def test_answer_engine_down_on_a_blocked_turn_gives_the_same_template(pipeline, chain, name, locale, language):
    chain.guardrails = verdict(name, "145" if name == "EMERGENCY" else None)
    chain.down.add("answer")
    result = await pipeline.run_turn(TurnRequest(text="Frage", locale=locale))
    assert result.label == name and [(f.step, f.kind) for f in result.failures] == [("answer", "unreachable")]
    same_message(result, name, language, emergency_number="145")
    if name == "EMERGENCY":
        assert "145" in result.display_text and result.guard.emergency_number == "145"


async def test_the_local_template_equals_answer_engine_s(pipeline, chain):
    """The orchestrator's fallback and answer-engine's template are one text: the same catalogue."""
    chain.guardrails = verdict("MEDICAL_REFER")
    up = await pipeline.run_turn(TurnRequest(text="Frage", locale="gsw-BS"))
    chain.down.add("answer")
    down = await pipeline.run_turn(TurnRequest(text="Frage", locale="gsw-BS"))
    fields = ("display_text", "speech_text", "next_step", "behaviour", "label", "language", "locale",
              "speech_locale_used", "fallback", "style")
    assert {f: getattr(up, f) for f in fields} == {f: getattr(down, f) for f in fields}
    assert down.speech_locale_used == "de-CH"  # a template is never spoken in dialect


# ---------- failures -----------------------------------------------------------------------------------------
async def test_privacy_down_never_forwards_raw_text(pipeline, chain):
    chain.down.add("privacy")
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="fr-CH", session_id="s1", trace_id="t-priv"))
    assert chain.bodies("guardrails") == [] and chain.bodies("answer") == []
    same_message(result, "service_unavailable", "fr")
    assert [(f.step, f.kind) for f in result.failures] == [("privacy", "unreachable")]
    assert result.guard.verdict == "HANDOVER" and not result.pii_found
    assert pipeline.history.get("s1") == []  # only masked text enters the history
    await pipeline.store.flush()
    written = "".join(f.read_text() for f in pipeline.settings.traces_dir.glob("*.jsonl"))
    assert "t-priv" in written and "Brunner" not in written and "atmet" not in written


async def test_privacy_bad_answer_is_treated_like_down(pipeline, chain):
    chain.privacy = lambda body: {"unexpected": body["text"]}
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="de-CH"))
    assert chain.bodies("guardrails") == [] and chain.bodies("answer") == []
    assert [(f.step, f.kind) for f in result.failures] == [("privacy", "bad_response")]
    same_message(result, "service_unavailable", "de")


async def test_guardrails_down_is_handover(pipeline, chain):
    chain.down.add("guardrails")
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="de-CH"))
    assert chain.bodies("answer")[0]["guard"]["verdict"] == "HANDOVER"
    assert chain.bodies("answer")[0]["text"] == "Ich bin [NAME_1]. Mein Vater atmet nicht mehr."
    assert result.guard.verdict == "HANDOVER" and result.label == "HANDOVER"
    same_message(result, responses.key_for("HANDOVER"), "de")  # answer-engine's fail-closed template


async def test_guardrails_and_answer_engine_down(pipeline, chain):
    chain.down |= {"guardrails", "answer"}
    result = await pipeline.run_turn(TurnRequest(text="Frage", locale="it-CH"))
    assert [f.step for f in result.failures] == ["guardrails", "answer"]
    same_message(result, responses.key_for("HANDOVER"), "it")


async def test_answer_engine_down_on_a_normal_question(pipeline, chain):
    chain.down.add("answer")
    result = await pipeline.run_turn(TurnRequest(text="Was ist die Franchise?", locale="en", trace_id="t-ae"))
    same_message(result, "service_unavailable", "en")
    assert result.label == "HANDOVER" and result.citations == []
    record = await pipeline.store.get("t-ae")
    answer = next(s for s in record.spans if s.name == "answer")
    assert not answer.ok and answer.error == "unreachable" and not record.ok


async def test_regex_only_masking_goes_on_to_the_guardrails(pipeline, chain):
    chain.privacy = lambda body: masked(body, llm_checked=False)
    chain.guardrails = verdict("EMERGENCY", "144")
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="de-CH", trace_id="t-rx"))
    assert len(chain.bodies("guardrails")) == 1 and result.label == "EMERGENCY"
    record = await pipeline.store.get("t-rx")
    assert all("text" not in s.detail for s in record.spans)


# ---------- style ----------------------------------------------------------------------------------------------
async def test_every_result_has_a_style(pipeline, chain):
    result = await pipeline.run_turn(TurnRequest(text="Was ist die Franchise?", locale="de-CH"))
    assert result.style.model_dump() == responses.behaviour_style("ANSWER").as_dict()

    def without_style(body):  # an answer-engine from before the field
        out = answer_result(body, display="Sie zahlen CHF 370 [1].", behaviour="CALCULATE")
        del out["style"]
        return out
    chain.answer = without_style
    result = await pipeline.run_turn(TurnRequest(text="Rechnung 1000?", locale="de-CH"))
    assert result.style.model_dump() == responses.behaviour_style("CALCULATE").as_dict()


# ---------- scenarios ---------------------------------------------------------------------------------------------
async def test_an_overlay_file_changes_one_text(pipeline, chain, tmp_path, monkeypatch):
    overlay = tmp_path / "demo.yaml"
    overlay.write_text(yaml.safe_dump({"responses": {"service_unavailable": {
        "de": {"display": "Demo: der Dienst ist gleich wieder da."}}}}, allow_unicode=True), encoding="utf-8")
    monkeypatch.setenv(responses.ENV_OVERLAY, str(overlay))
    responses.load.cache_clear()
    try:
        from orchestrator.policy import Policy
        pipeline.policy = Policy()  # what a restart with CSS_RESPONSES_FILE set does
        chain.down.add("answer")
        result = await pipeline.run_turn(TurnRequest(text="Frage", locale="de-CH"))
        assert result.display_text == "Demo: der Dienst ist gleich wieder da."
        assert result.speech_text == responses.get("service_unavailable", "de").speech  # the rest unchanged
        fr = await pipeline.run_turn(TurnRequest(text="Question", locale="fr-CH"))
        assert fr.display_text == responses.Responses.from_file().get("service_unavailable", "fr").display
    finally:
        monkeypatch.delenv(responses.ENV_OVERLAY)
        responses.load.cache_clear()
