"""SiteGateway for bag.admin.ch: where each kind of content comes from, and with how few requests.

| What | Source | Requests |
|---|---|---|
| "has anything been published?" | ``/api/collector/lastPublish.json`` | 1 |
| page inventory | ``/sitemap.xml`` -> one sitemap per language, plus ``index/pagesToLanguageMap.json`` | 6 |
| a page | ``/api/collector/{lang}/{slug}.json`` (Livingdocs JSON, ~20 kB vs ~400 kB of HTML); on 404 the page's own ``__NUXT_DATA__`` | 1 (2) |
| press releases (BAG as publisher) | federal news service ``/v1/search?publisherIDs=20`` (50 per page); ``CONTENT_HUB`` releases need their page, legacy ``ONSB`` ones carry their text inline | 1 per 50 + 1 per new/edited release |
| a file | the file service URL, conditional (``If-None-Match`` / ``If-Modified-Since``) and only for an asset key not stored yet | 0-1 |
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

import structlog

from bag_corpus.domain.model import (
    DocumentRef,
    FetchedFile,
    FetchOutcome,
    Language,
    PageKey,
    PageLocator,
    PageSnapshot,
    SourceKind,
    Translation,
    sha256_bytes,
)
from bag_corpus.domain.ports import NoContent, PressReleaseHit
from bag_corpus.infrastructure.http import PoliteClient
from bag_corpus.infrastructure.livingdocs import (
    html_to_markdown,
    html_to_text,
    page_from_collector,
    parse_dt,
    press_release_from_document,
)
from bag_corpus.infrastructure.nuxt import NuxtPayloadError, extract_payload, find_documents

log = structlog.get_logger(__name__)
_LOC = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.S | re.I)
NEWS_PAGE_SIZE = 50


class BagSite:
    def __init__(self, client: PoliteClient, *, base_url: str, news_api_url: str, publisher_id: int) -> None:
        self.http = client
        self.base = base_url.rstrip("/")
        self.news_api = news_api_url.rstrip("/")
        self.publisher_id = publisher_id

    # ------------------------------------------------------------ inventory
    def site_marker(self) -> str | None:
        r = self.http.get(f"{self.base}/api/collector/lastPublish.json", purpose="marker")
        if not r.ok:
            return None
        data = r.json()
        return str(data.get("lastPublish")) if data.get("lastPublish") else None

    def page_locators(self, langs: Sequence[Language]) -> list[PageLocator]:
        wanted = {lang.value for lang in langs}
        found: dict[tuple[str, str], PageLocator] = {}
        for sitemap in self._sitemaps():
            lang_hint = urlsplit(sitemap).path.rsplit("/", 1)[-1].removesuffix(".xml")
            if lang_hint in {x.value for x in Language} and lang_hint not in wanted:
                continue
            r = self.http.get(sitemap, purpose="sitemap")
            if not r.ok:
                log.warning("sitemap.unavailable", url=sitemap, status=r.status)
                continue
            for url in _LOC.findall(r.text):
                loc = self._locator_from_url(url)
                if loc and loc.lang.value in wanted:
                    found.setdefault((loc.lang.value, loc.slug), loc)
        from_sitemaps = len(found)
        r = self.http.get(f"{self.base}/api/collector/index/pagesToLanguageMap.json", purpose="inventory")
        if r.ok:
            for slug, lang in (r.json() or {}).items():
                if lang in wanted and slug and not _is_listing(slug):
                    found.setdefault((lang, slug), PageLocator(SourceKind.PAGE, Language(lang), slug,
                                                               f"{self.base}/{lang}/{slug}"))
        log.info("inventory.pages", from_sitemaps=from_sitemaps, total=len(found))
        return sorted(found.values(), key=lambda x: (x.lang.value, x.slug))

    def _sitemaps(self) -> list[str]:
        r = self.http.get(f"{self.base}/sitemap.xml", purpose="sitemap")
        if not r.ok:
            return []
        locs = _LOC.findall(r.text)
        if "<sitemapindex" in r.text:
            return locs
        return [f"{self.base}/sitemap.xml"]

    def _locator_from_url(self, url: str) -> PageLocator | None:
        parts = urlsplit(url)
        if parts.netloc and parts.netloc != urlsplit(self.base).netloc:
            return None
        path = parts.path.strip("/")
        if "/" not in path:
            return None                                  # the language home page: a listing
        lang, slug = path.split("/", 1)
        if lang not in {x.value for x in Language} or _is_listing(slug):
            return None
        return PageLocator(SourceKind.PAGE, Language(lang), slug, f"{self.base}/{lang}/{slug}")

    # ------------------------------------------------------------ pages
    def fetch_page(self, locator: PageLocator) -> PageSnapshot | None:
        api = f"{self.base}/api/collector/{locator.lang}/{locator.slug}.json"
        r = self.http.get(api, purpose="page")
        if r.ok:
            return _content(page_from_collector(r.json(), base_url=self.base, raw=r.content))
        if r.status not in (404, 410):
            raise RuntimeError(f"collector answered {r.status} for {api}")
        # not served by the collector: read the page's own payload
        html = self.http.get(locator.url, purpose="page-html")
        if html.status in (404, 410):
            return None
        if not html.ok:
            raise RuntimeError(f"page answered {html.status} for {locator.url}")
        try:
            docs = find_documents(extract_payload(html.text))
        except NuxtPayloadError as exc:
            raise NoContent(str(exc)) from exc
        doc = next((d for d in docs if (d.get("metadata") or {}).get("slug") == locator.slug), None)
        if doc is None and docs:
            doc = max(docs, key=lambda d: len(json.dumps(d.get("content"))))
        if doc is None:
            raise NoContent(f"no article content in {locator.url}")
        payload = {"lang": locator.lang.value, **doc}
        payload.setdefault("metadata", {}).setdefault("slug", locator.slug)
        if not payload.get("tenantDocumentId") and not payload.get("documentId"):
            payload["tenantDocumentId"] = f"url:{locator.lang}/{locator.slug}"
        return _content(page_from_collector(payload, base_url=self.base,
                                            raw=json.dumps(doc, ensure_ascii=False).encode()))

    # ------------------------------------------------------------ press releases
    def press_releases(self, lang: Language, since: datetime | None) -> Iterator[PressReleaseHit]:
        start = (since or datetime(2000, 1, 1, tzinfo=UTC)).astimezone(UTC)
        end = datetime.now(UTC) + timedelta(days=2)
        offset = 0
        while True:
            query = [("languages", lang.value), ("newsKinds", "CONTENT_HUB"), ("newsKinds", "ONSB"),
                     ("publisherIDs", str(self.publisher_id)),
                     ("start_date", start.strftime("%Y-%m-%dT%H:%M:%S.000Z")),
                     ("end_date", end.strftime("%Y-%m-%dT%H:%M:%S.000Z")),
                     ("offset", str(offset)), ("limit", str(NEWS_PAGE_SIZE)), ("sort", "DESC")]
            r = self.http.get(f"{self.news_api}/search?{urlencode(query)}", purpose="news-search",
                              headers={"Origin": self.base, "Referer": f"{self.base}/"})
            if not r.ok:
                raise RuntimeError(f"news search answered {r.status}")
            data = r.json()
            items = data.get("items") or []
            for item in items:
                hit = self._hit(item, lang)
                if hit:
                    yield hit
            offset += len(items)
            if not items or offset >= int(data.get("pageResults") or 0):
                return

    def _hit(self, item: dict, lang: Language) -> PressReleaseHit | None:
        content = item.get("content") or {}
        if item.get("kind") == "ONSB":
            inner = content.get("content") or {}
            return PressReleaseHit(
                external_id=item["id"], lang=lang, group_id=f"onsb-{content.get('id')}",
                title=html_to_text(inner.get("title")), published_at=parse_dt(item.get("publishDate")),
                updated_at=None, lead=html_to_text(inner.get("lead")),
                extra={"kind": "ONSB", "item": item},
            )
        meta = content.get("metadata") or {}
        system = content.get("systemdata") or {}
        group = (meta.get("language") or {}).get("groupId")
        if not group:
            return None
        return PressReleaseHit(
            external_id=item["id"], lang=lang, group_id=group, title=meta.get("title") or "",
            published_at=parse_dt(item.get("publishDate")), updated_at=parse_dt(system.get("updatedAt")),
            lead=html_to_text(meta.get("description")),
            extra={"kind": "CONTENT_HUB", "category": item.get("newsCategory"),
                   "exe_number": meta.get("exeNumber"), "co_publishers": meta.get("nsbNewsCoPublisher") or [],
                   "topics": (meta.get("gdSubscriberTopicLevel1") or []) + (meta.get("gdSubscriberTopicLevel2") or [])},
        )

    def fetch_press_release(self, hit: PressReleaseHit) -> PageSnapshot | None:
        if hit.extra.get("kind") == "ONSB":
            return onsb_snapshot(hit, base_url=self.base)
        url = f"{self.base}/{hit.lang}/newnsb/{hit.group_id}"
        r = self.http.get(url, purpose="press_release")
        if r.status in (404, 410):
            return None
        if not r.ok:
            raise RuntimeError(f"press release answered {r.status} for {url}")
        try:
            payload = extract_payload(r.text)
        except NuxtPayloadError as exc:
            raise NoContent(str(exc)) from exc
        group = ((payload or {}).get("data") or {}).get(f"document_group_nnsb_{hit.group_id}") or {}
        document = group.get("document")
        if not document:
            docs = find_documents(payload)
            document = docs[0] if docs else None
        if not document:
            return None                 # "this page does not exist or the release was withdrawn"
        extra = {k: v for k, v in hit.extra.items() if k != "item"}
        extra["lead"] = hit.lead
        return press_release_from_document(
            document, external_id=hit.external_id, lang=hit.lang, group_id=hit.group_id, base_url=self.base,
            source_updated_at=hit.updated_at, extra=extra,
            raw=json.dumps(document, ensure_ascii=False).encode(),
        )

    # ------------------------------------------------------------ files
    def fetch_file(self, ref: DocumentRef, *, etag: str | None, last_modified: str | None) -> FetchedFile:
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        r = self.http.get(ref.download_url, purpose="document", headers=headers or None)
        if r.status == 304:
            return FetchedFile(ref, FetchOutcome.NOT_MODIFIED, etag=etag, last_modified=last_modified)
        if r.status in (404, 410):
            return FetchedFile(ref, FetchOutcome.NOT_FOUND)
        if not r.ok:
            return FetchedFile(ref, FetchOutcome.ERROR)
        return FetchedFile(ref, FetchOutcome.OK, content=r.content, sha256=sha256_bytes(r.content),
                           etag=r.headers.get("etag"), last_modified=r.headers.get("last-modified"))


# ---------------------------------------------------------------- legacy news service items
def _maybe_list(value: object) -> list:
    """The legacy feed serialises lists as Python reprs ("[{'-id': …}]")."""
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip().startswith("["):
        try:
            parsed = ast.literal_eval(value)
            return parsed if isinstance(parsed, list) else []
        except (ValueError, SyntaxError):
            return []
    return []


def onsb_snapshot(hit: PressReleaseHit, *, base_url: str) -> PageSnapshot:
    item = hit.extra["item"]
    content = item.get("content") or {}
    inner = content.get("content") or {}
    title = html_to_text(inner.get("title"))
    # where admin.ch publishes legacy releases (the old .msg-id-<id>.html links redirect here)
    url = f"https://www.admin.ch/{hit.lang}/nsb?id={content.get('id')}"
    blocks = [f"# {title}"]
    dateline = ", ".join(x for x in [inner.get("city"), content.get("publicationDate")] if x)
    lead = html_to_text(inner.get("lead"))
    if lead:
        blocks.append(f"{dateline} — {lead}" if dateline else lead)
    body = html_to_markdown(inner.get("text"), url)
    if body:
        blocks.append(body)
    links = _maybe_list(inner.get("links"))
    if links:
        blocks.append("## Links\n\n" + "\n".join(f"- [{html_to_text(x.get('title'))}]({x.get('uri')})"
                                                  for x in links if isinstance(x, dict) and x.get("uri")))
    contact = (inner.get("contact") or "").strip()
    if contact:
        blocks.append("## Contact\n\n" + "  \n".join(line.strip() for line in contact.splitlines() if line.strip()))
    documents = []
    for att in _maybe_list(inner.get("attachments")):
        if not isinstance(att, dict) or not att.get("uri"):
            continue
        fmt = (att.get("format") or "").lower()
        documents.append(DocumentRef(
            media_id=f"onsb-att-{att.get('-id')}", asset_key=att["uri"], download_url=att["uri"],
            public_url=att["uri"], filename=att["uri"].rsplit("/", 1)[-1],
            mime_type="application/pdf" if fmt == "pdf" else f"application/{fmt or 'octet-stream'}",
            size_bytes=int(att["size-kb"]) * 1000 if str(att.get("size-kb", "")).isdigit() else None,
            title=html_to_text(att.get("title")), description="", lang=hit.lang,
            source_updated_at=None, document_date=parse_dt(item.get("publishDate")),
        ))
    if documents:
        blocks.append("## Documents\n\n" + "\n".join(f"- [{d.title or d.filename}]({d.public_url})" for d in documents))
    originators = [o.get("name") for o in _maybe_list(content.get("originators")) if isinstance(o, dict)]
    return PageSnapshot(
        key=PageKey(SourceKind.PRESS_RELEASE, hit.external_id),
        lang=hit.lang,
        url=url,
        slug=str(content.get("id")),
        title=title,
        description=lead,
        content_type="press-release-legacy",
        group_id=hit.group_id,
        translations=[Translation(lang=x, url=f"https://www.admin.ch/{x}/nsb?id={content.get('id')}")
                      for x in Language if x != hit.lang],
        published_at=hit.published_at,
        source_updated_at=None,
        markdown="\n\n".join(blocks) + "\n",
        documents=documents,
        metadata={"kind": "ONSB", "category": item.get("newsCategory"), "version": content.get("version"),
                  "revoked": content.get("-revoked") == "yes", "originators": originators,
                  "keywords": content.get("keywords"), "related": [], "unknown_components": {}},
        raw=json.dumps(item, ensure_ascii=False).encode(),
    )


def _is_listing(slug: str) -> bool:
    """Overview and press-release listings are rendered from search APIs: no content of their own."""
    return slug.startswith(("overview", "newnsb", "nsb"))


NOT_CONTENT_TYPES = {"error"}      # the CMS's own 404/500 pages: listed in the language map, never content


def _content(snapshot: PageSnapshot) -> PageSnapshot:
    if snapshot.content_type in NOT_CONTENT_TYPES:
        raise NoContent(f"{snapshot.url} is a '{snapshot.content_type}' page")
    return snapshot
