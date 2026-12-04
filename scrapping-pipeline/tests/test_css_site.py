"""css.ch: HTML to Markdown, sitemaps to locators, and the polite incremental sweep."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from bag_corpus.application.harvest import harvest_pages
from bag_corpus.domain.model import Language, SourceKind
from bag_corpus.domain.ports import NoContent
from bag_corpus.infrastructure.css_pages import page_from_html
from bag_corpus.infrastructure.css_site import CssSite
from bag_corpus.infrastructure.http import PoliteClient

from fakes import fixture_bytes, run_step

CSS = "https://www.css.ch"
TELMED = f"{CSS}/en/private-customers/properly-insured/health-insurance/basic-insurance/telmed.html"
SECTIONS = ["de/privatkunden", "fr/clients-prives", "it/clienti-privati", "en/private-customers"]


def product():  # noqa: ANN201
    return page_from_html(fixture_bytes("css/product.html"), url=TELMED, updated_at=datetime(2025, 1, 17, tzinfo=UTC))


# ---------------------------------------------------------------- HTML -> snapshot
def test_identity_is_the_language_path_and_the_group_is_the_german_path() -> None:
    s = product()

    assert (s.key.source, s.key.external_id) == (
        SourceKind.CSS_PAGE, "en/private-customers/properly-insured/health-insurance/basic-insurance/telmed")
    assert s.group_id == "css:de/privatkunden/richtig-versichert/krankenkasse/grundversicherung/telmed"
    assert (s.lang, s.content_type, s.title) == (Language.EN, "insurance", "Telmed")
    assert {t.lang for t in s.translations} == {Language.DE, Language.EN, Language.FR}


def test_page_content_is_kept_and_navigation_teasers_forms_are_dropped() -> None:
    md = product().markdown

    assert md.startswith("# Telmed\n")
    assert "mandatory basic insurance" in md                       # soft hyphen removed
    assert "[premium](https://www.css.ch/en/private-customers/premium.html)" in md
    for noise in ("Site navigation", "Read also", "Your e-mail", "We're here for you", "Calculate premium",
                  "screen reader duplicate", "Private Customers"):
        assert noise not in md


def test_faq_accordion_becomes_question_headings_with_their_answers() -> None:
    md = product().markdown

    assert "## Frequently asked questions\n\n### When may I see a doctor directly?\n\nEye doctors" in md


def test_comparison_table_keeps_included_and_not_included_per_tier() -> None:
    md = product().markdown

    assert "| Benefit | Economy | Premium | Details |" in md
    assert "| **Before birth** |" in md
    assert "| Ultrasound | ✓ | ✓ | 90%, unlimited |" in md
    assert "| Household help | – | ✓ CHF 50 / day |  |" in md


def test_downloads_become_document_refs_versioned_by_the_page_date() -> None:
    [ref] = product().documents

    assert ref.filename == "507_e_produktblatt_callmed.pdf"
    assert ref.media_id.startswith("css_")
    assert ref.asset_key.endswith("@2025-01-17")
    assert (ref.lang, ref.mime_type, ref.title) == (Language.EN, "application/pdf", "Product sheet - Callmed (PDF)")


def test_article_date_author_and_unknown_modules_are_recorded() -> None:
    s = page_from_html(fixture_bytes("css/article.html"),
                       url=f"{CSS}/de/privatkunden/meine-gesundheit/ernaehrung/marroni.html")

    assert s.published_at == datetime(2021, 10, 11, 11, 0, tzinfo=UTC)
    assert s.metadata["author"] == "Vera Sohmer"
    assert s.metadata["unknown_components"] == {"m-new-widget": 1}
    assert "Text of a module the parser does not know yet." in s.markdown    # kept, and reported
    assert s.content_type == "health"


def test_an_error_page_is_no_content() -> None:
    with pytest.raises(ValueError):
        page_from_html(b"<html><title>Seite nicht gefunden</title><body></body></html>", url=f"{CSS}/de/error/404.html")


# ---------------------------------------------------------------- sitemaps and the sweep
class Server:
    def __init__(self) -> None:
        self.routes = {
            "/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /content/css/*\n"),
            "/en.sitemap.xml": httpx.Response(200, content=fixture_bytes("css/sitemap_en.xml")),
            "/en/private-customers/properly-insured/health-insurance/basic-insurance/telmed.html":
                httpx.Response(200, content=fixture_bytes("css/product.html")),
            "/en/private-customers/quick-easy/do-it-yourself/change-deductible.html":
                httpx.Response(200, content=fixture_bytes("css/product.html")),
            "/en/private-customers/my-health/nutrition/chestnuts.html": httpx.Response(404),
        }
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        return self.routes.get(request.url.path, httpx.Response(404))


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def css(server: Server):  # noqa: ANN201
    clock = [0.0]

    def sleep(seconds: float) -> None:
        clock[0] += seconds

    client = PoliteClient(user_agent="bag-corpus-test/1.0", transport=httpx.MockTransport(server), max_retries=0,
                          sleep=sleep, clock=lambda: clock[0], jitter=0.0)
    yield CssSite(client, base_url=CSS, sections=SECTIONS)
    client.close()


def test_locators_keep_private_customers_skip_author_pages_and_put_insurance_first(css: CssSite) -> None:
    locators = css.page_locators([Language.EN])

    assert [loc.hint_id.split("/")[2] for loc in locators] == ["properly-insured", "quick-easy", "my-health"]
    assert locators[0].hint_updated_at == datetime(2025, 1, 17, tzinfo=UTC)
    assert all(loc.source is SourceKind.CSS_PAGE for loc in locators)


def test_fetch_page_maps_an_error_template_to_no_content(css: CssSite, server: Server) -> None:
    not_found = "<html><title>Page not found</title></html>"
    server.routes["/en/private-customers/x.html"] = httpx.Response(200, text=not_found)

    with pytest.raises(NoContent):
        css.fetch_page(css.page_locators([Language.EN])[0].__class__(
            SourceKind.CSS_PAGE, Language.EN, "x", f"{CSS}/en/private-customers/x.html"))


def test_a_second_sweep_fetches_only_pages_whose_lastmod_moved(css: CssSite, server: Server, corpus, settings) -> None:  # noqa: ANN001
    def sweep():  # noqa: ANN202
        return run_step(corpus, settings, "css_pages", lambda ctx: harvest_pages(
            ctx, css, corpus, corpus, langs=[Language.EN], step="css_pages", source=SourceKind.CSS_PAGE))

    first = sweep()
    fetched_first = [p for p in server.paths if p.endswith(".html")]
    server.paths.clear()
    second = sweep()

    assert (first.stats["new"], first.stats["not_found"]) == (2, 1)
    assert len(fetched_first) == 3
    assert [p for p in server.paths if p.endswith(".html")] == [
        "/en/private-customers/my-health/nutrition/chestnuts.html"]            # the 404 is asked again, nothing else
    assert second.stats["not_modified"] == 2
