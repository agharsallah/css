"""Dashboard downloads: what a spreadsheet, a loader and a person unzipping the file each get."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import UTC, datetime

from bag_corpus.interfaces.web import exports

PAGE = {"row_kind": "page", "owner_key": "page:ld_1", "source": "page", "external_id": "ld_1", "lang": "de",
        "slug": "krankenversicherung/praemien", "url": "https://www.bag.admin.ch/de/krankenversicherung",
        "title": "Prämien", "markdown": "# Prämien\n\nDie Krankenversicherung …\n", "version_no": 2,
        "fingerprint": "abc", "fetched_at": datetime(2026, 12, 1, tzinfo=UTC), "rank": 0.25}
DOCUMENT = {"row_kind": "document", "owner_key": "document:CkcF", "media_id": "CkcF", "lang": "fr",
            "filename": "Rapport assurance.pdf", "title": "", "public_url": "https://www.bag.admin.ch/dam/x.pdf",
            "url": "https://www.bag.admin.ch/dam/x.pdf", "mime_type": "application/pdf", "size_bytes": 3,
            "version_no": 1, "asset_key": "k", "sha256": "s", "markdown": "Texte.", "rank": 0}


def test_items_zip_has_the_markdown_export_layout_a_manifest_and_a_readme(settings) -> None:  # noqa: ANN001
    body = exports.items_zip([PAGE, DOCUMENT], settings, query={"query": "Versicherung", "mode": "keyword"})

    z = zipfile.ZipFile(io.BytesIO(body))
    assert sorted(z.namelist()) == ["README.md", "de/pages/krankenversicherung__praemien.md",
                                    "documents/fr/CkcF_Rapport-assurance.md", "manifest.jsonl"]
    page = z.read("de/pages/krankenversicherung__praemien.md").decode()
    assert page.startswith("---\nid: page:ld_1\n") and page.endswith("Die Krankenversicherung …\n")
    manifest = [json.loads(line) for line in z.read("manifest.jsonl").decode().splitlines()]
    assert [(m["id"], m["score"]) for m in manifest] == [("page:ld_1", 0.25), ("document:CkcF", None)]
    assert "`Versicherung`" in z.read("README.md").decode()


def test_items_jsonl_carries_metadata_and_full_text_one_object_per_line(settings) -> None:  # noqa: ANN001
    lines = exports.items_jsonl([PAGE, DOCUMENT], settings).decode().splitlines()

    first = json.loads(lines[0])
    assert (len(lines), first["id"], first["markdown"]) == (2, "page:ld_1", "# Prämien\n\nDie Krankenversicherung …")
    assert "governance" not in first


def test_csv_cells_cannot_become_spreadsheet_formulas() -> None:
    rows = [{"owner_key": "page:x", "source": "page", "title": "=HYPERLINK(\"evil\")", "markdown": "a b c"}]

    text = exports.items_csv(rows).decode()

    assert text.startswith("﻿")
    parsed = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    assert (parsed[0]["title"], parsed[0]["words"]) == ("'=HYPERLINK(\"evil\")", "3")


def test_results_drop_the_highlight_markers_and_say_who_found_each_passage() -> None:
    rows = [{"owner_key": "page:a", "owner_kind": "page", "lang": "de", "title": "A", "url": "u",
             "heading_path": ["Kosten", "Franchise"], "text": "die «Franchise» beträgt", "keyword_rank": 1,
             "semantic_rank": 3, "semantic_score": 0.871234}]

    parsed = list(csv.DictReader(io.StringIO(exports.results_csv(rows).decode().lstrip("﻿"))))
    body = json.loads(exports.results_json(rows, q="Franchise", mode="hybrid", lang=None, kind=None))

    assert (parsed[0]["passage"], parsed[0]["found_by"], parsed[0]["section"]) == (
        "die Franchise beträgt", "keyword+semantic", "Kosten › Franchise")
    assert body["results"][0]["semantic_score"] == 0.8712


def test_file_names_carry_a_safe_topic() -> None:
    assert exports.filename("items", "Kranken versicherung/../x", "zip").startswith(
        "bag-corpus_items_kranken-versicherung-..-x_")
    assert exports.filename("items", None, "csv").startswith("bag-corpus_items_all_")
