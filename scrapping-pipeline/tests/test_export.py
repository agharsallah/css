"""export_markdown: a Markdown tree with YAML front matter, rebuilt incrementally from the corpus."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from bag_corpus.application.export import export_markdown, relative_path
from bag_corpus.domain.model import Language, SourceKind
from bag_corpus.domain.ports import StoredDocument

from fakes import InMemoryCorpus, make_ref, make_snapshot, run_step


@pytest.fixture
def out(tmp_path: Path) -> Path:
    return tmp_path / "export"


def save(corpus: InMemoryCorpus, *snapshots) -> int:  # noqa: ANN002
    run_id = corpus.start_run("pages", trigger="test", params={})
    for snapshot in snapshots:
        corpus.save_snapshot(snapshot, run_id=run_id)
    return run_id


def export(corpus, settings, out):  # noqa: ANN001, ANN202
    return run_step(corpus, settings, "export", lambda ctx: export_markdown(ctx, corpus, out_dir=out))


def read_front_matter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    head, body = text[4:].split("\n---\n", 1)
    return yaml.safe_load(head), body


def test_page_file_has_front_matter_with_identity_versioning_and_governance(corpus, settings, out) -> None:  # noqa: ANN001
    snapshot = make_snapshot("ld_10585", lang=Language.EN, slug="chikungunya", title="Chikungunya",
                             markdown="# Chikungunya\n\nBody.\n", published_at=datetime(2024, 9, 11, tzinfo=UTC),
                             documents=[make_ref("M1", title="Action plan")])
    run_id = save(corpus, snapshot)

    export(corpus, settings, out)

    fm, body = read_front_matter(out / "en" / "pages" / "chikungunya.md")
    assert fm["id"] == "page:ld_10585"
    assert fm["site"] == "bag.admin.ch"
    assert (fm["kind"], fm["lang"], fm["url"], fm["title"]) == (
        "page", "en", "https://www.bag.admin.ch/en/chikungunya", "Chikungunya")
    assert (fm["version"], fm["content_sha256"], fm["run_id"]) == (1, snapshot.fingerprint(), run_id)
    assert fm["translation_group"] == "G1"
    assert fm["translations"] == {"fr": "https://www.bag.admin.ch/fr/chikungunya-fr"}
    assert fm["published_at"] == "2024-09-11T00:00:00+00:00"
    assert fm["documents"][0]["title"] == "Action plan"
    assert fm["governance"] == {
        "publisher": "Federal Office of Public Health FOPH (BAG)",
        "terms_url": "https://www.admin.ch/gov/en/start/terms-and-conditions.html",
        "attribution": "Source: Federal Office of Public Health FOPH (BAG), https://www.bag.admin.ch",
        "collected_by": "bag-corpus 0.1.0",
    }
    assert "description" not in fm                       # empty values are left out
    assert body == "\n# Chikungunya\n\nBody.\n"


def test_press_release_path_is_dated(corpus, settings, out) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("bag_24833", source=SourceKind.PRESS_RELEASE,
                               published_at=datetime(2026, 12, 3, 14, 30, tzinfo=UTC)))

    export(corpus, settings, out)

    fm, _ = read_front_matter(out / "de" / "press-releases" / "2026" / "2026-12-03_bag_24833.md")
    assert (fm["id"], fm["kind"]) == ("press_release:bag_24833", "press_release")


def test_documents_are_exported_with_their_own_front_matter(corpus, settings, out) -> None:  # noqa: ANN001
    ref = make_ref("CkcF", filename="Bericht SIR.pdf", title="Bericht")
    save(corpus, make_snapshot("ld_1", documents=[ref]))
    corpus.save_document(StoredDocument(ref=ref, sha256="ab" * 32, size_bytes=1000, blob_path="documents/x.pdf",
                                        etag=None, last_modified=None, extraction_status="ok", extractor="fake",
                                        page_count=3, markdown="Extracted text.\n"), run_id=1)

    export(corpus, settings, out)

    fm, body = read_front_matter(out / "documents" / "de" / "CkcF_Bericht-SIR.md")
    assert (fm["id"], fm["kind"], fm["pages"], fm["sha256"]) == ("document:CkcF", "document", 3, "ab" * 32)
    assert fm["linked_from"] == ["https://www.bag.admin.ch/de/ld-1"]
    assert fm["governance"]["publisher"] == settings.publisher
    assert body == "\nExtracted text.\n"


def test_second_export_of_an_unchanged_corpus_writes_nothing(corpus, settings, out) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"), make_snapshot("ld_2"))
    first = export(corpus, settings, out)

    second = export(corpus, settings, out)

    assert (first.stats["written"], second.stats["written"], second.stats["unchanged"]) == (2, 0, 2)


def test_a_changed_page_is_rewritten(corpus, settings, out) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1", markdown="# T\n\nOld.\n"))
    export(corpus, settings, out)
    save(corpus, make_snapshot("ld_1", markdown="# T\n\nNew.\n"))

    result = export(corpus, settings, out)

    fm, body = read_front_matter(out / "de" / "pages" / "ld-1.md")
    assert (result.stats["written"], fm["version"], body) == (1, 2, "\n# T\n\nNew.\n")


def test_files_of_removed_pages_are_deleted(corpus, settings, out) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"), make_snapshot("ld_2"))
    export(corpus, settings, out)
    run_id = save(corpus, make_snapshot("ld_1"))
    corpus.mark_missing(SourceKind.PAGE, run_id=run_id, langs=[Language.DE], threshold=1)

    result = export(corpus, settings, out)

    assert result.stats["deleted"] == 1
    assert sorted(p.name for p in out.rglob("*.md")) == ["README.md", "ld-1.md"]


def test_manifest_lists_every_file_with_its_hash(corpus, settings, out) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"), make_snapshot("ld_2", lang=Language.FR))

    export(corpus, settings, out)

    lines = [json.loads(line) for line in (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(m["path"], m["id"], m["lang"], m["version"]) for m in lines] == [
        ("de/pages/ld-1.md", "page:ld_1", "de", 1), ("fr/pages/ld-2.md", "page:ld_2", "fr", 1)]
    assert lines[0]["sha256"] == hashlib.sha256((out / "de/pages/ld-1.md").read_bytes()).hexdigest()
    assert "| page | 1 | 1 | 2 |" in (out / "README.md").read_text(encoding="utf-8")


def test_two_pages_normalising_to_one_file_name_are_both_kept(corpus, settings, out) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1", slug="a/b"), make_snapshot("ld_2", slug="a__b"))

    result = export(corpus, settings, out)

    assert result.stats["files"] == 2
    assert sorted(p.name for p in (out / "de" / "pages").iterdir()) == ["a__b.md", "a__b_ld_2.md"]


@pytest.mark.parametrize(("row", "expected"), [
    ({"row_kind": "page", "source": "page", "lang": "it", "slug": "temi/salute"}, "it/pages/temi__salute.md"),
    ({"row_kind": "page", "source": "press_release", "lang": "fr", "external_id": "bag 1", "published_at": None},
     "fr/press-releases/undated/undated_bag-1.md"),
    ({"row_kind": "document", "media_id": "M/1", "filename": "Faktenblatt (DE).pdf", "lang": None},
     "documents/und/M-1_Faktenblatt-DE.md"),
])
def test_relative_path_is_safe_for_any_slug_or_file_name(row: dict, expected: str) -> None:
    assert relative_path(row).as_posix() == expected
