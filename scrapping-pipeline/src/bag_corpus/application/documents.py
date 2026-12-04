"""Use case: download the files live pages link to, once per upload, and extract their text.

Downloads are sequential and rate-limited (politeness); text extraction is CPU-bound, so it runs in a pool of
worker processes while the next file downloads. A time budget bounds each run: what is left stays pending and
the next run continues, so a large backlog drains over a few nights without any run overrunning.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Executor, Future, ProcessPoolExecutor, wait
from contextlib import nullcontext
from dataclasses import dataclass

from bag_corpus.application.context import Context, StepResult
from bag_corpus.domain.model import FetchOutcome
from bag_corpus.domain.ports import (
    DocumentRepository,
    FetchDisallowed,
    PendingDocument,
    SiteGateway,
    SiteUnavailable,
    StoredDocument,
    TextExtractor,
)

_EXTENSIONS = {"application/pdf": "pdf", "text/plain": "txt", "text/csv": "csv", "application/msword": "doc",
               "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx"}


@dataclass
class _Downloaded:
    item: PendingDocument
    sha: str
    size: int
    blob_path: str
    etag: str | None
    last_modified: str | None


class InlineExecutor(Executor):
    """Runs the extraction in this process (workers=0: tests, debugging)."""

    def submit(self, fn, /, *args, **kwargs):  # noqa: ANN001, ANN201
        future: Future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as exc:  # noqa: BLE001 - delivered through the future, like a real pool
            future.set_exception(exc)
        return future


def harvest_documents(
    ctx: Context, site: SiteGateway, repo: DocumentRepository, extractor: TextExtractor, *,
    limit: int | None = None, workers: int = 0, time_budget_seconds: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> StepResult:
    """Only asset keys never stored before are fetched: the site gives each upload a new key, so an unchanged
    document costs no request. Identical bytes under a new key map to the existing version."""
    log = ctx.log.bind(step="documents")
    s = ctx.settings
    result = StepResult(status="succeeded")
    pending = repo.pending_documents(mime_types=s.mime_allowlist, limit=limit)
    result.stats["pending"] = len(pending)
    deadline = clock() + time_budget_seconds if time_budget_seconds else None
    attempted = 0
    inflight: dict[Future, _Downloaded] = {}

    def save(d: _Downloaded, markdown: str, pages: int | None, status: str) -> None:
        repo.save_document(StoredDocument(
            ref=d.item.ref, sha256=d.sha, size_bytes=d.size, blob_path=d.blob_path, etag=d.etag,
            last_modified=d.last_modified, extraction_status=status, extractor=getattr(extractor, "name", None),
            page_count=pages, markdown=markdown), run_id=ctx.run_id)
        result.stats["stored"] += 1
        result.stats[f"extraction_{status}"] += 1
        result.stats["pages_extracted"] += pages or 0

    def collect(futures: Iterable[Future]) -> None:
        for fut in futures:
            d = inflight.pop(fut)
            try:
                markdown, pages = fut.result()
                save(d, markdown, pages, "ok" if markdown.strip() else "empty")
            except Exception as exc:  # noqa: BLE001 - a broken file is recorded, not fatal
                log.warning("document.extract_failed", media_id=d.item.ref.media_id, error=str(exc)[:300])
                save(d, "", None, "failed")

    pool = ProcessPoolExecutor(max_workers=workers) if workers > 0 else nullcontext(InlineExecutor())
    with pool as executor:
        for n, item in enumerate(pending, 1):
            if deadline and clock() > deadline:
                result.stats["deferred"] = len(pending) - n + 1
                result.note = f"time budget reached: {result.stats['deferred']} documents left for the next run"
                log.info("documents.budget_reached", deferred=result.stats["deferred"])
                break
            ref = item.ref
            if ref.mime_type not in s.mime_allowlist:
                repo.record_skip(ref, reason="mime_not_collected", detail=ref.mime_type)
                result.stats["skipped_mime"] += 1
                continue
            if ref.size_bytes and ref.size_bytes > s.max_document_bytes:
                repo.record_skip(ref, reason="too_large", detail=f"{ref.size_bytes} bytes")
                result.stats["skipped_too_large"] += 1
                continue
            attempted += 1
            try:
                fetched = site.fetch_file(ref, etag=None, last_modified=None)
            except SiteUnavailable:
                raise
            except FetchDisallowed as exc:       # policy, not failure: never retried
                repo.record_skip(ref, reason="disallowed", detail=str(exc))
                result.stats["skipped_disallowed"] += 1
                continue
            except Exception as exc:  # noqa: BLE001
                repo.record_skip(ref, reason="error", detail=str(exc))
                result.error(ref.download_url, exc)
                continue
            if fetched.outcome is not FetchOutcome.OK or fetched.content is None:
                reason = "not_found" if fetched.outcome is FetchOutcome.NOT_FOUND else "error"
                repo.record_skip(ref, reason=reason, detail=fetched.outcome.value)
                result.stats[f"fetch_{fetched.outcome.value}"] += 1
                if reason == "error":
                    result.stats["errors"] += 1
                continue
            data = fetched.content
            if len(data) > s.max_document_bytes:
                repo.record_skip(ref, reason="too_large", detail=f"{len(data)} bytes")
                result.stats["skipped_too_large"] += 1
                continue
            blob_path, sha = ctx.blobs.put(data, kind="documents",
                                           extension=_EXTENSIONS.get(ref.mime_type, "bin"), compress=False)
            result.stats["bytes"] += len(data)
            d = _Downloaded(item, sha, len(data), blob_path, fetched.etag, fetched.last_modified)
            if sha == item.previous_sha256:
                save(d, "", None, "ok")              # same bytes: the repository maps the key, no new version
            elif not extractor.supports(ref.mime_type):
                save(d, "", None, "unsupported")
            else:
                inflight[executor.submit(extractor.extract, data, ref.mime_type)] = d
            collect([f for f in inflight if f.done()])
            if len(inflight) >= max(1, workers) * 2:     # bound memory: wait for a worker before downloading more
                finished, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                collect(finished)
            ctx.progress(n, len(pending), phase="documents", **result.stats)
            if n % 50 == 0:
                log.info("documents.progress", done=n, total=len(pending), stored=result.stats["stored"])
        if inflight:
            collect(wait(list(inflight)).done)
    result.stats["tombstoned"] = repo.refresh_document_liveness()
    result.status = result.final_status(attempted=attempted) if attempted else "succeeded"
    return result
