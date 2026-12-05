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


def test_timeline(make_engine):
    c = client(make_engine, FakeGateway())
    r = c.post("/v1/timeline", json={"franchise": 2500, "bills": [{"amount": 800}, {"amount": 4000}]})
    assert r.status_code == 200
    body = r.json()
    assert [row["phase_after"] for row in body["rows"]] == ["franchise", "co_payment"]
    assert body["totals"]["customer"] == 2500 + 230
    assert c.post("/v1/timeline", json={"franchise": 300, "bills": []}).status_code == 422
