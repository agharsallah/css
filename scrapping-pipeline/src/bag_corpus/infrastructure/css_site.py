"""www.css.ch as a page source: the inventory comes from the language sitemaps named in robots.txt, pages are
server-rendered HTML (no API, no JavaScript needed).

Politeness: the same PoliteClient as for the BAG site (robots.txt, one request at a time, rate limit per host,
circuit breaker). Each sitemap entry carries ``lastmod``, so a page whose date did not move is not fetched again
(see ``harvest_pages``): after the first sweep a run costs a handful of requests plus the changed pages.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from xml.etree import ElementTree

import structlog

from bag_corpus.domain.model import DocumentRef, FetchedFile, Language, PageLocator, PageSnapshot, SourceKind
from bag_corpus.domain.ports import NoContent
from bag_corpus.infrastructure.css_pages import NotACssPage, external_id_of, page_from_html
from bag_corpus.infrastructure.http import PoliteClient, fetch_file

log = structlog.get_logger(__name__)

_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
# pages with no information of their own: utilities, forms, search, error pages, author profiles
_SKIP = re.compile(r"/(error|suche|recherche|ricerca|search|newsletter|autor|auteur|autore|author)(/|\.html$)")
# crawl order inside a language: insurance first, then services, then the health magazine
_PRIORITY = ("richtig-versichert", "bien-assure", "ben-assicurati", "properly-insured",
             "schnell-erledigt", "vite-regle", "presto-fatto", "quick-easy")


def _priority(path: str) -> int:
    parts = path.split("/")
    section = parts[2] if len(parts) > 2 else ""
    return _PRIORITY.index(section) // 4 if section in _PRIORITY else 2


def parse_sitemap(xml: bytes) -> list[tuple[str, datetime | None]]:
    out = []
    for url in ElementTree.fromstring(xml).iter(f"{_NS}url"):
        loc = (url.findtext(f"{_NS}loc") or "").strip()
        lastmod = (url.findtext(f"{_NS}lastmod") or "").strip()
        try:
            when = datetime.fromisoformat(lastmod).replace(tzinfo=UTC) if lastmod else None
        except ValueError:
            when = None
        if loc:
            out.append((loc, when))
    return out


class CssSite:
    def __init__(self, client: PoliteClient, *, base_url: str, sections: Sequence[str]) -> None:
        self.http = client
        self.base = base_url.rstrip("/")
        self.sections = [s.strip("/") + "/" for s in sections]
        self._sitemaps: dict[Language, list[tuple[str, datetime | None]]] = {}

    def _sitemap(self, lang: Language) -> list[tuple[str, datetime | None]]:
        if lang not in self._sitemaps:
            r = self.http.get(f"{self.base}/{lang.value}.sitemap.xml", purpose="sitemap")
            if not r.ok:
                raise RuntimeError(f"sitemap {lang.value}: HTTP {r.status}")
            self._sitemaps[lang] = parse_sitemap(r.content)
        return self._sitemaps[lang]

    def site_marker(self) -> str | None:
        """Changes whenever any page's lastmod changes: an unchanged site costs four sitemap requests."""
        digest = hashlib.sha256()
        for lang in Language:
            for loc, when in self._sitemap(lang):
                digest.update(f"{loc} {when}\n".encode())
        return "sitemaps:" + digest.hexdigest()[:16]

    def page_locators(self, langs: Sequence[Language]) -> list[PageLocator]:
        found: list[PageLocator] = []
        for lang in langs:
            for loc, when in self._sitemap(lang):
                path = external_id_of(loc)
                if not any((path + "/").startswith(s) for s in self.sections) or _SKIP.search("/" + path + ".html"):
                    continue
                found.append(PageLocator(SourceKind.CSS_PAGE, lang, path.split("/", 1)[-1], loc, hint_id=path,
                                         hint_updated_at=when))
        found.sort(key=lambda p: (_priority(p.hint_id or ""), p.lang.value != "de", p.lang.value != "fr",
                                  p.hint_id or ""))
        return found

    def fetch_page(self, locator: PageLocator) -> PageSnapshot | None:
        r = self.http.get(locator.url, purpose="css_page")
        if r.status in (404, 410):
            return None
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status}")
        try:
            return page_from_html(r.content, url=locator.url, updated_at=locator.hint_updated_at)
        except NotACssPage as exc:
            raise NoContent(str(exc)) from exc

    def fetch_file(self, ref: DocumentRef, *, etag: str | None, last_modified: str | None) -> FetchedFile:
        return fetch_file(self.http, ref, etag=etag, last_modified=last_modified)
