from __future__ import annotations

import pytest

from orchestrator.clients import Services
from orchestrator.pipeline import Pipeline
from orchestrator.sessions import SessionHistory
from orchestrator.settings import Settings
from orchestrator.trace import TraceStore

from fakes import FakeChain


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(traces_dir=tmp_path / "traces", eval_runs_dir=tmp_path / "eval_runs")


@pytest.fixture
def chain() -> FakeChain:
    return FakeChain()


@pytest.fixture
async def pipeline(settings, chain):
    services = Services.open(settings, chain.transports())
    pipe = Pipeline(services, TraceStore(settings.traces_dir, settings.trace_cache_size),
                    SessionHistory(settings.history_messages), settings)
    yield pipe
    await pipe.store.flush()
    await services.aclose()
