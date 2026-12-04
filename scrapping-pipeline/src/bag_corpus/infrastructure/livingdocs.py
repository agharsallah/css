"""Anti-corruption layer: the site's Livingdocs payload -> domain ``PageSnapshot`` with Markdown.

bag.admin.ch is a Nuxt front end over Livingdocs. Every page (collector API ``/api/collector/{lang}/{slug}.json``)
and every press release (embedded in the page's ``__NUXT_DATA__``) is a tree of components:
``{"identifier": "p", "properties": {...}, "nestedContent": [...]}``. This module is the only place that knows
those identifiers. A component it does not know is walked for nested content and counted in
``metadata["unknown_components"]``, so a site redesign shows up in the run report instead of silently losing text.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning
from markdownify import MarkdownConverter

from bag_corpus.domain.model import (
    DocumentRef,
    Language,
    PageKey,
    PageSnapshot,
    SourceKind,
    Translation,
)

CONTAINERS = {"section", "container-grid", "container", "accordion-container", "lead-contentpage",
              "lead-contentpage-with-checkbox"}
SKIPPED = {"separator", "teaser-submenu-container", "anchor-navigation", "share-bar"}
TEASER_CONTAINERS = {"teaser-container", "teaser-nnsb-container"}
DOWNLOAD_LISTS = {"manual-download-list", "dynamic-file-teaser"}


# ---------------------------------------------------------------- inline HTML -> Markdown
class _Converter(MarkdownConverter):
    def __init__(self, base_url: str, **options: Any) -> None:
        super().__init__(heading_style="ATX", bullets="-", strip=["span"], **options)
        self.base_url = base_url

    def convert_a(self, el, text, *args, **kwargs):  # noqa: ANN001 - markdownify signature
        href = el.get("href")
        if href and not href.startswith(("mailto:", "tel:", "#")):
            el["href"] = urljoin(self.base_url, href)
        return super().convert_a(el, text, *args, **kwargs)


# short fragments (a title, a URL-like cell) are valid markup here, not file names
warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)


def html_to_markdown(html: str | None, base_url: str) -> str:
    if not html:
        return ""
    html = html.replace("\u00a0", " ").replace("&nbsp;", " ")
    if "<" not in html:
        return _tidy(html)
    soup = BeautifulSoup(html, "html.parser")
    md = _Converter(base_url).convert_soup(soup)
    return _tidy(md)


def html_to_text(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html.replace("\u00a0", " "), "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for block in soup.find_all(_BLOCK_TAGS):          # only block boundaries separate words, not inline markup
        block.insert_before(" ")
        block.insert_after(" ")
    text = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in soup.get_text("").splitlines())
    return _tidy(text)


_BLOCK_TAGS = ["p", "div", "li", "ul", "ol", "tr", "td", "th", "table", "h1", "h2", "h3", "h4", "h5", "h6",
               "blockquote", "section", "article", "dd", "dt"]


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------- tree -> Markdown
@dataclass
class _Render:
    base_url: str
    lang: Language
    blocks: list[str] = field(default_factory=list)
    documents: list[DocumentRef] = field(default_factory=list)
    related: list[dict] = field(default_factory=list)
    unknown: dict[str, int] = field(default_factory=dict)
    heading_level: int = 1
    lead_meta: dict = field(default_factory=dict)

    def add(self, block: str) -> None:
        block = block.strip("\n")
        if block.strip():
            self.blocks.append(block)

    def heading(self, level: int, text: str) -> None:
        text = html_to_text(text).replace("\n", " ").strip()
        if not text:
            return
        level = max(1, min(level, 6))
        self.heading_level = level
        self.add(f"{'#' * level} {text}")


def render_components(components: list[dict] | None, *, base_url: str, lang: Language) -> _Render:
    state = _Render(base_url=base_url, lang=lang)
    for component in components or []:
        _render(component, state)
    return state


def _render(node: Any, st: _Render) -> None:  # noqa: C901 - one branch per component type is the clearest form
    if not isinstance(node, dict):
        return
    ident = node.get("identifier") or ""
    props = node.get("properties") or {}
    nested = node.get("nestedContent") or []

    if ident in SKIPPED:
        return
    if ident == "title":
        st.heading(1, props.get("label", ""))
    elif ident.startswith("heading-h") or (ident == "heading" and props.get("heading")):
        level = int(re.sub(r"\D", "", props.get("heading") or ident) or 2)
        st.heading(level, props.get("label", ""))
    elif ident == "p":
        st.add(html_to_markdown(props.get("text"), st.base_url))
    elif ident == "list":
        _list(props, st)
    elif ident == "table":
        _table(props, st)
    elif ident in DOWNLOAD_LISTS:
        _downloads(props, st)
    elif ident in TEASER_CONTAINERS:
        group = (props.get("title") or "").strip()
        for item in nested:
            _teaser(item, group, st)
        return
    elif ident in ("teaser-item", "teaser-item-nsb"):
        _teaser(node, "", st)
        return
    elif ident == "image":
        _image(props, st)
    elif ident == "iframe":
        src = props.get("src")
        if src:
            st.add(f"[{props.get('title') or 'Embedded content'}]({src})")
    elif ident == "notification-container":
        inner = render_components(nested, base_url=st.base_url, lang=st.lang)
        _merge_side_effects(inner, st)
        title = (props.get("title") or "").strip()
        body = "\n\n".join(([f"**{title}**"] if title else []) + inner.blocks)
        st.add("\n".join(f"> {line}" if line else ">" for line in body.split("\n")))
        return
    elif ident == "accordion-item":
        title = ((props.get("accordionItems") or {}).get("title") or "").strip()
        parent = st.heading_level
        if title:
            st.heading(min(parent + 1, 6), title)
        for child in nested:
            _render(child, st)
        st.heading_level = parent
        return
    elif ident in ("lead-contentpage", "lead-contentpage-with-checkbox"):
        meta = (props.get("metaInfoType") or {}).get("name")
        date = (props.get("dateInfo") or {}).get("publicationDate")
        if meta:
            st.lead_meta["category"] = meta
        if date:
            st.lead_meta["date"] = date
    elif ident not in CONTAINERS:
        st.unknown[ident or "?"] = st.unknown.get(ident or "?", 0) + 1
        for key in ("label", "text", "title"):
            value = props.get(key)
            if isinstance(value, str) and value.strip():
                st.add(html_to_markdown(value, st.base_url))
                break
    for child in nested:
        _render(child, st)


def _merge_side_effects(inner: _Render, st: _Render) -> None:
    st.documents.extend(inner.documents)
    st.related.extend(inner.related)
    for k, v in inner.unknown.items():
        st.unknown[k] = st.unknown.get(k, 0) + v


def _list(props: dict, st: _Render) -> None:
    items = props.get("listItems") or []
    ordered = (props.get("listType") or "").lower() in {"ordered", "numbered", "number"}
    title = (props.get("title") or "").strip()
    lines = [f"**{html_to_text(title)}**", ""] if title else []
    for i, item in enumerate(items, 1):
        text = html_to_markdown(item.get("text") if isinstance(item, dict) else str(item), st.base_url)
        if isinstance(item, dict) and item.get("link") and isinstance(item["link"], dict):
            href = item["link"].get("url") or item["link"].get("href")
            if href:
                text = f"[{text or href}]({urljoin(st.base_url, href)})"
        if not text:
            continue
        marker = f"{i}." if ordered else "-"
        indent = " " * (len(marker) + 1)
        lines.append(f"{marker} " + text.replace("\n", "\n" + indent))
    if lines:
        st.add("\n".join(lines))


def _cell_text(cell: Any) -> str:
    if isinstance(cell, dict):
        parts = [_cell_text(c) for c in cell.get("cellContent") or []]
        if not parts and "text" in cell:
            parts = [html_to_text(cell.get("text"))]
        return " ".join(p for p in parts if p)
    if isinstance(cell, str):
        return html_to_text(cell)
    return ""


def _table(props: dict, st: _Render) -> None:
    header = [html_to_text(c.get("text") if isinstance(c, dict) else c) for c in props.get("headerColumns") or []]
    rows = [[_cell_text(c) for c in row] for row in props.get("bodyRows") or [] if isinstance(row, list)]
    width = max([len(header)] + [len(r) for r in rows] + [0])
    if width == 0:
        return

    def fmt(cells: list[str]) -> str:
        cells = [c.replace("|", "\\|").replace("\n", " ").strip() for c in cells] + [""] * (width - len(cells))
        return "| " + " | ".join(cells) + " |"

    caption = html_to_text(props.get("caption"))
    lines = [f"**{caption}**", ""] if caption else []
    lines.append(fmt(header if header else [""] * width))
    lines.append("|" + "|".join([" --- "] * width) + "|")
    lines.extend(fmt(r) for r in rows)
    st.add("\n".join(lines))


def _downloads(props: dict, st: _Render) -> None:
    title = html_to_text(props.get("title"))
    lines = [f"**{title}**", ""] if title else []
    for item in props.get("listItems") or []:
        ref = document_ref_from_item(item, st.base_url)
        if ref is None:
            continue
        st.documents.append(ref)
        info = ", ".join(x for x in [ref.mime_type.split("/")[-1].upper(), _size(ref.size_bytes),
                                     ref.document_date.date().isoformat() if ref.document_date else ""] if x)
        line = f"- [{ref.title or ref.filename}]({ref.public_url})"
        if ref.description:
            line += f": {ref.description}"
        if info:
            line += f" ({info})"
        lines.append(line)
    if len(lines) > (2 if title else 0):
        st.add("\n".join(lines))


def _size(n: int | None) -> str:
    if not n:
        return ""
    return f"{n / 1_000_000:.2f} MB" if n >= 100_000 else f"{max(1, round(n / 1000))} kB"


def document_ref_from_item(item: dict, base_url: str) -> DocumentRef | None:
    asset = item.get("asset") or {}
    media_id = item.get("id")
    backend = asset.get("url")
    public = item.get("link") or backend
    if not media_id or not public:
        return None
    # Download through the public /dam/ link on the main host: the file service host's robots.txt is
    # "Disallow: /". The asset key (one per upload) stays the version marker.
    download = urljoin(base_url, public)
    m = re.search(r"/dam/([a-z]{2})/", public)
    lang = Language(m.group(1)) if m and m.group(1) in {x.value for x in Language} else None
    doc_date = None
    for info in item.get("metainfos") or []:
        if isinstance(info, dict) and info.get("type") == "date":
            doc_date = parse_dt(info.get("originalDate"))
    return DocumentRef(
        media_id=media_id,
        asset_key=asset.get("key") or item.get("key") or backend or download,
        download_url=download,
        public_url=urljoin(base_url, public),
        filename=asset.get("filename") or item.get("fileName") or download.rsplit("/", 1)[-1],
        mime_type=asset.get("mimeType") or "application/octet-stream",
        size_bytes=asset.get("size"),
        title=html_to_text(item.get("text")) or asset.get("filename") or "",
        description=html_to_text(item.get("description")),
        lang=lang,
        source_updated_at=parse_dt(item.get("updatedAt")),
        document_date=doc_date,
    )


def _teaser(node: dict, group: str, st: _Render) -> None:
    props = node.get("properties") or {}
    link = props.get("link")
    slug = props.get("slug") or (link.get("url") if isinstance(link, dict) else None)
    title = html_to_text(props.get("title"))
    if not slug or not title:
        return
    st.related.append({"title": title, "url": urljoin(st.base_url, slug), "group": group or None})


def _image(props: dict, st: _Render) -> None:
    url = props.get("imagePath")
    alt = html_to_text(props.get("imageAlt"))
    if url:
        st.add(f"![{alt}]({url})")
    if props.get("legend"):
        st.add(f"*{html_to_text(props['legend'])}*")
    if props.get("text"):
        st.add(html_to_markdown(props["text"], st.base_url))


# ---------------------------------------------------------------- payload -> snapshot
def parse_dt(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def page_from_collector(payload: dict, *, base_url: str, raw: bytes = b"") -> PageSnapshot:
    """A CMS page from the collector API (``/api/collector/{lang}/{slug}.json``)."""
    meta = payload.get("metadata") or {}
    lang = Language.parse(payload.get("lang") or meta.get("lang"))
    slug = meta.get("slug") or ""
    url = f"{base_url.rstrip('/')}/{lang}/{slug}" if slug else f"{base_url.rstrip('/')}/{lang}"
    page_base = url
    rendered = render_components(payload.get("content"), base_url=page_base, lang=lang)
    translations = []
    for t in meta.get("translationPages") or []:
        try:
            tl = Language.parse(t.get("lang", ""))
        except ValueError:
            continue
        tslug = (t.get("slug") or "").strip("/")
        turl = urljoin(base_url, "/" + tslug) if tslug.startswith(f"{tl}/") else f"{base_url.rstrip('/')}/{tl}/{tslug}"
        translations.append(Translation(lang=tl, url=turl))
    contact = meta.get("contactDataInformation") or {}
    external_id = payload.get("tenantDocumentId") or f"ld_{payload.get('documentId')}"
    metadata = {
        "document_id": str(payload.get("documentId") or ""),
        "keywords": [k.strip() for k in (meta.get("metakeywords") or "").split(",") if k.strip()],
        "robots": meta.get("robots") or "",
        "canonical": meta.get("canonical") or "",
        "federal_topics": meta.get("federalTopic") or [],
        "tag_ids": [r.get("id") for r in (meta.get("tagCategory") or {}).get("references") or []
                    if isinstance(r, dict)],
        "authors": meta.get("authors") or [],
        "publication_type": (meta.get("typeMetadata") or {}).get("publicationType") or "",
        "contact": _contact(contact),
        "related": rendered.related,
        "unknown_components": rendered.unknown,
        **({"lead": rendered.lead_meta} if rendered.lead_meta else {}),
    }
    return PageSnapshot(
        key=PageKey(SourceKind.PAGE, external_id),
        lang=lang,
        url=url,
        slug=slug,
        title=(meta.get("title") or meta.get("teaserTitle") or "").strip(),
        description=html_to_text(meta.get("description") or meta.get("teaserText")),
        content_type=payload.get("contentType") or "",
        group_id=meta.get("groupId"),
        translations=translations,
        published_at=parse_dt(meta.get("publishDate") or payload.get("visiblePublicationDate")),
        source_updated_at=parse_dt(payload.get("updatedAt")),
        markdown="\n\n".join(rendered.blocks) + "\n",
        documents=_dedupe(rendered.documents),
        metadata=metadata,
        raw=raw,
    )


def press_release_from_document(
    document: dict, *, external_id: str, lang: Language, group_id: str, base_url: str,
    source_updated_at: datetime | None = None, extra: dict | None = None, raw: bytes = b"",
) -> PageSnapshot:
    """A press release: the ``document`` the detail page embeds (``data.document_group_nnsb_<groupId>``)."""
    meta = document.get("metadata") or {}
    url = f"{base_url.rstrip('/')}/{lang}/newnsb/{group_id}"
    rendered = render_components(document.get("content"), base_url=url, lang=lang)
    translations = []
    for t in meta.get("translationPages") or []:
        try:
            tl = Language.parse(t.get("lang") or t.get("code") or "")
        except ValueError:
            continue
        translations.append(Translation(lang=tl, url=urljoin(base_url, t.get("slug") or "")))
    blocks = list(rendered.blocks)
    for section in ("about", "informed", "furtherinformation"):
        text = _free_block(document.get(section), url)
        if text:
            blocks.append(text)
    metadata = {
        "news_location": meta.get("newsLocation") or "",
        "announcement_date": meta.get("announcementDate"),
        "robots": meta.get("robots") or "",
        "related": rendered.related,
        "unknown_components": rendered.unknown,
        **(extra or {}),
    }
    return PageSnapshot(
        key=PageKey(SourceKind.PRESS_RELEASE, external_id),
        lang=lang,
        url=url,
        slug=group_id,
        title=(meta.get("title") or "").strip(),
        description=html_to_text(meta.get("description") or (extra or {}).get("lead") or ""),
        content_type=document.get("contentType") or "press-release",
        group_id=group_id,
        translations=translations,
        published_at=parse_dt(meta.get("publishDate") or meta.get("significantPublicationDate")),
        source_updated_at=source_updated_at,
        markdown="\n\n".join(blocks) + "\n",
        documents=_dedupe(rendered.documents),
        metadata=metadata,
        raw=raw,
        raw_format="nuxt-json",
    )


def _free_block(block: Any, base_url: str) -> str:
    """The 'about / informed / further information' boxes of a press release: a title and HTML text."""
    if not isinstance(block, dict):
        return ""
    title = html_to_text(block.get("title")) if isinstance(block.get("title"), str) else ""
    body = block.get("text") or block.get("content")
    text = html_to_markdown(body, base_url) if isinstance(body, str) else ""
    if not text:
        return ""
    return (f"## {title}\n\n" if title else "") + text


def _contact(c: dict) -> dict:
    if not isinstance(c, dict) or not c.get("title"):
        return {}
    return {k: v for k, v in {
        "organisation": c.get("title"),
        "unit": c.get("address-line-1"),
        "street": c.get("street"),
        "postal_code": c.get("postal-code"),
        "city": c.get("city"),
    }.items() if v}


def _dedupe(refs: list[DocumentRef]) -> list[DocumentRef]:
    seen: set[str] = set()
    out = []
    for r in refs:
        if r.media_id in seen:
            continue
        seen.add(r.media_id)
        out.append(r)
    return out
