from __future__ import annotations

import httpx
from conftest import example
from fastapi.testclient import TestClient

from extra_generation.api import create_app
from extra_generation.client import VisualService
from extra_generation.models import VisualRequest

BILL = "Sie zahlen CHF 370 (CHF 300 Franchise, CHF 70 Selbstbehalt), die CSS übernimmt CHF 630 von CHF 1'000."


def test_visual_endpoint(make_generator):
    gen, _ = make_generator(example("bill-split.chart"))
    api = TestClient(create_app(gen))
    body = api.post("/v1/visual", json={"text": BILL, "form": "donut", "locale": "Basel"}).json()
    assert body["ok"] and body["form"] == "donut" and body["locale"] == "de-CH"
    assert body["visual"]["chart"]["type"] == "donut" and body["trace"]["attempts"][0]["errors"] == []


def test_no_visual_is_still_a_200(make_generator):
    gen, _ = make_generator()
    r = TestClient(create_app(gen)).post("/v1/visual", json={"text": "Was ist eine Franchise?", "form": "bar"})
    assert r.status_code == 200 and r.json()["ok"] is False and r.json()["reason"] == "no_numbers"


def test_a_bad_request_is_a_422(make_generator):
    gen, _ = make_generator()
    api = TestClient(create_app(gen))
    assert api.post("/v1/visual", json={"text": ""}).status_code == 422
    assert api.post("/v1/visual", json={"text": "x", "form": "pie"}).status_code == 422
    assert api.post("/v1/visual", json={"text": "x", "colour": "red"}).status_code == 422


def test_validate_forms_schema_health(make_generator):
    gen, _ = make_generator()
    api = TestClient(create_app(gen))
    ok = api.post("/v1/visual/validate", json={"visual": example("year-progress.chart"), "form": "line"}).json()
    assert ok == {"ok": True, "form": "line", "errors": []}
    bad = api.post("/v1/visual/validate", json={"visual": {"kind": "pie"}}).json()
    assert not bad["ok"] and '$.kind: must be "chart" or "slides"' in bad["errors"]
    assert [f["id"] for f in api.get("/v1/forms").json()] == ["auto", "chart", "bar", "line", "donut", "slides"]
    assert api.get("/v1/schema").json()["title"] == "Visual"
    health = api.get("/health").json()
    assert health["status"] == "ok" and health["model"] == "apertus-v1-5-8b" and "slides" in health["forms"]


def test_the_client_talks_to_the_api_and_never_raises(make_generator):
    gen, _ = make_generator(example("bill-split.chart"))
    app_client = TestClient(create_app(gen))
    service = VisualService("http://testserver", client=app_client)
    result = service.generate(VisualRequest(text=BILL, form="donut"))
    assert result.ok and result.visual["chart"]["type"] == "donut"

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    offline = VisualService("http://x", client=httpx.Client(transport=httpx.MockTransport(down)))
    result = offline.generate({"text": BILL})
    assert not result.ok and result.reason == "service_unavailable" and "ConnectError" in result.errors[0]
    failing = VisualService("http://x", client=httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(500, text="boom"))))
    assert failing.generate({"text": BILL}).errors == ["HTTPStatusError: boom"]


def test_the_guard_alone_and_the_health_of_the_review(make_generator):
    from conftest import FakeReviewer

    reviewer = FakeReviewer("UNSUPPORTED $.takeaway not in the answer")
    gen, _ = make_generator(reviewer=reviewer)
    api = TestClient(create_app(gen))
    body = api.post("/v1/visual/review", json={"answer": BILL, "visual": example("bill-split.chart"),
                                               "locale": "fr-CH"}).json()
    assert body["verdict"] == "UNSUPPORTED" and body["issues"][0]["path"] == "$.takeaway"
    assert reviewer.calls[0]["lang"] == "fr" and reviewer.calls[0]["answer"] == BILL
    assert api.post("/v1/visual/review", json={"answer": BILL}).status_code == 422
    off, _ = make_generator()
    assert TestClient(create_app(off)).post("/v1/visual/review", json={"answer": BILL, "visual": {}}).json()[
        "verdict"] == "HANDOVER"
    health = api.get("/health").json()
    assert health["review"]["by"] == "apertus" and "deadline_s" in health and "cache" in health
