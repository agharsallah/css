"""Conversations through POST /v1/answer (fake Apertus, fake knowledge): follow-ups, clarifying questions, blocked
turns, isolation of sessions, tool calls in the trace, tool failures, the text channel and the SQLite memory."""

from __future__ import annotations

import re
import threading
import time

import httpx
from conftest import FakeGateway, FakeKnowledge, completion, composed, tool_call, understood
from fastapi.testclient import TestClient

from answer_engine.api import create_app
from answer_engine.knowledge import KnowledgeError
from answer_engine.memory import SQLiteStore

CALC_370 = ("Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 [1]. Zuerst die Franchise von CHF 300, "
            "dann 10 % Selbstbehalt [1].")
CALC_550 = "Mit Franchise CHF 500 zahlen Sie CHF 550 [1]. Zuerst die Franchise, dann 10 % Selbstbehalt [1]."


def post(client: TestClient, text: str, session_id: str | None = None, **extra) -> dict:
    body = {"text": text, "locale": extra.pop("locale", "de-CH"), **extra}
    if session_id:
        body["session_id"] = session_id
    response = client.post("/v1/answer", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def app_client(engine) -> TestClient:
    return TestClient(create_app(engine))


def step_names(result: dict) -> list[str]:
    return [s["name"] for s in result["trace"]["steps"]]


# ---------- follow-ups ----------


def test_follow_up_keeps_the_bill_changes_the_franchise_and_calculates_again(make_engine):
    gw = FakeGateway(understand=[understood("CALCULATE", {"bill": 1000, "franchise": 300}),
                                 understood("CALCULATE", {"franchise": 500})],
                     compose=[composed(CALC_370, "Sie zahlen 370 Franken.", "CALCULATE"),
                              composed(CALC_550, "Sie zahlen 550 Franken.", "CALCULATE")])
    kb = FakeKnowledge()
    client = app_client(make_engine(gw, kb))
    first = post(client, "Rechnung 1000 Franken, Franchise 300. Was zahle ich?", "conv-1", trace_id="turn-1")
    second = post(client, "und mit 500?", "conv-1", trace_id="turn-2")
    assert first["numbers"]["calculator"]["customer"] == 370
    assert second["numbers"]["calculator"]["bill"] == 1000 and second["numbers"]["calculator"]["customer"] == 550
    assert "calculator" in step_names(second)  # the calculator ran again, visible in the trace of turn 2
    assert second["display_text"].startswith("Sie zahlen CHF 550")
    # one conversation = one thread in the gateway's logs; every knowledge call carries the turn's trace id
    assert {h.get("x-keera-session") for h in gw.headers} == {"conv-1"}
    assert [s["trace_id"] for s in kb.searches] == ["turn-1", "turn-2"]


def test_an_answer_to_our_clarifying_question_is_joined_to_it(make_engine):
    question = "Wie hoch ist Ihre Franchise?"
    gw = FakeGateway(understand=[understood("CALCULATE", {"bill": 900}), understood("ANSWER", {"franchise": 300})],
                     compose=[composed(f"Zuerst zahlen Sie die Franchise [1]. {question}", question, "CLARIFY",
                                       follow_up_question=question),
                              composed("Sie zahlen CHF 360, die Krankenkasse übernimmt CHF 540 [1].",
                                       "Sie zahlen 360 Franken.", "CALCULATE")])
    engine = make_engine(gw)
    client = app_client(engine)
    first = post(client, "Ich habe eine Rechnung über 900 Franken. Was zahle ich?", "conv-2")
    assert first["behaviour"] == "CLARIFY" and first["follow_up_question"] == question
    second = post(client, "300", "conv-2")
    content = gw.bodies("understand")[1]["messages"][1]["content"]
    assert f'<answer_to_our_question question="{question}">' in content and "300" in content
    # the reply completes the calculation we asked for: calculated, although the understand step said ANSWER
    assert second["behaviour"] == "CALCULATE" and "calculator" in step_names(second)
    assert second["numbers"]["calculator"]["customer"] == 360
    assert engine.store.load("conv-2").pending_question is None


def test_a_reply_without_the_missing_amount_stays_a_clarification(make_engine):
    question = "Wie hoch ist die Rechnung?"
    gw = FakeGateway(understand=[understood("CALCULATE", {"franchise": 2000}), understood("CLARIFY", {})],
                     compose=composed(f"Zuerst zahlen Sie die Franchise [1]. {question}", question, "CLARIFY",
                                      follow_up_question=question))
    client = app_client(make_engine(gw))
    post(client, "Ich habe 2000 Franken Franchise. Was zahle ich?", "conv-3")
    second = post(client, "Weiss ich nicht genau.", "conv-3")
    assert second["behaviour"] == "CLARIFY" and "calculator" not in step_names(second)


def test_a_changed_input_with_bill_and_franchise_known_is_calculated_not_clarified(make_engine):
    # clarify -> calculate -> what-if: the small model labels the what-if CLARIFY (it wants the optional "already
    # paid"), but nothing the calculator needs is missing, so the turn is calculated with the new franchise
    question = "Wie hoch ist die Rechnung und Ihre Franchise?"
    gw = FakeGateway(
        understand=[understood("CLARIFY", {}), understood("CALCULATE", {"bill": 900, "franchise": 300}),
                    understood("CLARIFY", {"bill": 900, "franchise": 500})],
        compose=[composed(f"Zuerst zahlen Sie die Franchise [1]. {question}", question, "CLARIFY",
                          follow_up_question=question),
                 composed("Zuerst die Franchise, dann 10 % [1].", "Zuerst die Franchise.", "CALCULATE"),
                 composed("Zuerst die Franchise, dann 10 % [1].", "Zuerst die Franchise.", "CALCULATE")])
    client = app_client(make_engine(gw))
    post(client, "Wie viel zahle ich bei meiner Arztrechnung?", "conv-8")
    assert post(client, "Rechnung 900, Franchise 300.", "conv-8")["numbers"]["calculator"]["customer"] == 360
    third = post(client, "Und wenn die Franchise 500 wäre?", "conv-8")
    assert third["behaviour"] == "CALCULATE" and "calculator" in step_names(third)
    assert (third["numbers"]["calculator"]["bill"], third["numbers"]["calculator"]["customer"]) == (900, 540)


def test_a_clarification_without_a_new_input_is_not_turned_into_a_calculation(make_engine):
    # the model repeats the known facts but this message gives no new calculator input: its CLARIFY stands
    gw = FakeGateway(
        understand=[understood("CALCULATE", {"bill": 900, "franchise": 300}),
                    understood("CLARIFY", {"bill": 900, "franchise": 300})],
        compose=[composed("Zuerst die Franchise, dann 10 % [1].", "Zuerst die Franchise.", "CALCULATE"),
                 composed("Meinen Sie die Franchise oder den Selbstbehalt [1]?", "Welchen Teil meinen Sie?",
                          "CLARIFY", follow_up_question="Welchen Teil meinen Sie?")])
    client = app_client(make_engine(gw))
    post(client, "Rechnung 900, Franchise 300. Was zahle ich?", "conv-9")
    second = post(client, "Das verstehe ich nicht ganz.", "conv-9")
    assert second["behaviour"] == "CLARIFY" and "calculator" not in step_names(second)


CALC_770 = "Sie zahlen CHF 770, die Krankenkasse übernimmt CHF 4'230 [1]. Zuerst die Franchise, dann 10 % [1]."


def _after_a_calculation(make_engine, second: dict, compose_behaviour: str, session: str):
    """Turn 1 calculates bill 5000 / franchise 300; turn 2 is understood as `second`."""
    gw = FakeGateway(understand=[understood("CALCULATE", {"bill": 5000, "franchise": 300}), second],
                     compose=[composed(CALC_770, "Sie zahlen 770 Franken.", "CALCULATE"),
                              composed("Zuerst die Franchise, dann der Selbstbehalt [1].", "Zuerst die Franchise.",
                                       compose_behaviour)])
    client = app_client(make_engine(gw))
    assert post(client, "Franchise 300, Rechnung 5000 Franken. Was zahle ich?", session)["behaviour"] == "CALCULATE"
    return post(client, "Und dann?", session)


def test_a_what_if_after_a_calculation_is_calculated_even_when_labelled_guide(make_engine):
    # the small model calls "and in the Multimed model?" GUIDE; it changes a calculator input of the calculation
    # just made, with every input known: code makes it the calculation again
    second = _after_a_calculation(make_engine, understood("GUIDE", {"insurance_model": "Multimed"}), "CALCULATE",
                                  "conv-w1")
    assert second["behaviour"] == "CALCULATE" and "calculator" in step_names(second)
    assert (second["numbers"]["calculator"]["bill"], second["numbers"]["calculator"]["customer"]) == (5000, 700)


def test_a_simpler_wording_of_a_calculation_is_the_calculation_again(make_engine):
    second = _after_a_calculation(make_engine, understood("ANSWER", {}, simplify=True), "CALCULATE", "conv-w2")
    assert second["behaviour"] == "CALCULATE" and second["numbers"]["calculator"]["customer"] == 770


def test_a_question_after_a_calculation_without_a_new_input_keeps_its_label(make_engine):
    # paired with the two above: "should I change my franchise model?" gives no new input and asks for no rewording
    second = _after_a_calculation(make_engine, understood("GUIDE", {"bill": 5000, "franchise": 300}), "GUIDE",
                                  "conv-w3")
    assert second["behaviour"] == "GUIDE" and "calculator" not in step_names(second)


def test_a_new_input_after_an_answer_is_not_turned_into_a_calculation(make_engine):
    # only a calculation just made is continued: after a plain answer a GUIDE turn stays GUIDE
    gw = FakeGateway(understand=[understood("ANSWER", {"bill": 5000, "franchise": 300}),
                                 understood("GUIDE", {"insurance_model": "Multimed"})],
                     compose=[composed("Die Franchise ist der Betrag pro Jahr [1].", "Die Franchise.", "ANSWER"),
                              composed("Im Multimed-Modell gehen Sie zuerst zur Hausärztin [1].", "Hausärztin.",
                                       "GUIDE")])
    client = app_client(make_engine(gw))
    post(client, "Was ist die Franchise?", "conv-w4")
    second = post(client, "Und das Multimed-Modell?", "conv-w4")
    assert second["behaviour"] == "GUIDE" and "calculator" not in step_names(second)


def test_the_rest_of_the_bill_after_the_franchise_is_a_calculator_number(make_engine):
    # the natural explanation names the part of the bill the 10 % applies to; it comes from the calculator, so the
    # number check keeps it (before: "number not found", the sentence was cut or the turn failed closed)
    display = ("Zuerst zahlen Sie die Franchise von CHF 1'500 [1]. Auf die restlichen CHF 1'700 zahlen Sie 10 % "
               "Selbstbehalt, also CHF 170 [1].")
    gw = FakeGateway(understand=understood("CALCULATE", {"bill": 3200, "franchise": 1500}),
                     compose=composed(display, "Zuerst die Franchise, dann 10 Prozent auf den Rest.", "CALCULATE"))
    result = post(app_client(make_engine(gw)), "Rechnung 3200 Franken, Franchise 1500. Was zahle ich?", "conv-11")
    assert result["numbers"]["calculator"]["co_payment_base"] == 1700
    assert "CHF 1'700" in result["display_text"]
    assert not [c["name"] for c in result["checks"] if c["name"] in ("numbers", "sentences_removed") and not c["ok"]]
    calc_input = gw.bodies("compose")[0]["messages"][1]["content"]
    assert '"2_rest_of_bill_after_franchise": 1700' in calc_input


def test_an_impossible_input_stays_a_clarification(make_engine):
    # a franchise level that does not exist: the calculator flags it, so the clarifying question stands
    question = "Eine Franchise von CHF 400 gibt es nicht. Welche haben Sie?"
    gw = FakeGateway(understand=understood("CLARIFY", {"bill": 900, "franchise": 400}),
                     compose=composed(f"Die Franchise ist CHF 300 oder mehr [1]. {question}", question, "CLARIFY",
                                      follow_up_question=question))
    client = app_client(make_engine(gw))
    first = post(client, "Rechnung 900, Franchise 400. Was zahle ich?", "conv-10")
    assert first["behaviour"] == "CLARIFY" and "calculator" not in step_names(first)


def test_a_further_bill_adds_to_what_the_earlier_bill_paid(make_engine):
    gw = FakeGateway(
        understand=[understood("CALCULATE", {"bill": 600, "franchise": 1000}),
                    understood("CALCULATE", {"bill": 900}, additional_bill=True)],
        compose=[composed("Sie zahlen CHF 600, die Krankenkasse übernimmt CHF 0 [1].", "600 Franken.", "CALCULATE"),
                 composed("Sie zahlen CHF 450, die Krankenkasse übernimmt CHF 450 [1].", "450 Franken.",
                          "CALCULATE")])
    engine = make_engine(gw)
    client = app_client(engine)
    post(client, "Franchise 1000 Franken, die erste Rechnung war 600 Franken.", "conv-4")
    second = post(client, "Und jetzt kommt noch eine über 900 Franken.", "conv-4")
    calc = second["numbers"]["calculator"]
    assert (calc["bill"], calc["franchise_part"], calc["co_payment"]) == (900, 400, 50)
    assert (calc["customer"], calc["insurer"]) == (450, 450)
    assert engine.store.load("conv-4").slots["franchise_already_paid"] == 600


def test_a_what_if_with_another_bill_does_not_add(make_engine):
    gw = FakeGateway(
        understand=[understood("CALCULATE", {"bill": 600, "franchise": 1000}),
                    understood("CALCULATE", {"bill": 900}, additional_bill=False)],
        compose=composed("Sie zahlen CHF 900, die Krankenkasse übernimmt CHF 0 [1].", "900 Franken.", "CALCULATE"))
    client = app_client(make_engine(gw))
    post(client, "Franchise 1000 Franken, Rechnung 600 Franken.", "conv-5")
    second = post(client, "Und wenn die Rechnung 900 Franken gewesen wäre?", "conv-5")
    assert second["numbers"]["calculator"]["customer"] == 900


# ---------- blocked turns ----------


def test_a_blocked_turn_is_remembered_but_its_template_is_not_a_fact(make_engine):
    gw = FakeGateway(understand=understood("ANSWER"), compose=[])
    engine = make_engine(gw)
    client = app_client(engine)
    blocked = post(client, "Ich habe Kopfschmerzen, was soll ich nehmen?", "conv-6",
                   guard={"verdict": "MEDICAL_REFER"})
    assert blocked["fallback"] and blocked["label"] == "MEDICAL_REFER"
    template_numbers = re.findall(r"\d{3,}", blocked["display_text"])
    assert template_numbers, "the medical template names an emergency number"
    number = template_numbers[0]
    gw.script["compose"] = [composed(f"Die Franchise ist CHF 300 [1]. Rufen Sie {number} an.", "300 Franken.")]
    second = post(client, "Und was zahlt die Grundversicherung?", "conv-6")
    state = engine.store.load("conv-6")
    assert state.turns[0].template == "MEDICAL_REFER" and state.turns[0].user.startswith("Ich habe Kopfschmerzen")
    for step in ("understand", "compose"):
        content = gw.bodies(step)[-1]["messages"][1]["content"]
        assert "standard message MEDICAL_REFER" in content and blocked["display_text"] not in content
    # the template's number is not a source: the sentence that reused it is removed
    assert number not in second["display_text"] and "CHF 300" in second["display_text"]
    assert any(c["name"] == "sentences_removed" for c in second["checks"])


# ---------- sessions ----------


def test_two_sessions_never_see_each_other_and_delete_forgets(make_engine):
    gw = FakeGateway(understand=understood(), compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."))
    client = app_client(make_engine(gw))
    post(client, "Meine Rechnung ist 4711 Franken.", "alice")
    post(client, "Was ist der Selbstbehalt?", "bob")
    bob = gw.bodies("understand")[1]["messages"][1]["content"]
    assert "4711" not in bob and "(none)" in bob
    assert client.delete("/v1/sessions/alice").status_code == 204
    assert client.delete("/v1/sessions/alice").status_code == 404
    post(client, "Und die Franchise?", "alice")
    assert "4711" not in gw.bodies("understand")[2]["messages"][1]["content"]
    assert {h.get("x-keera-session") for h in gw.headers} == {"alice", "bob"}


def test_turns_of_one_session_run_one_after_the_other(make_engine):
    def slow_understand(body):
        time.sleep(0.05)
        return completion(understood())

    gw = FakeGateway(understand=slow_understand, compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."))
    engine = make_engine(gw)
    threads = [threading.Thread(target=lambda i=i: engine.answer(
        engine_request(f"Frage {i}", "same"))) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(engine.store.load("same").turns) == 3  # no turn lost to a concurrent load/save
    assert len(engine.sessions) == 0  # the per-session locks are released


def engine_request(text: str, session_id: str):
    from answer_engine.models import AnswerRequest

    return AnswerRequest(text=text, locale="de-CH", session_id=session_id)


def test_sqlite_memory_keeps_a_conversation_across_a_restart(make_engine, tmp_path):
    path = tmp_path / "sessions.sqlite3"
    gw = FakeGateway(understand=[understood("CALCULATE", {"bill": 1000, "franchise": 300}),
                                 understood("CALCULATE", {"franchise": 500})],
                     compose=[composed(CALC_370, "370 Franken.", "CALCULATE"),
                              composed(CALC_550, "550 Franken.", "CALCULATE")])
    post(app_client(make_engine(gw, store=SQLiteStore(path))), "Rechnung 1000, Franchise 300", "conv-7")
    restarted = app_client(make_engine(gw, store=SQLiteStore(path)))  # a new process on the same file
    second = post(restarted, "und mit 500?", "conv-7")
    assert second["numbers"]["calculator"]["customer"] == 550


# ---------- tools ----------


class FlakyKnowledge(FakeKnowledge):
    """The prefetch works; searches from the compose tools fail."""

    def search(self, query, **kw):
        if len(self.searches) >= 1:
            self.searches.append({"query": query, "trace_id": kw.get("trace_id")})
            raise KnowledgeError("knowledge-api unreachable: ConnectError")
        return super().search(query, **kw)


class TwoStepKnowledge(FakeKnowledge):
    """The prefetch finds the first passage, a later search the second."""

    def search(self, query, **kw):
        found = super().search(query, **kw)  # later searches exclude the prefetched passage (exclude_ids)
        if len(self.searches) == 1:
            found.passages = found.passages[:1]
        return found


def test_tool_calls_are_trace_steps_with_sizes_never_text(make_engine):
    first = completion(None, [tool_call("search_knowledge", {"query": "Wählbare Franchisen"})])
    final = completion(composed("Wählbare Franchisen sind CHF 500 bis 2500 [2].", "500 bis 2500 Franken."))
    gw = FakeGateway(understand=understood(), compose=[first, final])
    result = post(app_client(make_engine(gw, TwoStepKnowledge())), "Welche Franchisen gibt es?", "conv-8",
                  trace_id="t-tools")
    tools = [s for s in result["trace"]["steps"] if s["name"].startswith("tool.")]
    assert [s["name"] for s in tools] == ["tool.search_knowledge"]
    step = tools[0]
    assert step["parent"] == "compose" and step["ok"] and step["ms"] >= 0 and step["start_ms"] is not None
    assert step["detail"]["result_chars"] > 0 and step["detail"]["pages"] == ["page:2"]
    assert step["detail"]["sources_added"] == 1
    retrieve = next(s for s in result["trace"]["steps"] if s["name"] == "retrieve")
    assert retrieve["detail"]["pages"] == ["page:1"]
    compose_step = next(s for s in result["trace"]["steps"] if s["name"] == "compose")
    assert compose_step["start_ms"] <= step["start_ms"]  # the tool ran inside compose
    dump = str(result["trace"])
    for passage in FakeKnowledge().passages:
        assert passage.text not in dump  # never the passage text
    assert result["trace"]["tool_calls"] == ["search_knowledge"]


def test_a_failing_tool_goes_back_to_the_model_once(make_engine):
    first = completion(None, [tool_call("search_knowledge", {"query": "Spitalbeitrag"})])
    final = completion(composed("Die ordentliche Franchise beträgt CHF 300 [1].", "300 Franken."))
    gw = FakeGateway(understand=understood(), compose=[first, final])
    result = post(app_client(make_engine(gw, FlakyKnowledge())), "Was kostet das Spital?", "conv-9")
    assert not result["fallback"] and result["behaviour"] == "ANSWER"
    tool = next(s for s in result["trace"]["steps"] if s["name"] == "tool.search_knowledge")
    assert not tool["ok"] and tool["detail"]["error"] == "failed" and tool["detail"]["failures"] == 1
    error_message = gw.bodies("compose")[1]["messages"][-1]
    assert error_message["role"] == "tool" and "not available" in error_message["content"]


def test_a_second_tool_failure_fails_closed_without_more_rounds(make_engine):
    call = completion(None, [tool_call("search_knowledge", {"query": "Spitalbeitrag"})])
    gw = FakeGateway(understand=understood(), compose=[call, call, call,
                                                       completion(composed("Unbelegt [1].", "Unbelegt."))])
    result = post(app_client(make_engine(gw, FlakyKnowledge())), "Was kostet das Spital?", "conv-10")
    assert result["fallback"] and result["trace"]["fail_reason"] == "ToolFailed"
    assert gw.steps().count("compose") == 2  # stopped at the second failure, no third round
    failed = [s for s in result["trace"]["steps"] if s["name"] == "tool.search_knowledge"]
    assert [s["ok"] for s in failed] == [False, False]


def test_a_tool_with_bad_arguments_counts_as_a_failure(make_engine):
    bad = completion(None, [tool_call("calculate_cost_share", {"bill": -5, "franchise": 300})])
    final = completion(composed("Die ordentliche Franchise beträgt CHF 300 [1].", "300 Franken."))
    gw = FakeGateway(understand=understood(), compose=[bad, final])
    result = post(app_client(make_engine(gw)), "Was zahle ich?", "conv-11")
    tool = next(s for s in result["trace"]["steps"] if s["name"] == "tool.calculate_cost_share")
    assert not tool["ok"] and not result["fallback"]


# ---------- channel ----------


def test_text_channel_skips_the_dialect_and_returns_no_speech(make_engine):
    gw = FakeGateway(understand=understood(), compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."),
                     dialect={"speech_text": "300 Franke."})
    client = app_client(make_engine(gw))
    typed = post(client, "Wie hoch ist die Franchise?", locale="gsw-BS", channel="text")
    assert "dialect" not in gw.steps() and typed["speech_text"] == ""
    assert typed["display_text"].startswith("Die Franchise ist CHF 300") and typed["speech_locale_used"] == "de-CH"
    spoken = post(client, "Wie hoch ist die Franchise?", locale="gsw-BS", channel="voice")
    assert gw.steps().count("dialect") == 1 and spoken["speech_text"] == "300 Franke."


def test_text_channel_template_has_no_speech(make_engine):
    client = app_client(make_engine(FakeGateway()))
    result = post(client, "Hilfe", guard={"verdict": "EMERGENCY", "emergency_number": "144"}, channel="text")
    assert result["fallback"] and result["speech_text"] == "" and "144" in result["display_text"]


def test_knowledge_receives_the_trace_id_in_body_and_header():
    from answer_engine.knowledge import HttpKnowledge

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.setdefault("calls", []).append((request.url.path, request.headers.get("x-trace-id"),
                                             request.read().decode() if request.method == "POST" else ""))
        if request.method == "POST":
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"content_id": "page:1", "title": "T", "url": "u", "text": "x"})

    kb = HttpKnowledge("http://kb.test", http=httpx.Client(transport=httpx.MockTransport(handler)))
    kb.search("Franchise", trace_id="abc")
    kb.read_document("page:1", trace_id="abc")
    kb.search("Franchise")
    (p1, h1, b1), (p2, h2, _), (_, h3, b3) = seen["calls"]
    assert (p1, h1) == ("/v1/search", "abc") and '"trace_id": "abc"' in b1.replace('":"', '": "')
    assert (p2, h2) == ("/v1/documents/page:1", "abc")
    assert h3 is None and "trace_id" not in b3
