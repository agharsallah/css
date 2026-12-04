"""Composition root: the one place that picks the adapters and wires them to the use cases."""

from __future__ import annotations

import json
import logging
import socket
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import structlog

from bag_corpus.application import documents, export, harvest, indexing
from bag_corpus.application.context import Context, StepResult
from bag_corpus.application.pipeline import STEPS, Step, run_pipeline
from bag_corpus.config import Settings
from bag_corpus.domain.model import Language, SourceKind
from bag_corpus.infrastructure import postgres, queries
from bag_corpus.infrastructure.bag_site import BagSite
from bag_corpus.infrastructure.css_site import CssSite
from bag_corpus.infrastructure.extract import DefaultExtractor
from bag_corpus.infrastructure.http import PoliteClient
from bag_corpus.infrastructure.storage import FileBlobStore


def configure_logging(settings: Settings) -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, stream=sys.stderr, format="%(message)s")
    for noisy in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    renderer = (structlog.processors.JSONRenderer() if settings.log_format == "json"
                else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty()))
    structlog.configure(
        processors=[structlog.contextvars.merge_contextvars, structlog.processors.add_log_level,
                    structlog.processors.TimeStamper(fmt="iso", utc=True),
                    structlog.processors.StackInfoRenderer(), structlog.processors.format_exc_info, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )


class App:
    """Holds the long-lived adapters for one CLI invocation."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.conn = postgres.connect(settings.database_url)
        self.repo = postgres.PostgresCorpus(self.conn, code_revision=settings.code_revision, host=socket.gethostname())
        self.blobs = FileBlobStore(settings.raw_dir)
        self._client: PoliteClient | None = None
        self._site: BagSite | None = None
        self._css: CssSite | None = None
        self._embedder = None
        self._vectors = None

    def close(self) -> None:
        if self._client:
            self._client.close()
        self.repo.flush()
        self.conn.close()

    # ------------------------------------------------------------ lazily built adapters
    @property
    def client(self) -> PoliteClient:
        if self._client is None:
            s = self.settings
            self._client = PoliteClient(
                user_agent=s.user_agent, requests_per_second=s.requests_per_second, timeout=s.timeout_seconds,
                max_retries=s.max_retries, respect_robots=s.respect_robots,
                abort_after_consecutive_errors=s.abort_after_consecutive_errors, on_fetch=self.repo.log_fetch)
        return self._client

    @property
    def site(self) -> BagSite:
        if self._site is None:
            s = self.settings
            self._site = BagSite(self.client, base_url=s.base_url, news_api_url=s.news_api_url,
                                 publisher_id=s.news_publisher_id)
        return self._site

    @property
    def css(self) -> CssSite:
        if self._css is None:
            self._css = CssSite(self.client, base_url=self.settings.css_base_url,
                                sections=self.settings.css_section_list)
        return self._css

    def vector_adapters(self, *, enabled: bool = True):  # noqa: ANN201
        s = self.settings
        if not enabled or not s.qdrant_url:
            return None, None
        if self._embedder is None:
            from bag_corpus.infrastructure.vectors import FastEmbedder, QdrantIndex

            self._embedder = FastEmbedder(s.embed_model, cache_dir=s.embed_cache_dir, batch_size=s.embed_batch_size,
                                         threads=s.embed_threads)
            self._vectors = QdrantIndex(s.qdrant_url, api_key=s.qdrant_api_key, collection=s.qdrant_collection)
        return self._embedder, self._vectors

    def context(self, run_id: int, trigger: str) -> Context:
        self.client.run_id = run_id            # every request is logged under the step's run
        return Context(settings=self.settings, blobs=self.blobs, run_id=run_id, trigger=trigger,
                       on_progress=lambda data: self.repo.set_progress(run_id, data))

    # ------------------------------------------------------------ steps
    def _pages(self, ctx: Context, *, langs: Sequence[Language], limit: int | None, force: bool) -> StepResult:
        marker = self.site.site_marker()
        self.repo.set_site_marker(ctx.run_id, marker)
        return harvest.harvest_pages(ctx, self.site, self.repo, self.repo, langs=langs, limit=limit, force=force,
                                     site_marker=marker)

    def _css_pages(self, ctx: Context, *, langs: Sequence[Language], limit: int | None, force: bool) -> StepResult:
        marker = self.css.site_marker()
        self.repo.set_site_marker(ctx.run_id, marker)
        return harvest.harvest_pages(ctx, self.css, self.repo, self.repo, langs=langs, limit=limit, force=force,
                                     site_marker=marker, step="css_pages", source=SourceKind.CSS_PAGE)

    def _press(self, ctx: Context, *, langs: Sequence[Language], limit: int | None,
               since: datetime | None) -> StepResult:
        return harvest.harvest_press_releases(ctx, self.site, self.repo, self.repo, langs=langs, since=since,
                                              limit=limit)

    def _documents(self, ctx: Context, *, limit: int | None) -> StepResult:
        s = self.settings
        return documents.harvest_documents(
            ctx, self.site, self.repo, DefaultExtractor(ocr=s.pdf_ocr), limit=limit, workers=s.extract_workers,
            time_budget_seconds=s.documents_time_budget_minutes * 60 if s.documents_time_budget_minutes else None)

    def _export(self, ctx: Context) -> StepResult:
        return export.export_markdown(ctx, self.repo)

    def _index(self, ctx: Context, *, limit: int | None, vectors: bool, rebuild: bool) -> StepResult:
        embedder, index = self.vector_adapters(enabled=vectors)
        if rebuild:
            if index:
                index.drop()
            self.repo.reset_index_state()
        budget = self.settings.index_time_budget_minutes
        return indexing.build_index(ctx, self.repo, embedder, index, limit=limit,
                                    time_budget_seconds=budget * 60 if budget else None)

    def run(self, *, steps: Sequence[str], trigger: str, langs: Sequence[Language], limit: int | None = None,
            force: bool = False, since: datetime | None = None, vectors: bool = True, rebuild: bool = False) -> dict:
        unknown = set(steps) - set(STEPS)
        if unknown:
            raise ValueError(f"unknown steps {sorted(unknown)}; choose from {', '.join(STEPS)}")
        actions = {
            "pages": partial(self._pages, langs=langs, limit=limit, force=force),
            "press_releases": partial(self._press, langs=langs, limit=limit, since=since),
            "css_pages": partial(self._css_pages, langs=langs, limit=limit, force=force),
            "documents": partial(self._documents, limit=None if limit is None else limit * 5),
            "export": self._export,
            "index": partial(self._index, limit=None, vectors=vectors, rebuild=rebuild),
        }
        ordered = [Step(name, actions[name]) for name in STEPS if name in steps]
        params = {"steps": list(steps), "langs": [x.value for x in langs], "limit": limit, "force": force,
                  "since": since.isoformat() if since else None, "vectors": vectors,
                  "requests_per_second": self.settings.requests_per_second}
        results = run_pipeline(self.repo, ordered, trigger=trigger, params=params,
                               make_context=lambda run_id: self.context(run_id, trigger),
                               on_finish=self.write_status)
        return {name: {"status": r.status, **r.as_stats()} for name, r in results.items()}

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        conn = self.conn
        last = {r["kind"]: r for r in queries.last_runs_by_kind(conn)}
        now = datetime.now(UTC)
        checks = []
        for kind, max_hours in (("pages", 36), ("press_releases", 6), ("index", 36)):
            r = last.get(kind)
            age = (now - r["started_at"]).total_seconds() / 3600 if r else None
            ok = bool(r) and r["status"] in ("succeeded", "skipped", "partial") and age is not None and age <= max_hours
            checks.append({"name": f"{kind} fresh", "ok": ok,
                           "detail": f"last {r['status']} {age:.1f} h ago" if r else "never ran"})
        overall = "ok" if all(c["ok"] for c in checks) else "warn"
        if any(r["status"] in ("failed", "aborted") for r in last.values() if r["kind"] != "pipeline"):
            overall = "fail"
        points = None
        if self.settings.qdrant_url:
            try:
                from bag_corpus.infrastructure.vectors import QdrantIndex

                vectors = QdrantIndex(self.settings.qdrant_url, api_key=self.settings.qdrant_api_key,
                                      collection=self.settings.qdrant_collection)
                points = vectors.count()
            except Exception:  # noqa: BLE001
                points = None
        return {
            "generated_at": now.isoformat(),
            "status": overall,
            "checks": checks,
            "totals": queries.totals(conn),
            "qdrant_points": points,
            "by_language": queries.by_language(conn),
            "last_runs": {k: {x: r[x] for x in ("id", "status", "trigger", "started_at", "finished_at", "stats")}
                          for k, r in last.items()},
            "code_revision": self.settings.code_revision,
        }

    def write_status(self) -> None:
        path: Path | None = self.settings.status_file
        if not path:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.status(), default=str, indent=2), encoding="utf-8")
            tmp.replace(path)
        except Exception as exc:  # noqa: BLE001 - the status file must never fail a run
            structlog.get_logger().warning("status.write_failed", error=str(exc))
