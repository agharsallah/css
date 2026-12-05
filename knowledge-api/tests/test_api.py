"""HTTP contract (docs/API.md and the answer-engine contract): shapes, errors, auth, tools, client."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from knowledge_api.client import KnowledgeAPIError, KnowledgeClient
from knowledge_api.interfaces.api import create_app

CONTRACT_PASSAGE_FIELDS = {"id", "content_id", "title", "section", "url", "url_in_lang", "site", "publisher", "kind",
                           "content_type", "lang", "text", "score", "published_at", "updated_at", "signals"}
CONTRACT_SIGNALS = {"semantic_rank", "keyword_rank", "exact", "domain_boost", "rerank"}


@pytest.fixture
def client(container):
    with TestClient(create_app(container=container)) as c:
        yield c


def test_search_response_matches_contract(client):
    r = client.post("/v1/search", json={"query": "Unterschied Franchise Selbstbehalt", "lang": "de"})
    assert r.status_code == 200
    body = r.json()
    assert {"query", "lang", "expanded_queries", "results", "total_chars", "took_ms", "warnings"} <= set(body)
    assert body["results"]
    for p in body["results"]:
        assert set(p) >= CONTRACT_PASSAGE_FIELDS
        assert set(p["signals"]) >= CONTRACT_SIGNALS
        assert 0.0 <= p["score"] <= 1.0
        assert p["publisher"] in ("BAG", "CSS") and p["site"] in ("bag.admin.ch", "css.ch")
    assert body["expanded_queries"][0] == "Unterschied Franchise Selbstbehalt"
    assert "Server-Timing" in r.headers


def test_defaults_and_locale_codes(client):
    r = client.post("/v1/search", json={"query": "franchise", "lang": "fr-CH"})
    assert r.status_code == 200 and r.json()["lang"] == "fr"


@pytest.mark.parametrize("body", [
    {"query": ""}, {"query": "x" * 501}, {"query": "a", "top_k": 0}, {"query": "a", "top_k": 16},
    {"query": "a", "max_chars": 100}, {"query": "a", "lang": "xx"}, {"query": "a", "mode": "fuzzy"},
    {"query": "a", "sites": ["example.com"]}, {"lang": "de"},
])
def test_invalid_input_is_problem_json_422(client, body):
    r = client.post("/v1/search", json=body)
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    p = r.json()
    assert p["status"] == 422 and p["title"] and p["errors"]


def test_postgres_down_is_503(client, store):
    store.down = True
    r = client.post("/v1/search", json={"query": "Franchise"})
    assert r.status_code == 503
    assert r.headers["content-type"].startswith("application/problem+json")


def test_read_document_and_section_and_translation(client):
    r = client.get("/v1/documents/page:premiums_de")
    assert r.status_code == 200
    d = r.json()
    assert {"content_id", "title", "url", "site", "publisher", "lang", "updated_at", "text", "truncated",
            "sections"} <= set(d)
    assert "Kostenbeteiligung > Selbstbehalt" in " | ".join(d["sections"])
    s = client.get("/v1/documents/page:premiums_de", params={"section": "Kostenbeteiligung > Selbstbehalt"}).json()
    assert "Selbstbehalt beträgt" in s["text"] and "Franchise ist ein fester" not in s["text"]
    fr = client.get("/v1/documents/page:premiums_de", params={"lang": "fr"}).json()
    assert fr["lang"] == "fr" and fr["content_id"] == "page:premiums_fr"
    short = client.get("/v1/documents/page:premiums_de", params={"max_chars": 500}).json()
    assert short["truncated"] and len(short["text"]) <= 500


def test_read_document_errors(client):
    assert client.get("/v1/documents/page:nope").status_code == 404
    r = client.get("/v1/documents/page:premiums_de", params={"section": "Gibt es nicht"})
    assert r.status_code == 404 and r.json()["title"] == "Section not found"
    assert client.get("/v1/documents/page:premiums_de", params={"max_chars": 10}).status_code == 422


def test_tools_are_openai_schemas(client):
    tools = client.get("/v1/tools").json()
    names = [t["function"]["name"] for t in tools]
    assert names == ["search", "read_document"]
    for t in tools:
        assert t["type"] == "function"
        assert t["function"]["parameters"]["type"] == "object"
        assert len(t["function"]["description"]) > 200
    assert tools[0]["function"]["parameters"]["required"] == ["query"]


def test_health(client, semantic):
    h = client.get("/health").json()
    assert h == {**h, "status": "ok", "postgres": True, "qdrant": True}
    semantic.down = True
    assert client.get("/health").json()["status"] == "degraded"


def test_api_key_required_when_configured(container):
    container.settings.api_key = "secret"
    try:
        with TestClient(create_app(container=container)) as c:
            assert c.post("/v1/search", json={"query": "Franchise"}).status_code == 401
            assert c.post("/v1/search", json={"query": "Franchise"},
                          headers={"X-API-Key": "secret"}).status_code == 200
            assert c.get("/health").status_code == 200  # health stays open
    finally:
        container.settings.api_key = None


def test_python_client_round_trip(client):
    kc = KnowledgeClient("http://testserver")
    kc._http = client
    res = kc.search("Franchise Selbstbehalt", lang="de", top_k=3)
    assert res.results and len(res.results) <= 3
    doc = kc.read_document(res.results[0].content_id)
    assert doc.text
    assert kc.call_tool("search", {"query": "Franchise"})["results"]
    with pytest.raises(KnowledgeAPIError) as e:
        kc.read_document("page:nope")
    assert e.value.status == 404


def test_trace_id_in_the_search_body_is_echoed_and_logged_without_the_query(client, caplog):
    caplog.set_level(logging.INFO, logger="knowledge_api.http")
    r = client.post("/v1/search", json={"query": "Unterschied Franchise Selbstbehalt", "lang": "de",
                                        "trace_id": "20261205-B-017-t2"})
    assert r.status_code == 200
    assert r.json()["trace_id"] == "20261205-B-017-t2" and r.headers["X-Trace-Id"] == "20261205-B-017-t2"
    lines = [rec.getMessage() for rec in caplog.records]
    assert any("trace=20261205-B-017-t2" in line and line.startswith("search ") for line in lines)
    assert any("POST /v1/search 200" in line and "trace=20261205-B-017-t2" in line for line in lines)
    assert not any("Unterschied" in line for line in lines)  # the query is never logged


def test_trace_id_header_works_on_every_endpoint(client):
    r = client.get("/v1/documents/page:premiums_de", headers={"X-Trace-Id": "turn-7"})
    assert r.status_code == 200 and r.headers["X-Trace-Id"] == "turn-7"
    s = client.post("/v1/search", json={"query": "Franchise"}, headers={"X-Trace-Id": "turn-8"})
    assert s.json()["trace_id"] == "turn-8"
    assert client.post("/v1/search", json={"query": "Franchise"}).json()["trace_id"] is None


def test_a_trace_id_that_is_not_a_plain_id_is_refused_or_ignored(client):
    bad = client.post("/v1/search", json={"query": "Franchise", "trace_id": "a b\nc"})
    assert bad.status_code == 422
    r = client.get("/v1/documents/page:premiums_de", headers={"X-Trace-Id": "x" * 200})
    assert r.status_code == 200 and "X-Trace-Id" not in r.headers
