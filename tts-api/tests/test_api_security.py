"""Authentication, rate limiting and client identity in audit logs."""

import json
import re

import pytest

PROBLEM = "application/problem+json"
SPEECH = {"text": "Grüezi"}


@pytest.fixture
def auth_client(make_settings, make_client):
    def _make(**overrides):
        return make_client(make_settings(auth_enabled=True, api_keys=["secret-key"], **overrides))

    return _make


@pytest.mark.parametrize(
    "headers",
    [{}, {"X-API-Key": "wrong-key"}, {"X-API-Key": "secret-key-but-longer"}],
    ids=["missing", "wrong", "prefix-match"],
)
def test_request_without_a_valid_key_is_401(auth_client, headers):
    r = auth_client().post("/v1/speech", json=SPEECH, headers=headers)

    assert r.status_code == 401
    assert r.headers["content-type"] == PROBLEM
    assert r.json()["type"] == "https://docs.tts-api.local/problems/unauthorized"


def test_non_ascii_api_key_is_401_not_a_server_error(auth_client):
    client = auth_client()

    r = client.get("/v1/styles", headers={"X-API-Key": "caf\xe9".encode("latin-1")})

    assert r.status_code == 401


def test_request_with_the_right_key_is_served(auth_client):
    r = auth_client().post("/v1/speech", json=SPEECH, headers={"X-API-Key": "secret-key"})

    assert r.status_code == 200


def test_catalog_endpoints_require_the_key_too(auth_client):
    client = auth_client()

    assert client.get("/v1/voices").status_code == 401
    assert client.get("/v1/voices", headers={"X-API-Key": "secret-key"}).status_code == 200


def test_requests_over_the_limit_get_429_with_retry_after(make_settings, make_client):
    client = make_client(make_settings(rate_limit_per_minute=2))

    statuses = [client.get("/v1/styles").status_code for _ in range(3)]

    assert statuses == [200, 200, 429]
    r = client.get("/v1/styles")
    assert r.json()["type"] == "https://docs.tts-api.local/problems/rate-limited"
    assert 1 <= int(r.headers["retry-after"]) <= 61


def test_without_auth_the_api_key_header_does_not_buy_a_fresh_bucket(make_settings, make_client):
    client = make_client(make_settings(rate_limit_per_minute=2))

    statuses = [client.get("/v1/styles", headers={"X-API-Key": f"made-up-{i}"}).status_code for i in range(3)]

    assert statuses == [200, 200, 429]


def test_each_valid_key_has_its_own_bucket(make_settings, make_client):
    client = make_client(make_settings(auth_enabled=True, api_keys=["key-a", "key-b"], rate_limit_per_minute=1))

    a1 = client.get("/v1/styles", headers={"X-API-Key": "key-a"}).status_code
    b1 = client.get("/v1/styles", headers={"X-API-Key": "key-b"}).status_code
    a2 = client.get("/v1/styles", headers={"X-API-Key": "key-a"}).status_code

    assert (a1, b1, a2) == (200, 200, 429)


def test_repeated_failed_auth_is_rate_limited_per_ip(auth_client):
    client = auth_client(rate_limit_per_minute=2)

    statuses = [client.get("/v1/styles", headers={"X-API-Key": f"guess-{i}"}).status_code for i in range(3)]

    assert statuses == [401, 401, 429]


def test_anonymous_audit_client_is_a_hashed_ip_never_the_raw_address(make_settings, make_client):
    settings = make_settings()

    make_client(settings).post("/v1/speech", json=SPEECH)

    raw = settings.audit_log_path.read_text(encoding="utf-8")
    assert re.fullmatch(r"ip:[0-9a-f]{12}", json.loads(raw)["client"])
    assert "testclient" not in raw


def test_authenticated_audit_client_is_a_key_fingerprint_not_the_key(make_settings, make_client):
    settings = make_settings(auth_enabled=True, api_keys=["secret-key"])

    make_client(settings).post("/v1/speech", json=SPEECH, headers={"X-API-Key": "secret-key"})

    raw = settings.audit_log_path.read_text(encoding="utf-8")
    assert re.fullmatch(r"key:[0-9a-f]{12}", json.loads(raw)["client"])
    assert "secret-key" not in raw
