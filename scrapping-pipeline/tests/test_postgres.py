"""PostgresCorpus behaviour only a real database shows: migrations, stored rows, retry timing, advisory locks
between sessions, full-text search per language and the export over real rows."""

from __future__ import annotations

import os
from importlib import resources

import pytest

from bag_corpus.application.export import export_markdown
from bag_corpus.domain.chunking import chunk_id, chunk_markdown
from bag_corpus.domain.model import Language, sha256_bytes
from bag_corpus.domain.ports import IndexItem, StoredDocument
from bag_corpus.infrastructure import postgres, queries

from fakes import make_context, make_ref, make_snapshot

pytestmark = pytest.mark.integration
PDF = {"application/pdf"}


def new_run(repo, kind: str = "pages") -> int:  # noqa: ANN001
    return repo.start_run(kind, trigger="test", params={})


def add_chunks(repo, owner: str, lang: str, markdown: str) -> None:  # noqa: ANN001
    item = IndexItem(owner_key=owner, owner_kind="page", version_id=1, lang=lang, title="T",
                     url=f"https://www.bag.admin.ch/{lang}/{owner}", markdown=markdown, payload={})
    chunks = chunk_markdown(markdown)
    repo.replace_chunks(item, chunks, [chunk_id(owner, c.ordinal) for c in chunks])


def owners(rows: list[dict]) -> list[str]:
    return sorted(r["owner_key"] for r in rows)


# ---------------------------------------------------------------- migrations
def test_migrate_applies_once_and_is_idempotent(pg_conn) -> None:  # noqa: ANN001
    pg_conn.execute("DROP SCHEMA corpus CASCADE")

    first = postgres.migrate(pg_conn)
    second = postgres.migrate(pg_conn)

    packaged = resources.files("bag_corpus.infrastructure.migrations").iterdir()
    assert first == sorted(p.name for p in packaged if p.name.endswith(".sql"))     # every file, in order
    assert second == []


# ---------------------------------------------------------------- stored rows
def test_a_version_stores_its_document_links_in_order(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    refs = [make_ref("B", "2026/b.pdf"), make_ref("A", "2026/a.pdf", lang=None)]
    saved = pg_corpus.save_snapshot(make_snapshot("ld_1", documents=refs), run_id=new_run(pg_corpus))

    rows = pg_conn.execute("""SELECT position, media_id, asset_key, lang FROM corpus.page_document
                              WHERE page_version_id = %s ORDER BY position""", (saved.version_id,)).fetchall()

    assert [(r["position"], r["media_id"], r["asset_key"], r["lang"]) for r in rows] == [
        (0, "B", "2026/b.pdf", "de"), (1, "A", "2026/a.pdf", None)]


def test_unchanged_snapshot_writes_no_version_row(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    pg_corpus.save_snapshot(make_snapshot("ld_1"), run_id=new_run(pg_corpus))
    pg_corpus.save_snapshot(make_snapshot("ld_1"), run_id=new_run(pg_corpus))

    assert pg_conn.execute("SELECT count(*) AS n FROM corpus.page_version").fetchone()["n"] == 1


def test_noindex_page_is_stored_but_flagged(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    pg_corpus.save_snapshot(make_snapshot("ld_1", robots="noindex"), run_id=new_run(pg_corpus))

    assert pg_conn.execute("SELECT indexable FROM corpus.page").fetchone()["indexable"] is False


# ---------------------------------------------------------------- document skip retry rules
def skip_and_age(pg_corpus, pg_conn, *, reason: str, attempts: int, hours: int):  # noqa: ANN001, ANN201
    ref = make_ref("A")
    pg_corpus.save_snapshot(make_snapshot("ld_1", documents=[ref]), run_id=new_run(pg_corpus))
    pg_corpus.record_skip(ref, reason=reason, detail="x")
    pg_conn.execute("UPDATE corpus.document_skip SET attempts = %s, "
                    "last_attempt_at = now() - make_interval(hours => %s)", (attempts, hours))
    return ref


def test_an_error_skip_is_retried_after_20_hours(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    ref = skip_and_age(pg_corpus, pg_conn, reason="error", attempts=1, hours=21)

    assert [p.ref.asset_key for p in pg_corpus.pending_documents(mime_types=PDF)] == [ref.asset_key]


def test_an_error_skip_is_not_retried_within_20_hours(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    skip_and_age(pg_corpus, pg_conn, reason="error", attempts=1, hours=19)

    assert pg_corpus.pending_documents(mime_types=PDF) == []


def test_an_error_skip_is_given_up_after_3_attempts(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    skip_and_age(pg_corpus, pg_conn, reason="error", attempts=3, hours=100)

    assert pg_corpus.pending_documents(mime_types=PDF) == []


def test_a_policy_skip_is_never_retried(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    skip_and_age(pg_corpus, pg_conn, reason="too_large", attempts=1, hours=1000)

    assert pg_corpus.pending_documents(mime_types=PDF) == []


def test_repeated_skips_count_attempts_and_a_later_save_clears_the_skip(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    ref = make_ref("A")
    pg_corpus.save_snapshot(make_snapshot("ld_1", documents=[ref]), run_id=new_run(pg_corpus))
    pg_corpus.record_skip(ref, reason="error", detail="first")
    pg_corpus.record_skip(ref, reason="error", detail="second")
    attempts = pg_conn.execute("SELECT attempts, detail FROM corpus.document_skip").fetchone()

    pg_corpus.save_document(StoredDocument(ref=ref, sha256=sha256_bytes(b"a"), size_bytes=1, blob_path="d/a",
                                           etag=None, last_modified=None, extraction_status="ok", extractor="t",
                                           page_count=1, markdown="a"), run_id=new_run(pg_corpus, "documents"))

    assert (attempts["attempts"], attempts["detail"]) == (2, "second")
    assert pg_conn.execute("SELECT count(*) AS n FROM corpus.document_skip").fetchone()["n"] == 0


# ---------------------------------------------------------------- locks
def test_an_advisory_lock_is_exclusive_between_sessions(pg_corpus) -> None:  # noqa: ANN001
    other = postgres.PostgresCorpus(postgres.connect(os.environ["BAGCORPUS_TEST_DATABASE_URL"]))
    try:
        assert pg_corpus.try_lock("pages") is True
        assert other.try_lock("pages") is False
        assert other.try_lock("export") is True
        pg_corpus.unlock("pages")
        assert other.try_lock("pages") is True
    finally:
        other.conn.close()


# ---------------------------------------------------------------- audit log
def test_fetch_records_are_written_on_flush(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    run_id = new_run(pg_corpus)
    pg_corpus.log_fetch({"run_id": run_id, "url": "https://www.bag.admin.ch/robots.txt", "purpose": "robots",
                         "status": 200, "outcome": "ok", "bytes": 10, "elapsed_ms": 5, "attempt": 1, "error": None})

    pg_corpus.finish_run(run_id, status="succeeded", stats={})

    assert queries.request_rate(pg_conn, run_id)["requests"] == 1


# ---------------------------------------------------------------- search
def test_german_full_text_search_matches_inflected_forms(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    add_chunks(pg_corpus, "page:de1", "de", "Die Krankenversicherungen erhöhen die Prämien.")
    add_chunks(pg_corpus, "page:de2", "de", "Impfungen gegen Masern.")

    rows = queries.search(pg_conn, "Krankenversicherung", lang=None, exact=False)

    assert owners(rows) == ["page:de1"]
    assert "«Krankenversicherungen»" in rows[0]["text"]


def test_french_full_text_search_matches_plural_and_singular(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    add_chunks(pg_corpus, "page:fr1", "fr", "Les vaccinations recommandées pour les voyageurs.")
    add_chunks(pg_corpus, "page:fr2", "fr", "La radioprotection en médecine.")

    assert owners(queries.search(pg_conn, "vaccination", lang="fr", exact=False)) == ["page:fr1"]


def test_search_can_be_restricted_to_a_language(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    add_chunks(pg_corpus, "page:de1", "de", "Chikungunya Fieber.")
    add_chunks(pg_corpus, "page:en1", "en", "Chikungunya fever.")

    assert owners(queries.search(pg_conn, "chikungunya", lang="en", exact=False)) == ["page:en1"]


def test_exact_search_is_a_case_insensitive_substring(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    add_chunks(pg_corpus, "page:a", "de", "Gemäss Art. 34 HFG gilt Folgendes.")
    add_chunks(pg_corpus, "page:b", "de", "Gemäss Art. 3 KVG gilt anderes.")

    assert owners(queries.search(pg_conn, "art. 34 hfg", lang=None, exact=True)) == ["page:a"]


def test_exact_search_treats_like_wildcards_literally(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    add_chunks(pg_corpus, "page:a", "de", "Die Kasse übernimmt 50% der Kosten.")
    add_chunks(pg_corpus, "page:b", "de", "Befragt wurden 500 Personen.")

    assert owners(queries.search(pg_conn, "50%", lang=None, exact=True)) == ["page:a"]



def test_search_hits_returns_every_match_and_passages_load_the_text_separately(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    for i in range(40):
        add_chunks(pg_corpus, f"page:p{i}", "de", f"Die Krankenversicherung, Fall {i}, und weitere Angaben dazu.")

    hits = queries.search_hits(pg_conn, "Krankenversicherung", lang=None, exact=False)
    shown = queries.passages(pg_conn, "Krankenversicherung", hits[:2], exact=False)
    full = queries.passages(pg_conn, "Krankenversicherung", hits[:2], exact=False, full=True)

    assert len(hits) == 40 and "text" not in hits[0]
    assert "«Krankenversicherung»" in shown[hits[0]["id"]]
    assert full[hits[0]["id"]].startswith("Die Krankenversicherung, Fall ")


# ---------------------------------------------------------------- export over real rows
def test_export_markdown_over_postgres_rows(pg_corpus, settings, tmp_path) -> None:  # noqa: ANN001
    ref = make_ref("CkcF", filename="Bericht.pdf")
    pg_corpus.save_snapshot(make_snapshot("ld_1", slug="humanforschung", lang=Language.DE, documents=[ref]),
                            run_id=new_run(pg_corpus))
    document = StoredDocument(ref=ref, sha256=sha256_bytes(b"pdf"), size_bytes=3, blob_path="d/x", etag=None,
                              last_modified=None, extraction_status="ok", extractor="t", page_count=2,
                              markdown="Bericht text.")
    pg_corpus.save_document(document, run_id=new_run(pg_corpus, "documents"))
    ctx = make_context(settings, new_run(pg_corpus, "export"))

    first = export_markdown(ctx, pg_corpus, out_dir=tmp_path / "export")
    second = export_markdown(ctx, pg_corpus, out_dir=tmp_path / "export")

    assert sorted(p.relative_to(tmp_path / "export").as_posix() for p in (tmp_path / "export").rglob("*.md")) == [
        "README.md", "de/pages/humanforschung.md", "documents/de/CkcF_Bericht.md"]
    assert (first.stats["written"], second.stats["written"], second.stats["unchanged"]) == (2, 0, 2)


# ---------------------------------------------------------------- dashboard downloads
def test_export_items_selects_whole_pages_and_documents_by_topic(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    ref = make_ref("CkcF", filename="Bericht.pdf")
    run = new_run(pg_corpus)
    pg_corpus.save_snapshot(make_snapshot("ld_1", title="Prämien", markdown="# Prämien\n\nDie Krankenversicherungen.",
                                          documents=[ref]), run_id=run)
    pg_corpus.save_snapshot(make_snapshot("ld_2", title="Masern", markdown="# Masern\n\nImpfung."), run_id=run)
    pg_corpus.save_snapshot(make_snapshot("ld_3", lang=Language.FR, title="Primes",
                                          markdown="# Primes\n\nL'assurance maladie."), run_id=run)
    pg_corpus.save_document(StoredDocument(ref=ref, sha256=sha256_bytes(b"pdf"), size_bytes=3, blob_path="d/x",
                                           etag=None, last_modified=None, extraction_status="ok", extractor="t",
                                           page_count=1, markdown="Bericht zur Krankenversicherung."),
                            run_id=new_run(pg_corpus, "documents"))

    keyword = queries.export_items(pg_conn, q="Krankenversicherung", match="keyword")
    with_semantic = queries.export_items(pg_conn, q="Krankenversicherung", owner_keys=["page:ld_3"])

    assert owners(keyword) == ["document:CkcF", "page:ld_1"]
    assert keyword[0]["markdown"] and keyword[0]["rank"] > 0
    assert owners(with_semantic) == ["document:CkcF", "page:ld_1", "page:ld_3"]
    assert queries.export_items(pg_conn, q="Krankenversicherung", kind="page", count_only=True) == 1
    assert owners(queries.export_items(pg_conn, q="prim", match="title", kind="page")) == ["page:ld_3"]
    assert len(queries.export_items(pg_conn, kind="page", lang="de")) == 2


# ---------------------------------------------------------------- query API (views and SQL functions)
def css_snapshot(path: str, lang: Language, markdown: str):  # noqa: ANN201
    from bag_corpus.domain.model import PageKey, SourceKind

    snap = make_snapshot(path, lang=lang, markdown=markdown, title=path.rsplit("/", 1)[-1])
    snap.key = PageKey(SourceKind.CSS_PAGE, f"{lang.value}/{path}")
    return snap


def seed_both_sites(pg_corpus) -> None:  # noqa: ANN001
    run = new_run(pg_corpus)
    pg_corpus.save_snapshot(make_snapshot("ld_1", lang=Language.DE, title="Krankenversicherung",
                                          markdown="# KVG\n\nDie Franchisen der Krankenversicherung."), run_id=run)
    pg_corpus.save_snapshot(css_snapshot("privatkunden/franchise", Language.DE,
                                         "# Franchise\n\nSie können Ihre Franchise ändern. Tel. 058 277 77 77."),
                            run_id=run)
    pg_corpus.save_snapshot(css_snapshot("clients-prives/franchise", Language.FR,
                                         "# Franchise\n\nVous pouvez modifier vos franchises."), run_id=run)
    pg_corpus.save_snapshot(make_snapshot("ld_2", lang=Language.DE, robots="noindex",
                                          markdown="# Hidden\n\nFranchise hidden."), run_id=run)


def test_content_view_lists_live_pages_of_both_sites(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    seed_both_sites(pg_corpus)

    rows = pg_conn.execute("SELECT id, site, kind, lang FROM corpus.content ORDER BY id").fetchall()

    assert [(r["site"], r["kind"], r["lang"]) for r in rows] == [
        ("css.ch", "css_page", "de"), ("css.ch", "css_page", "fr"),
        ("bag.admin.ch", "page", "de"), ("bag.admin.ch", "page", "de")]


def test_search_content_stems_per_language_filters_by_site_and_skips_noindex(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    seed_both_sites(pg_corpus)

    every = pg_conn.execute("SELECT id, snippet FROM corpus.search_content('Franchise')").fetchall()
    css_fr = pg_conn.execute("SELECT id FROM corpus.search_content('franchise', lang => 'fr', site => 'css.ch')"
                             ).fetchall()

    assert sorted(r["id"] for r in every) == ["css_page:de/privatkunden/franchise",
                                               "css_page:fr/clients-prives/franchise", "page:ld_1"]
    assert any("«" in r["snippet"] for r in every)
    assert [r["id"] for r in css_fr] == ["css_page:fr/clients-prives/franchise"]


def test_find_exact_matches_a_literal_substring_with_wildcards_escaped(pg_corpus, pg_conn) -> None:  # noqa: ANN001
    seed_both_sites(pg_corpus)

    phone = pg_conn.execute("SELECT id, snippet FROM corpus.find_exact('058 277 77 77')").fetchall()
    wildcard = pg_conn.execute("SELECT id FROM corpus.find_exact('Fran_hise')").fetchall()

    assert [r["id"] for r in phone] == ["css_page:de/privatkunden/franchise"]
    assert "058 277 77 77" in phone[0]["snippet"]
    assert wildcard == []
