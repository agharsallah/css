"""Anti-corruption layer: real Livingdocs payloads from bag.admin.ch -> PageSnapshot with Markdown."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from bag_corpus.domain.model import Language, PageKey, SourceKind, Translation
from bag_corpus.infrastructure.livingdocs import (
    document_ref_from_item,
    html_to_markdown,
    html_to_text,
    page_from_collector,
    press_release_from_document,
)
from bag_corpus.infrastructure.nuxt import extract_payload

from fakes import BASE, fixture_bytes, fixture_json

COLLECTOR_FIXTURES = [
    "de_das-recht-auf-aufklaerung",
    "de_ressortforschungsprojekte-humanforschung",
    "en_chikungunya",
    "fr_produits-radiodiagnostiques-en-medecine-nucleaire",
    "it_abbiamo-bisogno-di-un-equipe-infermieristica-solida",
    "it_solarium-3",
]


def page(name: str):  # noqa: ANN201
    raw = fixture_bytes(f"collector/{name}.json")
    return page_from_collector(fixture_json(f"collector/{name}.json"), base_url=BASE, raw=raw)


def collector_payload(*components: dict, lang: str = "de") -> dict:
    return {"lang": lang, "documentId": 1, "metadata": {"slug": "test", "title": "Test"}, "content": list(components)}


def p(text: str) -> dict:
    return {"identifier": "p", "properties": {"text": text}}


# ---------------------------------------------------------------- real pages
@pytest.mark.parametrize("name", COLLECTOR_FIXTURES)
def test_every_component_of_the_real_pages_is_known(name: str) -> None:
    assert page(name).metadata["unknown_components"] == {}


@pytest.mark.parametrize("name", COLLECTOR_FIXTURES)
def test_real_pages_start_with_their_title_as_h1(name: str) -> None:
    snapshot = page(name)

    assert snapshot.markdown.startswith(f"# {snapshot.title}\n\n")
    assert snapshot.markdown.endswith("\n")


def test_chikungunya_page_identity_and_metadata() -> None:
    snapshot = page("en_chikungunya")

    assert snapshot.key == PageKey(SourceKind.PAGE, "ld_10585")
    assert (snapshot.lang, snapshot.slug, snapshot.url) == (Language.EN, "chikungunya", f"{BASE}/en/chikungunya")
    assert snapshot.title == "Chikungunya"
    assert snapshot.group_id == "Wgpq8hXvEsqm"
    assert snapshot.content_type == "content-page"
    assert snapshot.source_updated_at == datetime(2026, 11, 23, 10, 40, 58, 372000, tzinfo=UTC)
    assert snapshot.metadata["contact"] == {
        "organisation": "Federal Office of Public Health FOPH", "unit": "Communicable Diseases Division",
        "street": "Schwarzenburgstrasse 157", "postal_code": "3003", "city": "Bern"}
    assert snapshot.raw == fixture_bytes("collector/en_chikungunya.json")


def test_translations_become_absolute_urls() -> None:
    assert page("en_chikungunya").translations == [
        Translation(Language.IT, f"{BASE}/it/febbre-chikungunya"),
        Translation(Language.FR, f"{BASE}/fr/fievre-de-chikungunya"),
        Translation(Language.DE, f"{BASE}/de/chikungunya-fieber"),
    ]


def test_headings_keep_their_level() -> None:
    md = page("en_chikungunya").markdown

    assert "\n## Pathogen and transmission\n" in md
    assert "\n## Further information\n\n### Documents\n" in md       # accordion item one level below its section


def test_downloads_are_extracted_once_per_media_id_with_the_public_dam_link() -> None:
    docs = page("en_chikungunya").documents

    assert [d.media_id for d in docs] == ["0guPUMgqCYOT", "1lSCJMQe6oR5", "IZUXLQ203fB1", "yKCWkzW3Nx2M"]
    first = docs[0]
    url = f"{BASE}/dam/en/sd-web/0guPUMgqCYOT/Massnahmenplan_Dengue-Chikungunya-Zika_2025_DE.pdf"
    assert first.download_url == url
    assert first.public_url == url
    assert first.asset_key == "2025/10/10/c6f617a2-7d04-4603-a5b0-24709a2de615.pdf"
    assert (first.mime_type, first.size_bytes, first.lang) == ("application/pdf", 2940410, Language.EN)
    assert first.filename == "Massnahmenplan_Dengue-Chikungunya-Zika_2025_DE.pdf"
    assert first.title == "Massnahmenplan Dengue Chikungunya Zika"


def test_downloads_are_listed_in_the_body_as_links_with_type_size_and_date() -> None:
    md = page("en_chikungunya").markdown

    assert ("- [Massnahmenplan Dengue Chikungunya Zika]"
            f"({BASE}/dam/en/sd-web/0guPUMgqCYOT/Massnahmenplan_Dengue-Chikungunya-Zika_2025_DE.pdf)"
            " (PDF, 2.94 MB, 2025-10-10)") in md
    assert f"- [Epi-Notiz Chikungunya-Fieber]({BASE}/dam/en/sd-web/yKCWkzW3Nx2M/epi-note-chikungunya.pdf)" \
           " (PDF, 60 kB, 2007-11-26)" in md


def test_documents_inside_accordions_are_all_found_under_accordion_headings() -> None:
    snapshot = page("de_ressortforschungsprojekte-humanforschung")

    assert len(snapshot.documents) == 33
    assert len({d.media_id for d in snapshot.documents}) == 33
    assert all(d.download_url.startswith(f"{BASE}/dam/de/") for d in snapshot.documents)
    assert ("\n## Befragung von Forschenden und Literaturrecherche zur Forschung mit menschlichen Embryonen und "
            "Stammzellen\n\n- [Final Report: Survey and Review on Stem Cell Research]") in snapshot.markdown


def test_tables_render_as_markdown_tables() -> None:
    md = page("fr_produits-radiodiagnostiques-en-medecine-nucleaire").markdown

    assert ("| Radionucléide | Demi-vie | Energie gamma |\n"
            "| --- | --- | --- |\n"
            "| Technétium-99m | 6 heures | 140 keV |\n"
            "| Iode-123 | 13 heures | 159 keV |\n"
            "| Indium-111 | 3 jours | 250 keV |") in md


def test_notification_box_renders_as_a_blockquote_with_its_title() -> None:
    md = page("de_das-recht-auf-aufklaerung").markdown

    assert ("> **Hinweis**\n>\n> Das BAG kann Ihnen keine persönliche Beratung anbieten. Konsultieren Sie dazu "
            f"bitte die Seite [Beratungsmöglichkeit]({BASE}/de/patientenrechte-ihre-moeglichkeit-zur-beratung)") in md


@pytest.mark.parametrize(("name", "related"), [
    ("de_ressortforschungsprojekte-humanforschung",
     {"title": "Die Regelung der Humanforschung in der Schweiz",
      "url": f"{BASE}/de/die-regelung-der-humanforschung-in-der-schweiz", "group": "Weiterführende Themen"}),
    ("fr_produits-radiodiagnostiques-en-medecine-nucleaire",
     {"title": "Législation Radioprotection", "url": f"{BASE}/fr/legislation-radioprotection", "group": None}),
])
def test_teasers_go_to_related_metadata_not_the_body(name: str, related: dict) -> None:
    snapshot = page(name)

    assert snapshot.metadata["related"] == [related]
    assert related["title"] not in snapshot.markdown


def test_lead_component_category_and_date_go_to_metadata() -> None:
    snapshot = page("it_abbiamo-bisogno-di-un-equipe-infermieristica-solida")

    assert snapshot.metadata["lead"] == {"category": "Discorsi", "date": "2025-05-07T07:43:00.000Z"}


# ---------------------------------------------------------------- hand-built components
def test_unknown_component_is_counted_and_its_text_still_rendered() -> None:
    fancy = {"identifier": "fancy-box", "properties": {"text": "<p>Hello <b>world</b></p>"},
             "nestedContent": [p("<p>Inner paragraph.</p>")]}

    snapshot = page_from_collector(collector_payload(fancy, fancy), base_url=BASE)

    assert snapshot.metadata["unknown_components"] == {"fancy-box": 2}
    assert snapshot.markdown.count("Hello **world**") == 2
    assert snapshot.markdown.count("Inner paragraph.") == 2


def test_skipped_components_leave_no_trace() -> None:
    snapshot = page_from_collector(collector_payload(
        {"identifier": "share-bar", "properties": {"text": "Share on X"}}, p("Body.")), base_url=BASE)

    assert snapshot.markdown == "Body.\n"
    assert snapshot.metadata["unknown_components"] == {}


def test_table_cells_with_pipes_are_escaped_and_short_rows_padded() -> None:
    tbl = {"identifier": "table", "properties": {
        "headerColumns": [{"text": "A"}, {"text": "B"}],
        "bodyRows": [[{"text": "x|y"}, {"text": "z"}], [{"text": "only"}]]}}

    snapshot = page_from_collector(collector_payload(tbl), base_url=BASE)

    assert snapshot.markdown == "| A | B |\n| --- | --- |\n| x\\|y | z |\n| only |  |\n"


def test_ordered_list_items_are_numbered() -> None:
    lst = {"identifier": "list", "properties": {"listType": "ordered",
                                                "listItems": [{"text": "first"}, {"text": "second"}]}}

    assert page_from_collector(collector_payload(lst), base_url=BASE).markdown == "1. first\n2. second\n"


def test_missing_tenant_id_falls_back_to_ld_document_id() -> None:
    payload = collector_payload(p("x"))
    payload["documentId"] = 4242

    assert page_from_collector(payload, base_url=BASE).key == PageKey(SourceKind.PAGE, "ld_4242")


def test_html_links_are_made_absolute_against_the_page_but_mailto_is_kept() -> None:
    md = html_to_markdown('<p>See <a href="/de/other">other</a> or <a href="mailto:a@b.ch">mail</a>.&nbsp;</p>',
                          f"{BASE}/de/page")

    assert md == f"See [other]({BASE}/de/other) or [mail](mailto:a@b.ch)."


def test_plain_text_without_tags_is_kept_as_is() -> None:
    assert html_to_markdown("Just text  ", BASE) == "Just text"


def test_html_to_text_separates_block_elements() -> None:
    assert html_to_text("<p>First.</p><p>Second.</p>") == "First. Second."


@pytest.mark.parametrize(("html", "expected"), [
    ("<b>Coronavirus</b>: neue Massnahmen", "Coronavirus: neue Massnahmen"),
    ("H<sub>2</sub>O", "H2O"),
])
def test_html_to_text_does_not_split_words_at_inline_markup(html: str, expected: str) -> None:
    assert html_to_text(html) == expected


def test_download_item_without_media_id_is_ignored() -> None:
    assert document_ref_from_item({"asset": {"url": "https://files/x.pdf"}}, BASE) is None


def test_download_item_without_asset_key_uses_the_file_url_as_version_marker() -> None:
    ref = document_ref_from_item({"id": "M1", "link": "/dam/fr/sd-web/M1/x.pdf",
                                  "asset": {"url": "https://files.example/x.pdf"}}, BASE)

    assert ref is not None
    assert ref.asset_key == "https://files.example/x.pdf"
    assert ref.download_url == f"{BASE}/dam/fr/sd-web/M1/x.pdf"
    assert ref.lang is Language.FR


# ---------------------------------------------------------------- press releases
@pytest.fixture(scope="module")
def press_document() -> dict:
    payload = extract_payload(fixture_bytes("nsb_detail_rFWhOgtWd5lS.html").decode())
    return payload["data"]["document_group_nnsb_rFWhOgtWd5lS"]["document"]


def test_press_release_snapshot_from_the_real_detail_page(press_document: dict) -> None:
    snapshot = press_release_from_document(press_document, external_id="bag_24833", lang=Language.DE,
                                           group_id="rFWhOgtWd5lS", base_url=BASE)

    assert snapshot.key == PageKey(SourceKind.PRESS_RELEASE, "bag_24833")
    assert snapshot.url == f"{BASE}/de/newnsb/rFWhOgtWd5lS"
    assert snapshot.title == ("Internationale Studie: Schweizer Bevölkerung beurteilt die Gesundheitsversorgung "
                              "mehrheitlich positiv")
    assert snapshot.published_at == datetime(2026, 12, 3, 14, 30, 1, 476000, tzinfo=UTC)
    assert snapshot.translations == [Translation(x, f"{BASE}/{x}/newnsb/rFWhOgtWd5lS")
                                     for x in (Language.EN, Language.IT, Language.FR)]
    assert snapshot.markdown.startswith(f"# {snapshot.title}\n\nBern, 03.12.2026 — Die grosse Mehrheit")
    assert "\n## Jährliche Gesundheitsbefragung «International Health Policy Survey»\n" in snapshot.markdown
    assert snapshot.metadata["news_location"] == "Bern"
    assert snapshot.metadata["unknown_components"] == {}
    assert snapshot.raw_format == "nuxt-json"


def test_press_release_appends_the_about_box_and_takes_the_lead_from_extra() -> None:
    document = {"metadata": {"title": "T"}, "content": [p("Body.")],
                "about": {"title": "About the FOPH", "text": "<p>The FOPH is …</p>"}, "informed": {"socialLinks": []}}

    snapshot = press_release_from_document(document, external_id="bag_1", lang=Language.FR, group_id="g",
                                           base_url=BASE, extra={"lead": "The lead."})

    assert snapshot.markdown == "Body.\n\n## About the FOPH\n\nThe FOPH is …\n"
    assert snapshot.description == "The lead."
