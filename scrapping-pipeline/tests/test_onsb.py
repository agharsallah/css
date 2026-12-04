"""Legacy press releases (news service kind ONSB): text and attachments carried inline in the search result."""

from __future__ import annotations

from datetime import UTC, datetime

from bag_corpus.domain.model import Language, PageKey, SourceKind
from bag_corpus.domain.ports import PressReleaseHit
from bag_corpus.infrastructure.bag_site import onsb_snapshot

from fakes import BASE

MSG_URL = "https://www.admin.ch/de/nsb?id=78000"
ATTACHMENT = "https://www.newsd.admin.ch/newsd/message/attachments/60000.pdf"


def onsb_item(*, links: str | None = None, attachments: str | None = None, revoked: str = "no") -> dict:
    """The legacy feed serialises 'links', 'attachments' and 'originators' as Python reprs, not JSON."""
    return {
        "id": "onsb_78000", "kind": "ONSB", "publishDate": "2020-03-01T08:00:00.000Z",
        "newsCategory": "medienmitteilung",
        "content": {
            "id": 78000, "version": 2, "-revoked": revoked, "publicationDate": "01.03.2020", "keywords": "covid",
            "originators": "[{'-id': '317', 'name': 'Bundesamt für Gesundheit'}]",
            "content": {
                "title": "Coronavirus: neue Massnahmen",
                "lead": "Der Bundesrat hat entschieden.",
                "city": "Bern",
                "text": "<p>Erster Absatz mit <a href='/gov/de/start.html'>Link</a>.</p>",
                "contact": "Medienstelle BAG\n   +41 58 462 95 05  \n\n",
                "links": links if links is not None else
                "[{'title': 'Dossier Coronavirus', 'uri': 'https://www.bag.admin.ch/de/coronavirus'}]",
                "attachments": attachments if attachments is not None else
                f"[{{'-id': '55', 'title': 'Faktenblatt', 'uri': '{ATTACHMENT}', 'format': 'PDF', 'size-kb': '120'}}]",
            },
        },
    }


def hit_for(item: dict) -> PressReleaseHit:
    return PressReleaseHit(external_id=item["id"], lang=Language.DE, group_id="onsb-78000", title="t",
                           published_at=datetime(2020, 3, 1, 8, tzinfo=UTC), updated_at=None,
                           extra={"kind": "ONSB", "item": item})


def test_onsb_item_renders_title_dateline_body_links_contact_and_documents() -> None:
    snapshot = onsb_snapshot(hit_for(onsb_item()), base_url=BASE)

    assert snapshot.markdown == (
        "# Coronavirus: neue Massnahmen\n\n"
        "Bern, 01.03.2020 — Der Bundesrat hat entschieden.\n\n"
        "Erster Absatz mit [Link](https://www.admin.ch/gov/de/start.html).\n\n"
        "## Links\n\n- [Dossier Coronavirus](https://www.bag.admin.ch/de/coronavirus)\n\n"
        "## Contact\n\nMedienstelle BAG  \n+41 58 462 95 05\n\n"
        f"## Documents\n\n- [Faktenblatt]({ATTACHMENT})\n"
    )


def test_onsb_snapshot_identity_and_metadata() -> None:
    snapshot = onsb_snapshot(hit_for(onsb_item()), base_url=BASE)

    assert snapshot.key == PageKey(SourceKind.PRESS_RELEASE, "onsb_78000")
    assert (snapshot.url, snapshot.slug, snapshot.group_id) == (MSG_URL, "78000", "onsb-78000")
    assert snapshot.title == "Coronavirus: neue Massnahmen"
    assert snapshot.description == "Der Bundesrat hat entschieden."
    assert snapshot.content_type == "press-release-legacy"
    assert snapshot.metadata["revoked"] is False
    assert snapshot.metadata["originators"] == ["Bundesamt für Gesundheit"]
    assert {t.lang: t.url for t in snapshot.translations} == {
        x: f"https://www.admin.ch/{x}/nsb?id=78000" for x in (Language.FR, Language.IT, Language.EN)}


def test_onsb_attachments_become_documents_keyed_by_their_uri() -> None:
    [doc] = onsb_snapshot(hit_for(onsb_item()), base_url=BASE).documents

    assert doc.media_id == "onsb-att-55"
    assert doc.asset_key == doc.download_url == doc.public_url == ATTACHMENT
    assert (doc.filename, doc.mime_type, doc.size_bytes) == ("60000.pdf", "application/pdf", 120_000)
    assert doc.document_date == datetime(2020, 3, 1, 8, tzinfo=UTC)


def test_onsb_revoked_flag_is_carried_to_metadata() -> None:
    assert onsb_snapshot(hit_for(onsb_item(revoked="yes")), base_url=BASE).metadata["revoked"] is True


def test_onsb_unparseable_lists_are_ignored_instead_of_failing() -> None:
    snapshot = onsb_snapshot(hit_for(onsb_item(links="[{'title': broken", attachments="not a list")),
                             base_url=BASE)

    assert "## Links" not in snapshot.markdown
    assert snapshot.documents == []


def test_onsb_attachment_without_uri_is_skipped_and_odd_size_left_unknown() -> None:
    attachments = (f"[{{'-id': '1', 'title': 'No uri'}}, "
                   f"{{'-id': '2', 'title': 'Data', 'uri': '{ATTACHMENT}', 'format': 'xlsx', 'size-kb': '1.5'}}]")

    [doc] = onsb_snapshot(hit_for(onsb_item(attachments=attachments)), base_url=BASE).documents

    assert (doc.media_id, doc.mime_type, doc.size_bytes) == ("onsb-att-2", "application/xlsx", None)
