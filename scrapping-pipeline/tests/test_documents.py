"""harvest_documents: one download per upload, extraction status, skips and the time budget."""

from __future__ import annotations

from datetime import timedelta

import pytest

from bag_corpus.application.documents import harvest_documents
from bag_corpus.domain.model import DocumentRef, FetchOutcome
from bag_corpus.domain.ports import FetchDisallowed, SiteUnavailable

from fakes import FakeExtractor, FakeSite, InMemoryCorpus, make_ref, make_snapshot, run_step


@pytest.fixture
def site() -> FakeSite:
    return FakeSite()


def link(corpus: InMemoryCorpus, *refs: DocumentRef) -> None:
    """A live page that links exactly these documents."""
    run_id = corpus.start_run("pages", trigger="test", params={})
    corpus.save_snapshot(make_snapshot("ld_docs", documents=refs), run_id=run_id)


def harvest(corpus: InMemoryCorpus, site: FakeSite, settings, **kwargs):  # noqa: ANN001, ANN003, ANN202
    return run_step(corpus, settings, "documents",
                    lambda ctx: harvest_documents(ctx, site, corpus, FakeExtractor(), **kwargs))


def test_new_document_is_downloaded_extracted_and_stored(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("M1")
    link(corpus, ref)
    site.files[ref.download_url] = b"Chikungunya action plan."

    result = harvest(corpus, site, settings)

    assert result.status == "succeeded"
    assert (result.stats["stored"], result.stats["extraction_ok"], result.stats["bytes"]) == (1, 1, 24)
    [stored] = corpus.document_versions("M1")
    assert (stored.extraction_status, stored.markdown, stored.extractor) == ("ok", "Chikungunya action plan.", "fake")
    assert (settings.raw_dir / stored.blob_path).read_bytes() == b"Chikungunya action plan."
    assert corpus.pending_documents(mime_types=settings.mime_allowlist) == []


def test_mime_type_not_collected_is_skipped_without_a_request(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("IMG", mime_type="image/png")
    link(corpus, ref)

    result = harvest(corpus, site, settings)

    assert result.stats["skipped_mime"] == 1
    assert corpus.skip_reason(ref.asset_key) == "mime_not_collected"
    assert site.requests == []
    assert corpus.pending_documents(mime_types=settings.mime_allowlist) == []


def test_document_declared_too_large_is_skipped_without_a_request(corpus, site, settings) -> None:  # noqa: ANN001
    settings.max_document_bytes = 100
    ref = make_ref("BIG", size_bytes=101)
    link(corpus, ref)

    result = harvest(corpus, site, settings)

    assert result.stats["skipped_too_large"] == 1
    assert corpus.skip_reason(ref.asset_key) == "too_large"
    assert site.requests == []


def test_document_at_the_size_limit_is_stored(corpus, site, settings) -> None:  # noqa: ANN001
    settings.max_document_bytes = 100
    ref = make_ref("EXACT", size_bytes=100)
    link(corpus, ref)
    site.files[ref.download_url] = b"x" * 100

    assert harvest(corpus, site, settings).stats["stored"] == 1


def test_downloaded_bytes_over_the_limit_are_skipped_when_size_was_unknown(corpus, site, settings) -> None:  # noqa: ANN001
    settings.max_document_bytes = 100
    ref = make_ref("BIG", size_bytes=None)
    link(corpus, ref)
    site.files[ref.download_url] = b"x" * 101

    result = harvest(corpus, site, settings)

    assert result.stats["skipped_too_large"] == 1
    assert corpus.document_versions("BIG") == []


def test_robots_disallowed_document_is_skipped_for_good(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("M1")
    link(corpus, ref)
    site.files[ref.download_url] = FetchDisallowed("robots.txt disallows it")

    result = harvest(corpus, site, settings)

    assert (result.status, result.stats["skipped_disallowed"], result.stats["errors"]) == ("succeeded", 1, 0)
    assert corpus.skip_reason(ref.asset_key) == "disallowed"
    corpus.now += timedelta(days=30)
    assert corpus.pending_documents(mime_types=settings.mime_allowlist) == []


def test_same_bytes_under_a_new_asset_key_add_no_version(corpus, site, settings) -> None:  # noqa: ANN001
    v1, reupload = make_ref("M1", "2026/01/01/a.pdf"), make_ref("M1", "2026/02/02/b.pdf")
    site.files[v1.download_url] = b"identical bytes"
    link(corpus, v1)
    harvest(corpus, site, settings)
    link(corpus, reupload)

    result = harvest(corpus, site, settings)

    assert result.stats["stored"] == 1
    assert [d.ref.asset_key for d in corpus.document_versions("M1")] == ["2026/01/01/a.pdf"]
    assert corpus.pending_documents(mime_types=settings.mime_allowlist) == []


def test_new_bytes_under_a_new_asset_key_add_version_2(corpus, site, settings) -> None:  # noqa: ANN001
    v1, v2 = make_ref("M1", "2026/01/01/a.pdf", filename="a.pdf"), make_ref("M1", "2026/02/02/b.pdf", filename="b.pdf")
    site.files[v1.download_url] = b"first edition"
    site.files[v2.download_url] = b"second edition"
    link(corpus, v1)
    harvest(corpus, site, settings)
    link(corpus, v2)

    harvest(corpus, site, settings)

    assert [d.markdown for d in corpus.document_versions("M1")] == ["first edition", "second edition"]


@pytest.mark.parametrize(("content", "mime", "status"), [
    (b"BROKEN pdf", "application/pdf", "failed"),
    (b"   \n", "text/plain", "empty"),
    (b"a,b\n1,2\n", "text/csv", "unsupported"),
])
def test_extraction_outcome_is_recorded(corpus, site, settings, content: bytes, mime: str, status: str) -> None:  # noqa: ANN001
    ref = make_ref("M1", mime_type=mime)
    link(corpus, ref)
    site.files[ref.download_url] = content

    result = harvest(corpus, site, settings)

    assert result.stats[f"extraction_{status}"] == 1
    assert [d.extraction_status for d in corpus.document_versions("M1")] == [status]
    assert corpus.pending_documents(mime_types=settings.mime_allowlist) == []


def test_missing_file_is_skipped_for_good(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("M1")
    link(corpus, ref)
    site.files[ref.download_url] = FetchOutcome.NOT_FOUND

    result = harvest(corpus, site, settings)

    assert (result.status, result.stats["fetch_not_found"]) == ("succeeded", 1)
    assert corpus.skip_reason(ref.asset_key) == "not_found"


def test_server_error_fails_the_step_and_is_retried_after_a_pause(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("M1")
    link(corpus, ref)
    site.files[ref.download_url] = FetchOutcome.ERROR

    result = harvest(corpus, site, settings)

    assert (result.status, result.stats["errors"]) == ("failed", 1)
    assert corpus.pending_documents(mime_types=settings.mime_allowlist) == []
    corpus.now += timedelta(hours=21)
    assert [p.ref.asset_key for p in corpus.pending_documents(mime_types=settings.mime_allowlist)] == [ref.asset_key]


def test_one_failing_download_makes_the_step_partial(corpus, site, settings) -> None:  # noqa: ANN001
    good, bad = make_ref("A1"), make_ref("B1")
    link(corpus, good, bad)
    site.files[good.download_url] = b"fine"
    site.files[bad.download_url] = ConnectionError("reset by peer")

    result = harvest(corpus, site, settings)

    assert (result.status, result.stats["stored"], result.stats["errors"]) == ("partial", 1, 1)
    assert corpus.skip_reason(bad.asset_key) == "error"


def test_time_budget_defers_the_rest_to_the_next_run(corpus, site, settings) -> None:  # noqa: ANN001
    refs = [make_ref(f"M{i}") for i in range(4)]
    link(corpus, *refs)
    site.files.update({r.download_url: f"doc {r.media_id}".encode() for r in refs})
    ticks = iter(range(0, 1000, 10))                          # each look at the clock: 10 s later

    result = harvest(corpus, site, settings, time_budget_seconds=25, clock=lambda: next(ticks))

    assert (result.stats["stored"], result.stats["deferred"]) == (2, 2)
    assert result.note == "time budget reached: 2 documents left for the next run"
    assert len(corpus.pending_documents(mime_types=settings.mime_allowlist)) == 2


def test_limit_bounds_the_documents_considered(corpus, site, settings) -> None:  # noqa: ANN001
    refs = [make_ref(f"M{i}") for i in range(3)]
    link(corpus, *refs)
    site.files.update({r.download_url: b"x" for r in refs})

    assert harvest(corpus, site, settings, limit=2).stats["pending"] == 2


def test_site_unavailable_aborts_the_step(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("M1")
    link(corpus, ref)
    site.files[ref.download_url] = SiteUnavailable("circuit open")

    with pytest.raises(SiteUnavailable):
        harvest(corpus, site, settings)


def test_documents_no_page_links_any_more_are_tombstoned(corpus, site, settings) -> None:  # noqa: ANN001
    ref = make_ref("M1")
    link(corpus, ref)
    site.files[ref.download_url] = b"text"
    harvest(corpus, site, settings)
    link(corpus)

    result = harvest(corpus, site, settings)

    assert result.stats["tombstoned"] == 1
    assert [r for r in corpus.export_rows() if r["row_kind"] == "document"] == []
