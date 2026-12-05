"""Offline fixtures: a fake repo (devdash.demo) and fake health endpoints (httpx MockTransport)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from devdash.app import create_app
from devdash.demo import write_repo
from devdash.settings import ServiceSpec, Settings

FAKE_SERVICES = {
    "orchestrator": ServiceSpec(url="http://orch.test", label="orchestrator", port=8060),
    "privacy": ServiceSpec(url="http://privacy.test", label="privacy-filter", port=8010),
    "answer": ServiceSpec(url="http://answer.test", label="answer-engine", port=8040),
    "tts": ServiceSpec(url="http://tts.test", health_path="/healthz", label="tts-api", port=8000),
    "knowledge": ServiceSpec(url="http://knowledge.test", label="knowledge-api", port=8030),
}


class FakeServices:
    """Health answers per host; a test changes them between refreshes."""

    def __init__(self) -> None:
        self.breaker = "closed"
        self.down: set[str] = set()
        self.slow: set[str] = set()
        self.calls: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.calls.append(f"{request.method} {host}{request.url.path}")
        name = host.split(".")[0]
        if name in self.down:
            raise httpx.ConnectError("refused", request=request)
        if name in self.slow:
            raise httpx.ReadTimeout("slow", request=request)
        if name == "orch" and request.url.path == "/v1/config":
            return httpx.Response(200, json={"default_locale": "de-CH", "features": {"voice": True}, "services": {}})
        bodies: dict[str, Any] = {
            "orch": {"status": "ok", "services": {"answer": {"status": "ok", "ms": 5, "breaker": {
                "state": self.breaker, "failures": 3 if self.breaker == "open" else 0, "retry_in_s": None}}}},
            "privacy": {"status": "ok", "llm_configured": True},
            "answer": {"status": "ok", "prompt_version": "2026-12-05.3", "models": {"compose": "70b"},
                       "memory": "sqlite"},
            "tts": {"status": "ok", "providers": {"elevenlabs": True}},
            "knowledge": {"status": "ok", "postgres": True, "qdrant": False},
        }
        return httpx.Response(200, json=bodies.get(name, {"status": "ok"}))


@pytest.fixture
def repo(tmp_path: Path) -> dict[str, Any]:
    return write_repo(tmp_path / "repo")


@pytest.fixture
def fake_services() -> FakeServices:
    return FakeServices()


@pytest.fixture
def make_settings(repo: dict[str, Any]) -> Callable[..., Settings]:
    def make(**overrides: Any) -> Settings:
        return Settings(repo_root=repo["root"], background=False, services=FAKE_SERVICES,
                        orchestrator_url="http://orch.test", **overrides)

    return make


@pytest.fixture
def client(make_settings: Callable[..., Settings], fake_services: FakeServices) -> Iterator[TestClient]:
    app = create_app(make_settings(), transport=httpx.MockTransport(fake_services.handler))
    with TestClient(app) as c:
        yield c


def refresh(client: TestClient, name: str) -> None:
    """Run one source's refresh on the app's event loop (background loops are off in the tests)."""
    src = client.app.state.ctx.sources[name]  # type: ignore[attr-defined]
    client.portal.call(src.safe_refresh)  # type: ignore[union-attr]
