"""run_turn() against fake services: order, what each service receives, the trace, failures."""

from __future__ import annotations

import httpx
import pytest
from css_config import responses

from orchestrator.models import TurnRequest

from fakes import answer_result, guard_emergency, masked

pytestmark = pytest.mark.anyio

RAW = "Ich bin Lea Brunner. Was ist die Franchise?"


async def test_happy_path_order_and_contracts(pipeline, chain):
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="Basel", session_id="s1", trace_id="t1",
                                                 input_mode="voice", dialect={"locale": "BS", "confidence": 0.8}))
    assert chain.order() == ["privacy", "guardrails", "answer"]
    (privacy,), (guard,), (answer,) = chain.bodies("privacy"), chain.bodies("guardrails"), chain.bodies("answer")
    assert privacy == {"text": RAW, "lang": "de", "trace_id": "t1"}
    assert guard["text"] == "Ich bin [NAME_1]. Was ist die Franchise?" and guard["pii_categories"] == ["NAME"]
    assert guard["history"] == [] and guard["lang"] == "de" and guard["trace_id"] == "t1"
    assert answer["text"] == guard["text"]  # masked text only goes past privacy-filter
    assert answer["locale"] == "gsw-BS" and answer["session_id"] == "s1" and answer["trace_id"] == "t1"
    assert answer["channel"] == "voice" and answer["dialect"] == {"locale": "gsw-BS", "confidence": 0.8}
    assert answer["guard"]["verdict"] == "PASS"
    assert result.trace_id == "t1" and result.session_id == "s1" and result.pii_found
    assert result.guard.verdict == "PASS" and result.citations[0].n == 1 and result.behaviour == "ANSWER"
    assert set(result.timings_ms) == {"privacy", "guardrails", "answer", "total"}


@pytest.mark.parametrize(("mode", "channel"), [("text", "text"), ("sign", "text"), ("voice", "voice")])
async def test_channel_follows_input_mode(pipeline, chain, mode, channel):
    await pipeline.run_turn(TurnRequest(text="Was ist die Franchise?", locale="de-CH", input_mode=mode))
    assert chain.bodies("answer")[0]["channel"] == channel


@pytest.mark.parametrize(("given", "code", "lang"), [
    ("fr", "fr-CH", "fr"), ("Innerschweiz-gsw-LU", "gsw-LU", "de"), ("it-CH", "it-CH", "it"), ("en", "en", "en"),
    (None, "de-CH", "de"), ("pt", "de-CH", "de"),  # missing / unknown: the default locale
    ("DSGS", "de-CH", "de"),  # a sign language is input only: answered in its written language's standard locale
])
async def test_locale_resolution(pipeline, chain, given, code, lang):
    await pipeline.run_turn(TurnRequest(text="Frage", locale=given))
    assert chain.bodies("answer")[0]["locale"] == code and chain.bodies("privacy")[0]["lang"] == lang


async def test_ids_are_generated_when_missing(pipeline):
    result = await pipeline.run_turn(TurnRequest(text="Frage", locale="de-CH"))
    assert len(result.trace_id) == 32 and len(result.session_id) == 32


async def test_guardrails_get_earlier_masked_messages_of_the_same_session(pipeline, chain):
    for text in ("Ich bin Lea Brunner.", "Und die Franchise?", "Und mit 500?"):
        await pipeline.run_turn(TurnRequest(text=text, locale="de-CH", session_id="s1"))
    await pipeline.run_turn(TurnRequest(text="Andere Sitzung", locale="de-CH", session_id="s2"))
    histories = [b["history"] for b in chain.bodies("guardrails")]
    assert histories == [[], ["Ich bin [NAME_1]."], ["Ich bin [NAME_1].", "Und die Franchise?"], []]


async def test_blocked_verdict_still_goes_to_answer_engine(pipeline, chain):
    chain.guardrails = guard_emergency
    result = await pipeline.run_turn(TurnRequest(text="Er atmet nicht", locale="de-CH"))
    guard = chain.bodies("answer")[0]["guard"]
    assert guard["verdict"] == "EMERGENCY" and guard["emergency_number"] == "144"
    assert result.guard.emergency_number == "144" and result.label == "EMERGENCY" and result.fallback


async def test_trace_spans_children_and_masked_text_only(pipeline, chain):
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="de-CH", trace_id="t9"))
    record = await pipeline.store.get(result.trace_id)
    assert [s.name for s in record.spans if s.parent is None] == ["privacy", "guardrails", "answer"]
    assert [s.name for s in record.spans if s.parent == "answer"] == ["answer.understand", "answer.retrieve",
                                                                      "answer.compose"]
    privacy = record.spans[0]
    assert privacy.detail["text"] == "Ich bin [NAME_1]. Was ist die Franchise?" and privacy.detail["llm_checked"]
    assert record.spans[1].detail["verdict"] == "PASS" and record.ok
    assert record.apertus_calls == 1 + 1 + 1 + 2  # privacy, guardrails, understand, compose + 1 tool round
    await pipeline.store.flush()
    written = "".join(f.read_text() for f in pipeline.settings.traces_dir.glob("*.jsonl"))
    assert "Lea" not in written and "Brunner" not in written and "t9" in written


async def test_the_client_that_sent_the_turn_is_kept_in_the_trace(pipeline, chain):
    mcp = await pipeline.run_turn(TurnRequest(text="Was ist die Franchise?", client="mcp:claude-code/2.1.0"))
    web = await pipeline.run_turn(TurnRequest(text="Was ist die Franchise?"))
    assert (await pipeline.store.get(mcp.trace_id)).input["client"] == "mcp:claude-code/2.1.0"
    assert "client" not in (await pipeline.store.get(web.trace_id)).input


def test_client_is_a_short_label_not_free_text():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        TurnRequest(text="x", client="<script>alert(1)</script>")


async def test_failed_numeric_checks_are_traced_with_their_numbers_only(pipeline, chain):
    """A turn that failed closed says which numbers broke it (numbers, parity: values only); a check whose detail
    quotes answer text (facts) is named, never quoted."""
    def failed_closed(body):
        out = answer_result(body)
        out["checks"] = [{"name": "schema", "ok": True},
                         {"name": "numbers", "ok": False, "detail": "numbers not found in sources, calculator or "
                                                                     "user input: 7'700"},
                         {"name": "parity", "ok": False, "detail": "speech must say the amount the customer pays "
                                                                    "(1'000)"},
                         {"name": "facts", "ok": False, "detail": '"Eine tiefe Franchise ..." breaks the rule'}]
        return out
    chain.answer = failed_closed
    result = await pipeline.run_turn(TurnRequest(text="Rechnung 8000, Franchise 300", locale="de-CH"))
    answer = next(s for s in (await pipeline.store.get(result.trace_id)).spans if s.name == "answer")
    assert answer.detail["failed_checks"] == ["numbers", "parity", "facts"]
    assert answer.detail["check_details"] == {
        "numbers": "numbers not found in sources, calculator or user input: 7'700",
        "parity": "speech must say the amount the customer pays (1'000)"}


async def test_regex_only_masking_logs_no_text(pipeline, chain):
    chain.privacy = lambda body: masked(body, llm_checked=False)
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="de-CH"))
    privacy = (await pipeline.store.get(result.trace_id)).spans[0]
    assert "text" not in privacy.detail and privacy.detail["chars"] > 0 and not privacy.detail["llm_checked"]


async def test_a_failing_step_is_traced_and_the_turn_still_ends_in_a_reviewed_message(pipeline, chain):
    chain.down.add("guardrails")
    result = await pipeline.run_turn(TurnRequest(text=RAW, locale="de-CH", trace_id="t-err"))
    assert [(f.step, f.kind) for f in result.failures] == [("guardrails", "unreachable")]
    assert result.guard.verdict == "HANDOVER"  # fail closed: nothing is answered freely without a verdict
    assert chain.bodies("answer")[0]["guard"]["verdict"] == "HANDOVER"
    record = await pipeline.store.get("t-err")
    assert not record.ok and record.result["failures"] == [{"step": "guardrails", "kind": "unreachable"}]
    assert [(s.name, s.ok, s.error) for s in record.spans if s.parent is None] == [
        ("privacy", True, None), ("guardrails", False, "unreachable"), ("answer", True, None)]


async def test_answer_engine_error_gives_service_unavailable(pipeline, chain):
    chain.answer = lambda body: httpx.Response(500, json={"detail": "boom"})
    result = await pipeline.run_turn(TurnRequest(text="Frage", locale="de-CH"))
    assert [(f.step, f.kind) for f in result.failures] == [("answer", "http_5xx")]
    assert result.display_text == responses.get("service_unavailable", "de").display and result.fallback


async def test_forget_clears_both_sides(pipeline, chain):
    await pipeline.run_turn(TurnRequest(text="Frage", locale="de-CH", session_id="s1"))
    assert await pipeline.forget("s1") is True
    assert pipeline.history.get("s1") == [] and await pipeline.forget("s1") is False
    assert chain.calls[-1][:3] == ("answer", "DELETE", "/v1/sessions/s1")
