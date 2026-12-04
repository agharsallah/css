"""Shared fixtures: real-site fixture files, isolated settings, a network guard and the Postgres test database."""

from __future__ import annotations

import os
import socket
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from bag_corpus.config import Settings

from fakes import InMemoryCorpus

TEST_DSN_ENV = "BAGCORPUS_TEST_DATABASE_URL"
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


# ---------------------------------------------------------------- no real network, ever
class NetworkBlocked(AssertionError):
    pass


@pytest.fixture(autouse=True, scope="session")
def _block_network():
    """Any Python-level socket connect to a non-local host fails the test loudly (httpx.MockTransport never
    opens a socket, so a test that reaches this guard forgot to inject a transport)."""
    original = socket.socket.connect

    def guarded(self, address):  # noqa: ANN001, ANN202
        if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in _LOCAL_HOSTS:
            raise NetworkBlocked(f"test tried to open a network connection to {address!r}")
        return original(self, address)

    socket.socket.connect = guarded
    yield
    socket.socket.connect = original


# ---------------------------------------------------------------- settings and fakes
@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Defaults only: no .env file and no BAGCORPUS_* variables from the developer's shell."""
    for name in list(os.environ):
        if name.startswith("BAGCORPUS_") and not name.startswith("BAGCORPUS_TEST_"):
            monkeypatch.delenv(name)
    return Settings(_env_file=None, data_dir=tmp_path / "data")


@pytest.fixture
def corpus() -> InMemoryCorpus:
    return InMemoryCorpus()


# ---------------------------------------------------------------- Postgres (integration)
def _test_dsn() -> str:
    dsn = os.environ.get(TEST_DSN_ENV)
    if not dsn:
        pytest.skip(f"{TEST_DSN_ENV} not set")
    dbname = urlsplit(dsn).path.lstrip("/")
    if "test" not in dbname:
        pytest.skip(f"{TEST_DSN_ENV} must name a throwaway database (name containing 'test'); got {dbname!r}")
    return dsn


@pytest.fixture(scope="module")
def pg_conn():  # noqa: ANN201
    """One connection per test module on a freshly migrated schema."""
    from bag_corpus.infrastructure import postgres

    conn = postgres.connect(_test_dsn())
    conn.execute("DROP SCHEMA IF EXISTS corpus CASCADE")
    postgres.migrate(conn)
    yield conn
    conn.close()


@pytest.fixture
def pg_corpus(pg_conn):  # noqa: ANN001, ANN201
    """An empty corpus for each test: tables are emptied at the start, so a failing test leaves its rows."""
    from bag_corpus.infrastructure.postgres import PostgresCorpus

    tables = [r["tablename"] for r in pg_conn.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'corpus' AND tablename <> 'schema_migration'")]
    pg_conn.execute(f"TRUNCATE {', '.join('corpus.' + t for t in tables)} RESTART IDENTITY CASCADE")
    pg_conn.execute("SELECT pg_advisory_unlock_all()")
    return PostgresCorpus(pg_conn, code_revision="test", host="pytest")
