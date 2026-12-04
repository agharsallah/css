"""css.ch pages (Adobe AEM, server-rendered): the page's HTML to a PageSnapshot.

The content sits in ``main#l-main`` as a sequence of modules (``m-article``, ``m-accordion``, ``m-complex-table``…).
Modules that carry the page's own information are converted to Markdown; navigation, teasers to other pages,
forms, calculators and service cards repeat on hundreds of pages and are dropped, so a chunk answers a question
instead of advertising the next page. Every dropped or unknown module is counted in the metadata.

Identity: css.ch has no public page id, so a page is its language path (``en/private-customers/…/livo``); the
German (``x-default``) path names the translation group shared by the four languages.
"""

from __future__ import annotations

import hashlib
import re
import warnings
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning, Tag
from markdownify import markdownify

from bag_corpus.domain.model import DocumentRef, Language, PageKey, PageSnapshot, SourceKind, Translation

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

# modules converted as their text (richtext and friends) or by a dedicated renderer below
KEPT = {"m-article", "m-richtext", "m-infobox", "m-benefits", "m-paragraph-list", "m-table", "m-quote",
        "m-linklist", "m-teaser-promise", "m-stage", "m-stage-detail", "m-stage-author", "m-agency-detail",
        "m-cards", "m-link", "m-linkgroup", "m-accordion", "m-complex-table", "m-downloads"}
# modules that repeat across the site or need a browser: navigation, teasers, forms, tools
DROPPED = {"m-breadcrumb", "m-anchor-navigation", "m-form", "m-calculator", "m-teaser-topic", "m-teaser-quicklinks",
           "m-teaser-advantages", "m-teaser-advice", "m-topic-teaser-group-carousel", "m-topic-teaser-group-load-more",
           "m-topic-teaser-group-personalised", "m-cardlist", "m-horizontal-scroll", "m-video", "m-agency-typeahead",
           "m-stage-overview", "m-article-meta", "m-image", "m-social-share", "m-rating", "m-newsletter"}
_NOISE_TAGS = ("script", "style", "noscript", "svg", "form", "iframe", "img", "picture", "video", "template")

# section of the German path -> the kind of content, used to filter and to crawl insurance first
SECTIONS = {"richtig-versichert": "insurance", "schnell-erledigt": "service", "meine-gesundheit": "health"}
_SOFT = str.maketrans({"\xad": None, "​": None, "\xa0": " "})


class NotACssPage(ValueError):
    """The HTML is not a css.ch content page (an error page, or no main content)."""


def external_id_of(url: str) -> str:
    path = urlsplit(url).path.strip("/")
    return path[:-5] if path.endswith(".html") else path


def section_of(group_path: str) -> str:
    parts = group_path.split("/")
    return SECTIONS.get(parts[2] if len(parts) > 2 else "", "other")


def _classes(tag: Tag) -> list[str]:
    return [c for c in tag.get("class") or [] if c.startswith("m-") and "__" not in c and "--" not in c]


def _text(tag: Tag | None) -> str:
    return re.sub(r"\s+", " ", tag.get_text(" ", strip=True)).translate(_SOFT).strip() if tag else ""


def _md(html: str, base: str) -> str:
    md = markdownify(html, heading_style="ATX", bullets="-", strip=["span", "i", "button"])
    md = re.sub(r"\]\((/[^)]*)\)", lambda m: f"]({urljoin(base, m.group(1))})", md)
    return md.translate(_SOFT)


def _clean(md: str) -> str:
    lines = [line.rstrip() for line in md.split("\n")]
    out: list[str] = []
    for line in lines:
        if not line.strip() and (not out or not out[-1].strip()):
            continue
        out.append(line)
    return "\n".join(out).strip()


def _accordion(mod: Tag, base: str) -> str:
    parts = []
    title = mod.find(class_="c-module-title")
    if title:
        parts.append(f"## {_text(title)}")
    for section in mod.find_all("section", class_="section"):
        question = _text(section.find(class_="heading"))
        panel = section.find(class_="panel")
        if question:
            parts.append(f"### {question}")
        if panel:
            parts.append(_md(str(panel), base))
    return "\n\n".join(parts)


def _complex_table(mod: Tag) -> str:
    """Product comparison: one row per benefit, one column per tier (✓ included, – not included, or the text)."""
    title = _text(mod.find("header")) or _text(mod.find(class_="table-title"))
    tiers = [_text(c.find(class_="text-style-title")) for c in mod.find_all(class_="table-category")]
    if not tiers:
        return ""
    rows = [f"| Benefit | {' | '.join(tiers)} | Details |", f"|{' --- |' * (len(tiers) + 2)}"]
    for row in mod.find_all(class_="table-service-row"):
        block = row.find(class_="table-service-block-title")
        if block:
            rows.append(f"| **{_text(block)}** |{' |' * (len(tiers) + 1)}")
            continue
        name = _text(row.find(class_="table-service-title"))
        if not name:
            continue
        infos = [d for d in row.find_all("div", recursive=False) if "service-info" in (d.get("class") or [])]
        marks = [d for d in infos if "is-description" not in d["class"]]
        texts = [_text(d) for d in infos if "is-description" in d["class"]]
        cells = []
        for k, mark in enumerate(marks[:len(tiers)]):
            symbol = ("✓" if mark.find(class_="c-icon-checkmark") else
                      "–" if mark.find(class_=["c-icon-minus", "c-icon-close"]) else _text(mark) or "–")
            per_tier = texts[k] if len(texts) == len(tiers) else ""
            cells.append(f"{symbol} {per_tier}".strip() if symbol == "✓" else per_tier or symbol)
        details = texts[0] if len(texts) == 1 else ""
        cells = (cells + ["–"] * len(tiers))[:len(tiers)]
        rows.append(f"| {name} | {' | '.join(c.replace('|', '/') for c in cells)} | {details.replace('|', '/')} |")
    head = f"### {title}\n\n" if title else ""
    return head + "\n".join(rows)


def _downloads(mod: Tag, base: str, lang: Language, stamp: str) -> tuple[str, list[DocumentRef]]:
    refs, lines = [], []
    title = _text(mod.find(class_="c-module-title")) or "Downloads"
    for a in mod.find_all("a", href=True):
        url = urljoin(base, a["href"])
        label = _text(a)
        lines.append(f"- [{label}]({url})")
        ref = document_ref(url, label, lang, stamp)
        if ref:
            refs.append(ref)
    return (f"## {title}\n\n" + "\n".join(lines)) if lines else "", refs


_MIME = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "doc": "application/msword", "txt": "text/plain", "csv": "text/csv"}


def document_ref(url: str, title: str, lang: Language, stamp: str) -> DocumentRef | None:
    """A file under /content/dam/. Its path is its identity; the linking page's last change is its version
    marker, so a page update re-checks its files (identical bytes keep the stored version)."""
    path = urlsplit(url).path
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    if "/content/dam/" not in path or ext not in _MIME:
        return None
    media_id = "css_" + hashlib.sha1(path.encode()).hexdigest()[:16]
    filename = path.rsplit("/", 1)[-1]
    return DocumentRef(media_id=media_id, asset_key=f"{path}@{stamp}", download_url=url, public_url=url,
                       filename=filename, mime_type=_MIME[ext], size_bytes=None, title=title, description="",
                       lang=lang, source_updated_at=None, document_date=None)


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace(" ", "T"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _meta(soup: BeautifulSoup, attr: str, name: str) -> str:
    tag = soup.find("meta", attrs={attr: name})
    return (tag.get("content") or "").strip() if tag else ""


def page_from_html(html: str | bytes, *, url: str, updated_at: datetime | None = None) -> PageSnapshot:
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find(id="l-main")
    lang_attr = (soup.html.get("lang") if soup.html else "") or ""
    title_tag = soup.title.get_text(strip=True) if soup.title else ""
    if main is None or "/error/" in url or title_tag.lower() in ("seite nicht gefunden", "page not found"):
        raise NotACssPage(url)
    lang = Language.parse(lang_attr[:2] or external_id_of(url).split("/")[0])
    base = f"{urlsplit(url).scheme}://{urlsplit(url).netloc}"
    stamp = updated_at.date().isoformat() if updated_at else "undated"

    translations, group_path = [], None
    for link in soup.find_all("link", rel="alternate", hreflang=True):
        code = link["hreflang"]
        if code == "x-default":
            group_path = external_id_of(link["href"])
        elif code in {x.value for x in Language}:
            translations.append(Translation(Language(code), link["href"]))
    external_id = external_id_of(url)
    group_path = group_path or external_id

    # article metadata (magazine): author, date, reading time
    author, published = "", None
    for meta in main.find_all(class_="m-article-meta"):
        time_tag = meta.find("time")
        if time_tag and not published:
            published = _parse_time(time_tag.get("datetime"))
            author = author or _text(meta).split(time_tag.get_text(strip=True))[0].strip(" |")
    crumbs = (main.find(class_="m-breadcrumb") or soup.new_tag("x")).find_all(["a", "span"])
    breadcrumb = list(dict.fromkeys(t for t in (_text(c) for c in crumbs) if t))

    for table in main.find_all(class_="m-complex-table"):     # needs its icons: render before the clean-up
        table["data-md"] = _complex_table(table)
        table.clear()
    dropped: set[str] = set()
    for tag in main.find_all(_NOISE_TAGS):
        tag.decompose()
    for tag in main.find_all(attrs={"data-search-ignore": "yes"}):
        tag.decompose()
    for tag in main.find_all(class_="sr-only"):
        tag.decompose()
    for tag in main.find_all(class_=lambda c: c in DROPPED):   # also when nested in a kept module
        if not tag.decomposed:
            dropped.add(next(m for m in _classes(tag) if m in DROPPED))
            tag.decompose()
    for tag in main.find_all("a", class_="c-btn"):             # call-to-action buttons
        tag.decompose()

    blocks: list[str] = []
    documents: list[DocumentRef] = []
    kept, unknown = set(), set()

    def walk(node: Tag) -> None:
        for child in node.find_all(True, recursive=False):
            mods = _classes(child)
            mod = next((m for m in mods if m in KEPT or m in DROPPED), mods[0] if mods else None)
            if mod is None:
                walk(child)
                continue
            if mod in DROPPED:
                dropped.add(mod)
                continue
            if mod == "m-accordion":
                blocks.append(_accordion(child, base))
            elif mod == "m-complex-table":
                blocks.append(child.get("data-md", ""))
            elif mod == "m-downloads":
                md, refs = _downloads(child, base, lang, stamp)
                blocks.append(md)
                documents.extend(refs)
            elif mod == "m-article" and child.find(class_=lambda c: c and c.startswith("m-")):
                walk(child)                       # an article wraps other modules: convert them one by one
                kept.add(mod)
                continue
            else:
                if mod not in KEPT:
                    unknown.add(mod)
                for a in child.find_all("a", href=True):
                    ref = document_ref(urljoin(base, a["href"]), _text(a), lang, stamp)
                    if ref:
                        documents.append(ref)
                blocks.append(_md(str(child), base))
            kept.add(mod)

    walk(main)
    markdown = _clean("\n\n".join(b for b in blocks if b and b.strip()))
    h1 = main.find("h1")
    title = (_meta(soup, "property", "og:title") or (_text(h1) if h1 else "") or title_tag).translate(_SOFT)
    if not markdown.lstrip().startswith("# "):
        markdown = f"# {title}\n\n{markdown}"
    seen, unique_docs = set(), []
    for d in documents:
        if d.media_id not in seen:
            seen.add(d.media_id)
            unique_docs.append(d)

    return PageSnapshot(
        key=PageKey(SourceKind.CSS_PAGE, external_id),
        lang=lang,
        url=url,
        slug=external_id.split("/", 1)[1] if "/" in external_id else external_id,
        title=title,
        description=_meta(soup, "name", "description").translate(_SOFT),
        content_type=section_of(group_path),
        group_id=f"css:{group_path}",
        translations=translations,
        published_at=published,
        source_updated_at=updated_at,
        markdown=markdown + "\n",
        documents=unique_docs,
        metadata={
            "robots": _meta(soup, "name", "robots"),
            "keywords": [k.strip() for k in _meta(soup, "name", "keywords").split(",") if k.strip()],
            "breadcrumb": breadcrumb,
            "author": author,
            "section": section_of(group_path),
            "modules": sorted(kept),
            "dropped_modules": sorted(dropped),
            "unknown_components": {m: 1 for m in sorted(unknown)},
            "related": [],
        },
        raw=html if isinstance(html, bytes) else html.encode(),
        raw_format="html",
    )
