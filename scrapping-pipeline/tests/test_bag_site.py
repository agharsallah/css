"""BagSite over a MockTransport that serves the real-site fixtures."""

from __future__ import annotations

import hashlib
import json
from urllib.parse import parse_qs

import httpx
import pytest

from bag_corpus.domain.model import FetchOutcome, Language, PageKey, PageLocator, SourceKind
from bag_corpus.domain.ports import NoContent
from bag_corpus.infrastructure.bag_site import BagSite
from bag_corpus.infrastructure.http import PoliteClient

from fakes import BASE, fixture_bytes, fixture_json, make_ref, make_snapshot

NEWS = "https://d-nsbc-p.admin.ch/v1"


class SiteServer:
    """Routes by host+path; anything not routed is a 404. Records every request."""

    def __init__(self) -> None:
        self.routes: dict[str, httpx.Response | list[httpx.Response]] = {
            "www.bag.admin.ch/robots.txt": httpx.Response(404),
            "www.bag.admin.ch/api/collector/lastPublish.json": httpx.Response(200, content=fixture_bytes(
                "lastPublish.json")),
            "www.bag.admin.ch/sitemap.xml": httpx.Response(200, content=fixture_bytes("sitemap_index.xml")),
            "www.bag.admin.ch/sitemap/en.xml": httpx.Response(200, content=fixture_bytes("sitemap_en.xml")),
            "www.bag.admin.ch/api/collector/index/pagesToLanguageMap.json": httpx.Response(
                200, content=fixture_bytes("pagesToLanguageMap.json")),
            "www.bag.admin.ch/api/collector/en/chikungunya.json": httpx.Response(
                200, content=fixture_bytes("collector/en_chikungunya.json")),
        }
        self.requests: list[httpx.Request] = []

    def route(self, url: str, response: httpx.Response) -> None:
        self.routes[url.removeprefix("https://")] = response

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.host == "d-nsbc-p.admin.ch" and request.url.path == "/v1/search":
            offset = request.url.params["offset"]
            return self.routes.get(f"news?offset={offset}", httpx.Response(500))
        return self.routes.get(f"{request.url.host}{request.url.path}", httpx.Response(404))

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


@pytest.fixture
def server() -> SiteServer:
    return SiteServer()


@pytest.fixture
def site(server: SiteServer):  # noqa: ANN201
    clock = [0.0]

    def sleep(seconds: float) -> None:
        clock[0] += seconds

    client = PoliteClient(user_agent="bag-corpus-test/1.0", transport=httpx.MockTransport(server), max_retries=0,
                          sleep=sleep, clock=lambda: clock[0], jitter=0.0)
    yield BagSite(client, base_url=BASE, news_api_url=NEWS, publisher_id=20)
    client.close()


def locator(lang: str, slug: str) -> PageLocator:
    return PageLocator(SourceKind.PAGE, Language(lang), slug, f"{BASE}/{lang}/{slug}")


def tiny_nuxt_html(slug: str, *, document_id: int | None = None) -> str:
    doc = {"metadata": 1, "content": 3}
    if document_id is not None:
        doc["documentId"] = 9
    flat = [{"data": 7}, {"slug": 2, "title": 6}, slug, [4, 5],
            {"identifier": 10, "properties": 11}, {"identifier": 13, "properties": 14}, "Fallback page",
            ["Reactive", 8], {"article": 12}, document_id, "title", {"label": 6}, doc, "p", {"text": 15},
            "<p>Rendered by Nuxt.</p>"]
    return f'<html><script type="application/json" id="__NUXT_DATA__">{json.dumps(flat)}</script></html>'


def news_page(items: list[dict], total: int) -> httpx.Response:
    return httpx.Response(200, json={"items": items, "pageResults": total, "limit": 50, "offset": 0})


# ---------------------------------------------------------------- inventory
def test_site_marker_is_last_publish(site: BagSite) -> None:
    assert site.site_marker() == "1796382589194"


def test_site_marker_is_none_when_unavailable(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/api/collector/lastPublish.json", httpx.Response(404))

    assert site.site_marker() is None


def test_page_locators_union_sitemap_and_language_map(site: BagSite) -> None:
    locators = site.page_locators([Language.EN])

    assert [(x.lang, x.slug) for x in locators] == [(Language.EN, s) for s in [
        "chikungunya",                                         # only in pagesToLanguageMap
        "ihp-surveys-older-resident-population", "ihp-surveys-primary-care-doctors",
        "ihp-surveys-resident-population-aged-over-18", "noso-in-hospitals",
        "specialities-list-publications-foph"]]
    assert locators[0].url == f"{BASE}/en/chikungunya"


def test_sitemaps_of_unwanted_languages_are_not_fetched(site: BagSite, server: SiteServer) -> None:
    site.page_locators([Language.EN])

    assert "/sitemap/de.xml" not in server.paths()


def test_page_locators_drop_listings_home_pages_foreign_hosts_and_other_languages(
        site: BagSite, server: SiteServer) -> None:
    urls = [f"{BASE}/de/real-page", f"{BASE}/de/overview-news", f"{BASE}/de/newnsb/abc", f"{BASE}/de/nsb-archive",
            f"{BASE}/de", "https://www.admin.ch/de/other", f"{BASE}/fr/page-fr", f"{BASE}/xx/unknown"]
    sitemap = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"
    server.route(f"{BASE}/sitemap/de.xml", httpx.Response(200, text=sitemap))
    server.route(f"{BASE}/api/collector/index/pagesToLanguageMap.json", httpx.Response(200, json={}))

    assert [x.slug for x in site.page_locators([Language.DE])] == ["real-page"]


def test_listing_pages_from_the_language_map_are_dropped_too(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/sitemap.xml", httpx.Response(404))
    server.route(f"{BASE}/api/collector/index/pagesToLanguageMap.json",
                 httpx.Response(200, json={"overview-news": "de", "real-page": "de"}))

    assert [x.slug for x in site.page_locators([Language.DE])] == ["real-page"]


def test_a_plain_sitemap_without_index_is_read_directly(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/sitemap.xml", httpx.Response(200, content=fixture_bytes("sitemap_en.xml")))
    server.route(f"{BASE}/api/collector/index/pagesToLanguageMap.json", httpx.Response(404))

    assert len(site.page_locators([Language.EN])) == 5


# ---------------------------------------------------------------- pages
def test_fetch_page_reads_the_collector_json(site: BagSite) -> None:
    snapshot = site.fetch_page(locator("en", "chikungunya"))

    assert snapshot is not None
    assert snapshot.key == PageKey(SourceKind.PAGE, "ld_10585")
    assert snapshot.title == "Chikungunya"
    assert len(snapshot.documents) == 4
    assert snapshot.raw == fixture_bytes("collector/en_chikungunya.json")


def test_fetch_page_falls_back_to_nuxt_data_when_the_collector_has_no_json(
        site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/de/fallback", httpx.Response(200, text=tiny_nuxt_html("fallback")))

    snapshot = site.fetch_page(locator("de", "fallback"))

    assert snapshot is not None
    assert snapshot.key == PageKey(SourceKind.PAGE, "url:de/fallback")
    assert snapshot.markdown == "# Fallback page\n\nRendered by Nuxt.\n"
    assert server.paths() == ["/robots.txt", "/api/collector/de/fallback.json", "/de/fallback"]


def test_nuxt_fallback_keeps_the_cms_document_id_when_present(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/de/fallback", httpx.Response(200, text=tiny_nuxt_html("fallback", document_id=777)))

    snapshot = site.fetch_page(locator("de", "fallback"))

    assert snapshot is not None and snapshot.key == PageKey(SourceKind.PAGE, "ld_777")


def test_nuxt_fallback_on_the_real_press_release_html_picks_its_article(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/de/some-page", httpx.Response(200, content=fixture_bytes("nsb_detail_rFWhOgtWd5lS.html")))

    snapshot = site.fetch_page(locator("de", "some-page"))

    assert snapshot is not None
    assert snapshot.title.startswith("Internationale Studie: Schweizer Bevölkerung")


def test_fetch_page_returns_none_when_both_collector_and_page_are_gone(site: BagSite) -> None:
    assert site.fetch_page(locator("de", "deleted-page")) is None


def test_page_without_nuxt_data_is_no_content(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/de/search", httpx.Response(200, text="<html><body>results</body></html>"))

    with pytest.raises(NoContent):
        site.fetch_page(locator("de", "search"))


def test_collector_server_error_is_raised_not_treated_as_gone(site: BagSite, server: SiteServer) -> None:
    server.route(f"{BASE}/api/collector/de/broken.json", httpx.Response(502))

    with pytest.raises(RuntimeError, match="collector answered 502"):
        site.fetch_page(locator("de", "broken"))


# ---------------------------------------------------------------- press releases
def test_press_releases_page_through_results_until_page_results(site: BagSite, server: SiteServer) -> None:
    items = fixture_json("nsb_search_bag_de.json")["items"]
    server.route("news?offset=0", news_page(items[:3], total=5))
    server.route("news?offset=3", news_page(items[3:], total=5))

    hits = list(site.press_releases(Language.DE, since=None))

    assert [h.external_id for h in hits] == ["der-schweizerische-bundesrat_24893", "der-schweizerische-bundesrat_24921",
                                             "bag_24833", "bag_24808", "bag_24804"]
    searches = [parse_qs(r.url.query.decode()) for r in server.requests if r.url.path == "/v1/search"]
    assert [q["offset"] for q in searches] == [["0"], ["3"]]
    assert searches[0]["publisherIDs"] == ["20"] and searches[0]["languages"] == ["de"]


def test_press_release_hit_carries_group_id_and_update_time(site: BagSite, server: SiteServer) -> None:
    server.route("news?offset=0", news_page(fixture_json("nsb_search_bag_de.json")["items"], total=5))

    hit = next(h for h in site.press_releases(Language.DE, since=None) if h.external_id == "bag_24833")

    assert hit.group_id == "rFWhOgtWd5lS"
    assert hit.updated_at is not None and hit.updated_at.isoformat() == "2026-12-03T14:30:01.476000+00:00"
    assert hit.extra["kind"] == "CONTENT_HUB"


def test_press_releases_stop_on_an_empty_page_and_skip_hits_without_group(site: BagSite, server: SiteServer) -> None:
    item = fixture_json("nsb_search_bag_de.json")["items"][2]
    orphan = {**item, "id": "orphan", "content": {"metadata": {"title": "no group"}}}
    server.route("news?offset=0", news_page([item, orphan], total=999))
    server.route("news?offset=2", news_page([], total=999))

    assert [h.external_id for h in site.press_releases(Language.DE, since=None)] == ["bag_24833"]


def test_onsb_items_become_hits_whose_snapshot_needs_no_request(site: BagSite, server: SiteServer) -> None:
    onsb = {"id": "onsb_1", "kind": "ONSB", "publishDate": "2019-01-01T00:00:00Z",
            "content": {"id": 70000, "content": {"title": "Old release", "lead": "Lead", "text": "<p>Text</p>"}}}
    server.route("news?offset=0", news_page([onsb], total=1))
    [hit] = site.press_releases(Language.DE, since=None)
    before = len(server.requests)

    snapshot = site.fetch_press_release(hit)

    assert hit.group_id == "onsb-70000"
    assert snapshot is not None and snapshot.title == "Old release"
    assert len(server.requests) == before


def test_fetch_press_release_reads_the_detail_page(site: BagSite, server: SiteServer) -> None:
    server.route("news?offset=0", news_page(fixture_json("nsb_search_bag_de.json")["items"], total=5))
    server.route(f"{BASE}/de/newnsb/rFWhOgtWd5lS",
                 httpx.Response(200, content=fixture_bytes("nsb_detail_rFWhOgtWd5lS.html")))
    hit = next(h for h in site.press_releases(Language.DE, since=None) if h.external_id == "bag_24833")

    snapshot = site.fetch_press_release(hit)

    assert snapshot is not None
    assert snapshot.key == PageKey(SourceKind.PRESS_RELEASE, "bag_24833")
    assert snapshot.title.startswith("Internationale Studie")
    assert snapshot.source_updated_at == hit.updated_at
    assert snapshot.metadata["kind"] == "CONTENT_HUB"
    assert snapshot.metadata["lead"] == hit.lead
    assert "item" not in snapshot.metadata


def test_press_release_whose_page_is_gone_is_none(site: BagSite, server: SiteServer) -> None:
    server.route("news?offset=0", news_page(fixture_json("nsb_search_bag_de.json")["items"][:1], total=1))
    [hit] = site.press_releases(Language.DE, since=None)

    assert site.fetch_press_release(hit) is None


# ---------------------------------------------------------------- files
def test_fetch_file_returns_bytes_hash_and_validators(site: BagSite, server: SiteServer) -> None:
    ref = make_ref("M1")
    server.route(ref.download_url, httpx.Response(200, content=b"%PDF-1.7 data",
                                                  headers={"ETag": '"abc"', "Last-Modified": "Tue, 01 Dec 2026"}))

    fetched = site.fetch_file(ref, etag=None, last_modified=None)

    assert (fetched.outcome, fetched.content, fetched.etag) == (FetchOutcome.OK, b"%PDF-1.7 data", '"abc"')
    assert fetched.sha256 == hashlib.sha256(b"%PDF-1.7 data").hexdigest()


def test_fetch_file_sends_validators_and_maps_304(site: BagSite, server: SiteServer) -> None:
    ref = make_ref("M1")
    server.route(ref.download_url, httpx.Response(304))

    fetched = site.fetch_file(ref, etag='"abc"', last_modified=None)

    assert fetched.outcome is FetchOutcome.NOT_MODIFIED
    assert server.requests[-1].headers["If-None-Match"] == '"abc"'


@pytest.mark.parametrize(("status", "outcome"), [(404, FetchOutcome.NOT_FOUND), (410, FetchOutcome.NOT_FOUND),
                                                 (500, FetchOutcome.ERROR)])
def test_fetch_file_maps_failures_to_outcomes(site: BagSite, server: SiteServer, status: int,
                                              outcome: FetchOutcome) -> None:
    ref = make_ref("M1")
    server.route(ref.download_url, httpx.Response(status))

    assert site.fetch_file(ref, etag=None, last_modified=None).outcome is outcome


def test_the_cms_error_pages_are_not_content() -> None:
    from dataclasses import replace

    from bag_corpus.infrastructure.bag_site import _content

    with pytest.raises(NoContent):
        _content(replace(make_snapshot(), content_type="error"))
    assert _content(replace(make_snapshot(), content_type="content-page")).content_type == "content-page"
