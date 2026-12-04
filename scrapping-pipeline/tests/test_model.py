"""Version identity: what counts as a content change."""

from __future__ import annotations

import pytest

from bag_corpus.domain.model import ChangeKind, Language, classify_change, content_fingerprint, normalise_text

from fakes import make_ref, make_snapshot


def fingerprint(markdown: str = "# Title\n\nBody.", *, title: str = "Title", description: str = "",
                documents: list[str] | None = None) -> str:
    return content_fingerprint(title=title, description=description, markdown=markdown, documents=documents or [])


@pytest.mark.parametrize("variant", [
    "# Title\n\nBody.   ",                  # trailing spaces
    "# Title\n\n\n\n\nBody.",               # a run of blank lines
    "\n\n# Title\r\n\r\nBody.\n\n",          # CRLF and surrounding blank lines
])
def test_fingerprint_ignores_whitespace_churn(variant: str) -> None:
    assert fingerprint(variant) == fingerprint("# Title\n\nBody.")


def test_fingerprint_ignores_surrounding_whitespace_of_title_and_description() -> None:
    assert fingerprint(title="  Title ", description=" d\n") == fingerprint(title="Title", description="d")


@pytest.mark.parametrize("change", [
    {"markdown": "# Title\n\nBody changed."},
    {"title": "Other title"},
    {"description": "now with a lead"},
    {"documents": ["2026/01/01/new-upload.pdf"]},
])
def test_fingerprint_changes_with_content(change: dict) -> None:
    assert fingerprint(**change) != fingerprint()


def test_fingerprint_distinguishes_inner_whitespace_that_joins_paragraphs() -> None:
    assert fingerprint("# Title\n\nBody.\nMore.") != fingerprint("# Title\n\nBody.\n\nMore.")


def test_fingerprint_ignores_document_order() -> None:
    assert fingerprint(documents=["a", "b"]) == fingerprint(documents=["b", "a"])


def test_snapshot_fingerprint_follows_document_asset_keys_not_urls() -> None:
    v1 = make_snapshot(documents=[make_ref("M1", "2026/01/01/one.pdf")])
    same_upload_new_title = make_snapshot(documents=[make_ref("M1", "2026/01/01/one.pdf", title="Renamed")])
    new_upload = make_snapshot(documents=[make_ref("M1", "2026/02/02/two.pdf")])

    assert same_upload_new_title.fingerprint() == v1.fingerprint()
    assert new_upload.fingerprint() != v1.fingerprint()


def test_fingerprint_is_a_stable_sha256_hex() -> None:
    assert fingerprint() == fingerprint()
    assert len(fingerprint()) == 64


def test_normalise_text_collapses_blank_runs_and_trailing_spaces() -> None:
    assert normalise_text("a  \n\n\n\nb\t\r\n\nc\n\n") == "a\n\nb\n\nc"


@pytest.mark.parametrize(("previous", "current", "expected"), [
    (None, "abc", ChangeKind.NEW),
    ("abc", "abc", ChangeKind.UNCHANGED),
    ("abc", "abd", ChangeKind.CHANGED),
])
def test_classify_change(previous: str | None, current: str, expected: ChangeKind) -> None:
    assert classify_change(previous, current) is expected


def test_language_parse_accepts_case_and_spaces() -> None:
    assert Language.parse(" FR ") is Language.FR


def test_language_parse_rejects_unsupported_language() -> None:
    with pytest.raises(ValueError, match="unsupported language 'rm'"):
        Language.parse("rm")
