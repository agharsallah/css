"""Repository semantics, run against InMemoryCorpus and PostgresCorpus alike.

The in-memory fake drives every use-case test; these scenarios keep it honest: if the fake and Postgres disagree,
one of the 'postgres' cases fails (run them with BAGCORPUS_TEST_DATABASE_URL set, ``-m integration``).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from bag_corpus.domain.chunking import chunk_id, chunk_markdown
from bag_corpus.domain.model import ChangeKind, Language, PageKey, SourceKind, sha256_bytes
from bag_corpus.domain.ports import StoredDocument

from fakes import InMemoryCorpus, make_ref, make_snapshot

PDF = {"application/pdf"}


@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.integration)])
def repo(request):  # noqa: ANN001, ANN201
    if request.param == "memory":
        return InMemoryCorpus()
    return request.getfixturevalue("pg_corpus")


def new_run(repo, kind: str = "pages") -> int:  # noqa: ANN001
    return repo.start_run(kind, trigger="test", params={})


def stored(ref, content: bytes, *, markdown: str = "Extracted text.", status: str = "ok") -> StoredDocument:  # noqa: ANN001
    return StoredDocument(ref=ref, sha256=sha256_bytes(content), size_bytes=len(content), blob_path="documents/x",
                          etag=None, last_modified=None, extraction_status=status, extractor="fake", page_count=1,
                          markdown=markdown)


def live_ids(repo) -> list[str]:  # noqa: ANN001
    return [r["external_id"] for r in repo.export_rows() if r["row_kind"] == "page"]


# ---------------------------------------------------------------- pages
def test_versions_are_numbered_and_only_added_on_change(repo) -> None:  # noqa: ANN001
    r1, r2, r3 = new_run(repo), new_run(repo), new_run(repo)

    first = repo.save_snapshot(make_snapshot("ld_1", markdown="# T\n\nA.\n"), run_id=r1)
    same = repo.save_snapshot(make_snapshot("ld_1", markdown="# T\n\nA.  \n\n"), run_id=r2)
    changed = repo.save_snapshot(make_snapshot("ld_1", markdown="# T\n\nB.\n"), run_id=r3)

    assert [(x.change, x.version_no) for x in (first, same, changed)] == [
        (ChangeKind.NEW, 1), (ChangeKind.UNCHANGED, 1), (ChangeKind.CHANGED, 2)]
    assert same.version_id == first.version_id and changed.version_id != first.version_id
    assert first.page_id == same.page_id == changed.page_id


def test_raw_payload_is_stored_only_for_a_new_version(repo) -> None:  # noqa: ANN001
    calls: list[int] = []

    def store_raw() -> tuple[str, str]:
        calls.append(1)
        return "pages/ab/abc.json.gz", "abc"

    repo.save_snapshot(make_snapshot("ld_1"), run_id=new_run(repo), store_raw=store_raw)
    repo.save_snapshot(make_snapshot("ld_1"), run_id=new_run(repo), store_raw=store_raw)

    assert len(calls) == 1


def test_page_missing_for_threshold_sweeps_is_tombstoned_and_resurrected_when_seen(repo) -> None:  # noqa: ANN001
    r1 = new_run(repo)
    repo.save_snapshot(make_snapshot("ld_1"), run_id=r1)
    repo.save_snapshot(make_snapshot("ld_2"), run_id=r1)
    repo.save_snapshot(make_snapshot("ld_fr", lang=Language.FR), run_id=r1)

    r2 = new_run(repo)
    repo.save_snapshot(make_snapshot("ld_1"), run_id=r2)
    after_one_miss = repo.mark_missing(SourceKind.PAGE, run_id=r2, langs=[Language.DE], threshold=2)
    r3 = new_run(repo)
    repo.save_snapshot(make_snapshot("ld_1"), run_id=r3)
    after_two_misses = repo.mark_missing(SourceKind.PAGE, run_id=r3, langs=[Language.DE], threshold=2)

    assert after_one_miss == []
    assert after_two_misses == [PageKey(SourceKind.PAGE, "ld_2")]
    assert sorted(live_ids(repo)) == ["ld_1", "ld_fr"]           # other languages are not judged

    repo.save_snapshot(make_snapshot("ld_2"), run_id=new_run(repo))
    assert sorted(live_ids(repo)) == ["ld_1", "ld_2", "ld_fr"]


def test_touch_keeps_a_press_release_alive_without_a_new_version(repo) -> None:  # noqa: ANN001
    when = datetime(2026, 12, 3, 14, 30, tzinfo=UTC)
    key = PageKey(SourceKind.PRESS_RELEASE, "bag_1")
    repo.save_snapshot(make_snapshot("bag_1", source=SourceKind.PRESS_RELEASE, source_updated_at=when),
                       run_id=new_run(repo))

    r2 = new_run(repo)
    repo.touch(key, run_id=r2)
    removed = repo.mark_missing(SourceKind.PRESS_RELEASE, run_id=r2, langs=[Language.DE], threshold=1)

    assert removed == []
    assert repo.current_source_updated_at(key) == when
    assert repo.current_source_updated_at(PageKey(SourceKind.PRESS_RELEASE, "unknown")) is None


# ---------------------------------------------------------------- documents
def test_pending_documents_are_linked_asset_keys_not_stored_yet(repo) -> None:  # noqa: ANN001
    a, b = make_ref("A", "2026/a1.pdf"), make_ref("B", "2026/b1.pdf")
    repo.save_snapshot(make_snapshot("ld_1", documents=[a, b]), run_id=new_run(repo))

    before = repo.pending_documents(mime_types=PDF)
    repo.save_document(stored(a, b"A bytes"), run_id=new_run(repo, "documents"))
    after = repo.pending_documents(mime_types=PDF)

    assert [(p.ref.asset_key, p.previous_sha256) for p in before] == [("2026/a1.pdf", None), ("2026/b1.pdf", None)]
    assert [p.ref.asset_key for p in after] == ["2026/b1.pdf"]


def test_new_upload_is_pending_with_the_previous_hash_and_same_bytes_map_without_a_version(repo) -> None:  # noqa: ANN001
    v1, v2 = make_ref("A", "2026/a1.pdf"), make_ref("A", "2026/a2.pdf")
    repo.save_snapshot(make_snapshot("ld_1", documents=[v1]), run_id=new_run(repo))
    first_id = repo.save_document(stored(v1, b"same"), run_id=new_run(repo, "documents"))
    repo.save_snapshot(make_snapshot("ld_1", documents=[v2]), run_id=new_run(repo))

    [pending] = repo.pending_documents(mime_types=PDF)
    mapped_id = repo.save_document(stored(v2, b"same"), run_id=new_run(repo, "documents"))

    assert (pending.ref.asset_key, pending.previous_sha256) == ("2026/a2.pdf", sha256_bytes(b"same"))
    assert mapped_id == first_id
    assert repo.pending_documents(mime_types=PDF) == []
    [doc] = [r for r in repo.export_rows() if r["row_kind"] == "document"]
    assert (doc["version_no"], doc["asset_key"]) == (1, "2026/a1.pdf")


def test_new_bytes_make_document_version_2(repo) -> None:  # noqa: ANN001
    v1, v2 = make_ref("A", "2026/a1.pdf"), make_ref("A", "2026/a2.pdf")
    repo.save_snapshot(make_snapshot("ld_1", documents=[v1]), run_id=new_run(repo))
    repo.save_document(stored(v1, b"old"), run_id=new_run(repo, "documents"))
    repo.save_snapshot(make_snapshot("ld_1", documents=[v2]), run_id=new_run(repo))

    repo.save_document(stored(v2, b"new", markdown="New text."), run_id=new_run(repo, "documents"))

    [doc] = [r for r in repo.export_rows() if r["row_kind"] == "document"]
    assert (doc["version_no"], doc["asset_key"], doc["markdown"]) == (2, "2026/a2.pdf", "New text.")


@pytest.mark.parametrize("reason", ["not_found", "too_large", "mime_not_collected", "disallowed", "error"])
def test_a_skipped_asset_is_not_pending_right_after(repo, reason: str) -> None:  # noqa: ANN001
    ref = make_ref("A")
    repo.save_snapshot(make_snapshot("ld_1", documents=[ref]), run_id=new_run(repo))

    repo.record_skip(ref, reason=reason, detail="x")

    assert repo.pending_documents(mime_types=PDF) == []


def test_documents_of_live_pages_stay_and_unlinked_ones_are_tombstoned(repo) -> None:  # noqa: ANN001
    a, b = make_ref("A"), make_ref("B")
    repo.save_snapshot(make_snapshot("ld_1", documents=[a, b]), run_id=new_run(repo))
    repo.save_document(stored(a, b"a"), run_id=new_run(repo, "documents"))
    repo.save_document(stored(b, b"b"), run_id=new_run(repo, "documents"))
    repo.save_snapshot(make_snapshot("ld_1", documents=[a]), run_id=new_run(repo))

    gone = repo.refresh_document_liveness()

    assert gone == 1
    assert [r["media_id"] for r in repo.export_rows() if r["row_kind"] == "document"] == ["A"]


# ---------------------------------------------------------------- index bookkeeping
def index_all(repo, model: str = "m1") -> int:  # noqa: ANN001
    items = repo.items_to_index(model=model)
    for item in items:
        chunks = chunk_markdown(item.markdown)
        repo.replace_chunks(item, chunks, [chunk_id(item.owner_key, c.ordinal) for c in chunks])
        repo.mark_indexed(item, model=model, chunk_count=len(chunks))
    return len(items)


def test_indexed_items_are_not_returned_again_until_version_or_model_changes(repo) -> None:  # noqa: ANN001
    ref = make_ref("A")
    repo.save_snapshot(make_snapshot("ld_1", documents=[ref]), run_id=new_run(repo))
    repo.save_snapshot(make_snapshot("bag_1", source=SourceKind.PRESS_RELEASE), run_id=new_run(repo))
    repo.save_snapshot(make_snapshot("ld_hidden", robots="noindex"), run_id=new_run(repo))
    repo.save_document(stored(ref, b"a"), run_id=new_run(repo, "documents"))

    first = repo.items_to_index(model="m1")
    index_all(repo)

    assert [(i.owner_key, i.owner_kind) for i in first] == [
        ("press_release:bag_1", "press_release"), ("page:ld_1", "page"), ("document:A", "document")]
    assert repo.items_to_index(model="m1") == []
    assert len(repo.items_to_index(model="m2")) == 3
    repo.save_snapshot(make_snapshot("ld_1", documents=[ref], markdown="# T\n\nEdited.\n"), run_id=new_run(repo))
    assert [i.owner_key for i in repo.items_to_index(model="m1")] == ["page:ld_1"]


def test_owners_of_tombstoned_pages_are_to_unindex(repo) -> None:  # noqa: ANN001
    r1 = new_run(repo)
    repo.save_snapshot(make_snapshot("ld_1"), run_id=r1)
    repo.save_snapshot(make_snapshot("ld_2"), run_id=r1)
    index_all(repo)
    r2 = new_run(repo)
    repo.save_snapshot(make_snapshot("ld_1"), run_id=r2)
    repo.mark_missing(SourceKind.PAGE, run_id=r2, langs=[Language.DE], threshold=1)

    owners = repo.owners_to_unindex()
    repo.forget_owner("page:ld_2")

    assert owners == ["page:ld_2"]
    assert repo.owners_to_unindex() == []


def test_a_page_turned_noindex_is_to_unindex(repo) -> None:  # noqa: ANN001
    repo.save_snapshot(make_snapshot("ld_1"), run_id=new_run(repo))
    index_all(repo)

    repo.save_snapshot(make_snapshot("ld_1", robots="noindex"), run_id=new_run(repo))

    assert repo.owners_to_unindex() == ["page:ld_1"]


# ---------------------------------------------------------------- runs
def test_last_run_is_the_most_recent_with_a_matching_status(repo) -> None:  # noqa: ANN001
    old = new_run(repo, "press_releases")
    repo.finish_run(old, status="succeeded", stats={"listed": 1})
    newer = new_run(repo, "press_releases")
    repo.finish_run(newer, status="partial", stats={})
    new_run(repo, "press_releases")                       # still running: never "last"

    assert repo.last_run("press_releases")["id"] == old
    assert repo.last_run("press_releases", statuses=("succeeded", "partial"))["id"] == newer
    assert repo.last_run("pages") is None


# ---------------------------------------------------------------- export rows
def test_export_rows_are_current_pages_then_extracted_documents(repo) -> None:  # noqa: ANN001
    ok_ref, failed_ref = make_ref("A"), make_ref("B")
    repo.save_snapshot(make_snapshot("ld_2", slug="zeta", documents=[ok_ref, failed_ref]), run_id=new_run(repo))
    repo.save_snapshot(make_snapshot("ld_1", slug="alpha", markdown="# A\n\nv1\n"), run_id=new_run(repo))
    repo.save_snapshot(make_snapshot("ld_1", slug="alpha", markdown="# A\n\nv2\n"), run_id=new_run(repo))
    repo.save_document(stored(ok_ref, b"a"), run_id=new_run(repo, "documents"))
    repo.save_document(stored(failed_ref, b"b", status="failed", markdown=""), run_id=new_run(repo, "documents"))

    rows = list(repo.export_rows())

    assert [(r["row_kind"], r.get("slug") or r.get("media_id"), r["version_no"]) for r in rows] == [
        ("page", "alpha", 2), ("page", "zeta", 1), ("document", "A", 1)]
    page = rows[1]
    assert page["documents"] == [
        {"media_id": "A", "title": "A document", "url": ok_ref.public_url, "filename": "A.pdf"},
        {"media_id": "B", "title": "A document", "url": failed_ref.public_url, "filename": "B.pdf"}]
    assert page["translations"] == [{"lang": "fr", "url": "https://www.bag.admin.ch/fr/zeta-fr"}]
    assert rows[2]["linked_from"] == ["https://www.bag.admin.ch/de/zeta"]


def test_runs_left_running_by_a_dead_process_are_closed_with_their_parent(repo) -> None:  # noqa: ANN001
    dead_parent = repo.start_run("pipeline", trigger="test", params={})
    repo.start_run("pages", trigger="test", params={}, parent=dead_parent)
    other_kind = repo.start_run("index", trigger="test", params={})

    assert repo.close_interrupted("pages") == 1
    assert repo.close_interrupted("pages") == 0

    assert repo.last_run("pages", statuses=("aborted",)) is not None
    assert repo.last_run("pipeline", statuses=("aborted",))["id"] == dead_parent
    assert repo.last_run("index", statuses=("running",))["id"] == other_kind
