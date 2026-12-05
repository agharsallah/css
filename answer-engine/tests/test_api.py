import httpx
from conftest import FakeGateway, composed, understood
from fastapi.testclient import TestClient

from answer_engine.api import create_app


def client(make_engine, gw):
    return TestClient(create_app(make_engine(gw)))


def test_answer_contract(make_engine):
    gw = FakeGateway(understand=understood(), compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."),
                     dialect={"speech_text": "300 Franke."})
    response = client(make_engine, gw).post("/v1/answer", json={
        "text": "Wie hoch ist die Franchise?", "locale": "Basel-gsw-BS", "session_id": "a1", "trace_id": "t1",
        "guard": {"verdict": "PASS", "injection_suspected": False, "rule": "apertus", "llm_checked": True},
        "channel": "voice"})
    assert response.status_code == 200
    body = response.json()
    for key in ("behaviour", "label", "speech_text", "display_text", "citations", "numbers", "follow_up_question",
                "next_step", "uncertainty", "language", "locale", "speech_locale_used", "checks", "trace",
                "session_id", "fallback"):
        assert key in body
    assert body["locale"] == "gsw-BS" and body["language"] == "de" and body["trace"]["trace_id"] == "t1"
    assert set(body["citations"][0]) >= {"n", "title", "url", "publisher", "section"}


def test_validation_error(make_engine):
    assert client(make_engine, FakeGateway()).post("/v1/answer", json={"text": ""}).status_code == 422


def test_delete_session(make_engine):
    gw = FakeGateway(understand=understood(), compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."))
    c = client(make_engine, gw)
    c.post("/v1/answer", json={"text": "Frage", "session_id": "x1"})
    assert c.delete("/v1/sessions/x1").status_code == 204
    assert c.delete("/v1/sessions/x1").status_code == 404


def test_health(make_engine):
    body = client(make_engine, FakeGateway()).get("/health").json()
    assert body["status"] == "ok" and body["knowledge"]["status"] == "ok" and body["llm_configured"]


# ---------- speaking an answer again in another dialect (POST /v1/dialect) ----------


def test_answer_carries_its_standard_speech_for_a_later_dialect(make_engine):
    gw = FakeGateway(understand=understood(), compose=composed("Die Franchise ist CHF 300 [1].", "300 Franken."),
                     dialect={"speech_text": "300 Franke."})
    body = client(make_engine, gw).post("/v1/answer", json={
        "text": "Wie hoch ist die Franchise?", "locale": "gsw-BS", "channel": "voice"}).json()
    assert body["speech_text"] == "300 Franke." and body["speech_text_standard"] == "300 Franken."
    typed = client(make_engine, gw).post("/v1/answer", json={
        "text": "Wie hoch ist die Franchise?", "locale": "gsw-BS", "channel": "text"}).json()
    assert typed["speech_text_standard"] is None  # typed answers are not spoken


def test_template_answers_have_no_standard_speech_to_re_render(make_engine):
    body = client(make_engine, FakeGateway()).post("/v1/answer", json={
        "text": "Hilfe", "locale": "gsw-BE", "guard": {"verdict": "EMERGENCY", "emergency_number": "144"}}).json()
    assert body["fallback"] and body["speech_text_standard"] is None


def test_dialect_endpoint_renders_the_standard_speech_with_the_same_checks(make_engine):
    gw = FakeGateway(dialect={"speech_text": "Si zahle 370 Franke."})
    body = client(make_engine, gw).post("/v1/dialect", json={
        "text": "Sie zahlen 370 Franken.", "locale": "Bern", "trace_id": "r1"}).json()
    assert body == {**body, "speech_text": "Si zahle 370 Franke.", "locale": "gsw-BE", "speech_locale_used": "gsw-BE"}
    assert gw.steps() == ["dialect"] and body["trace"]["trace_id"] == "r1"
    assert gw.bodies("dialect")[0]["messages"][1]["content"].find("Sie zahlen 370 Franken.") >= 0


def test_dialect_endpoint_falls_back_when_a_number_changes(make_engine):
    gw = FakeGateway(dialect=[{"speech_text": "Si zahle 307 Franke."}, {"speech_text": "Si zahle 3700 Franke."}])
    body = client(make_engine, gw).post("/v1/dialect", json={"text": "Sie zahlen 370 Franken.",
                                                              "locale": "gsw-VS"}).json()
    assert body["speech_text"] == "Sie zahlen 370 Franken." and body["speech_locale_used"] == "de-CH"
    assert any(c["name"] == "dialect_fallback" for c in body["checks"])


def test_dialect_endpoint_needs_no_model_for_a_standard_locale_or_an_unknown_region(make_engine):
    gw = FakeGateway()
    c = client(make_engine, gw)
    standard = c.post("/v1/dialect", json={"text": "300 Franken.", "locale": "de-CH"}).json()
    assert standard["speech_locale_used"] == "de-CH"
    unknown = c.post("/v1/dialect", json={"text": "300 Franken.", "locale": "gsw"}).json()
    assert unknown["speech_text"] == "300 Franken." and unknown["speech_locale_used"] == "de-CH"
    assert gw.calls == []


def test_dialect_endpoint_fails_closed_when_apertus_is_down(make_engine):
    gw = FakeGateway(dialect=httpx.Response(503, json={"error": "down"}))
    body = client(make_engine, gw).post("/v1/dialect", json={"text": "300 Franken.", "locale": "gsw-BS"}).json()
    assert body["speech_text"] == "300 Franken." and body["speech_locale_used"] == "de-CH"
    assert body["trace"]["fail_reason"]
