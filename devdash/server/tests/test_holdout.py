"""The no-overfitting rule across the whole API: a holdout case's words never reach a response."""

from __future__ import annotations

import json
from typing import Any

from devdash.demo import HOLDOUT_SENTINEL
from devdash.sources.trace_model import classify_session, split_of


def test_split_matches_the_orchestrator_cut() -> None:
    # orchestrator README: dev when sha256(id) % 100 < 70; on today's file 213 dev / 75 holdout
    ids = [f"{t}-{i:03d}" for t in "ABCDEFGHI" for i in range(1, 40)]
    share = sum(split_of(i) == "dev" for i in ids) / len(ids)
    assert 0.6 < share < 0.8
    assert classify_session("eval-20261205-060827-G-002")[0:2] == ("eval", "G-002")
    assert classify_session("eval-20261205-060827-B-003:f-noisy")[1] == "B-003"
    assert classify_session("dialects-20261205-044016-q01:gsw-BS") == ("dialects", None, False)
    assert classify_session("799d3caf") == ("live", None, False)


def test_holdout_traces_hide_their_text(client: Any) -> None:
    rows = client.get("/api/traces", params={"source": "eval", "limit": 50}).json()["rows"]
    hold = [r for r in rows if r["holdout"]]
    dev = [r for r in rows if not r["holdout"]]
    assert len(hold) == 3 and len(dev) == 3
    assert all(r["text"] is None for r in hold) and all(r["text"] for r in dev)
    detail = client.get(f"/api/traces/{hold[0]['trace_id']}").json()
    privacy = next(s for s in detail["record"]["spans"] if s["name"] == "privacy")
    assert privacy["detail"]["text"] == "[holdout: hidden]"
    assert client.get("/api/traces", params={"q": "holdout-secret"}).json()["total"] == 0
    sessions = client.get("/api/traces/sessions", params={"source": "eval"}).json()["rows"]
    s = next(x for x in sessions if x["holdout"])
    assert s["first_text"] is None
    assert HOLDOUT_SENTINEL not in json.dumps(client.get(f"/api/traces/sessions/{s['session_id']}").json())


def test_no_endpoint_returns_holdout_words(client: Any, repo: dict[str, Any]) -> None:
    runs = client.get("/api/evals/runs").json()["runs"]
    urls = ["/api/traces?limit=1000", "/api/traces/facets", "/api/traces/stats", "/api/traces/sessions",
            "/api/errors", "/api/evals/runs", "/api/evals/trends", "/api/config", "/api/plan", "/api/logs",
            "/api/health", "/api/sources"]
    urls += [f"/api/evals/runs/{r['id']}" for r in runs]
    ev = [r["id"] for r in runs if r["kind"] == "eval"]
    urls.append(f"/api/evals/compare?a={ev[1]}&b={ev[0]}")
    for row in client.get("/api/traces", params={"source": "eval"}).json()["rows"]:
        urls.append(f"/api/traces/{row['trace_id']}")
    for url in urls:
        resp = client.get(url)
        assert resp.status_code == 200, url
        assert HOLDOUT_SENTINEL not in resp.text, url
