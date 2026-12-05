"""/v1/sign/* relays to sign-api, with a fake sign-api."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from orchestrator.api import create_app

FRAMES = {"frames": [{"t": i, "hands": []} for i in range(8)], "compose": True}


@pytest.fixture
def api(settings, chain):
    with TestClient(create_app(settings, chain.transports())) as client:
        yield client


@pytest.mark.parametrize("path", ["/v1/sign/sign-in", "/v1/sign/v1/sign-in"])  # the second: SignApi's own paths
def test_sign_in_is_relayed_as_it_is(api, chain, path):
    r = api.post(path, json=FRAMES)
    assert r.status_code == 200 and r.json()["text"] == "Was kostet die Franchise?"
    assert chain.bodies("sign", "/v1/sign-in") == [FRAMES]


def test_compose_vocabulary_and_health(api, chain):
    assert api.post("/v1/sign/compose", json={"glosses": ["FRANCHISE", "KOSTEN"]}).json()["text"]
    assert api.get("/v1/sign/vocabulary").json()["glosses"] == ["FRANCHISE", "KOSTEN"]
    assert api.get("/v1/sign/health").json()["locale"] == "sgg-CH"
    assert [(m, p) for s, m, p, _ in chain.calls if s == "sign"] == [
        ("POST", "/v1/compose"), ("GET", "/v1/vocabulary"), ("GET", "/health")]


def test_sign_api_validation_errors_pass_through_for_the_sign_ui(api):
    r = api.post("/v1/sign/sign-in", json={"frames": []})
    assert r.status_code == 422 and r.json() == {"detail": "frames: at least 8 frames"}


@pytest.mark.parametrize(("method", "path"), [("GET", "/v1/sign/samples"), ("POST", "/v1/sign/eval"),
                                              ("GET", "/v1/sign/sign-in"), ("POST", "/v1/sign/../health")])
def test_only_the_voicebot_endpoints_are_relayed(api, chain, method, path):
    assert api.request(method, path).status_code in (404, 405)
    assert not [c for c in chain.calls if c[0] == "sign"]


def test_sign_api_down_is_service_unavailable(api, chain):
    chain.down.add("sign")
    r = api.post("/v1/sign/sign-in", json=FRAMES)
    assert r.status_code == 503
    assert r.json()["error"] | {"trace_id": None} == {"code": "service_unavailable", "step": "sign",
                                                      "kind": "unreachable", "status": None, "trace_id": None,
                                                      "session_id": None}
