"""``read_document``: one page (or one section of it), in the requested language when a translation exists."""

from __future__ import annotations

from ..domain.models import DocumentResponse, publisher_of, site_of
from ..domain.ports import CorpusStore
from ..domain.text import fold, split_sections, trim


class DocumentNotFound(LookupError):
    pass


class SectionNotFound(LookupError):
    pass


class DocumentService:
    def __init__(self, store: CorpusStore) -> None:
        self.store = store

    def read(self, content_id: str, *, lang: str | None = None, section: str | None = None,
             max_chars: int = 6000) -> DocumentResponse:
        """The page's Markdown (``content_id`` from a search result). ``lang``: the translation of the page in that
        language, if the site has one (else the page as is). ``section``: only the part under that heading path
        (`` > ``-joined, as in a result's ``section``; a unique suffix or a single heading also works).
        Raises ``DocumentNotFound`` / ``SectionNotFound``."""
        row = self.store.document(content_id)
        if row is None:
            return self._from_chunks(content_id, section=section, max_chars=max_chars)
        if lang and row["lang"] != lang and row.get("translation_group"):
            row = self.store.translation(row["translation_group"], lang) or row
        markdown = row.get("markdown") or ""
        sections = split_sections(markdown)
        paths = [" > ".join(s.path) for s in sections if s.path]
        text = markdown
        chosen = None
        if section:
            chosen = _find_section(section, [s.path for s in sections])
            if chosen is None:
                raise SectionNotFound(section)
            text = "\n\n".join(s.text for s in sections if s.path[: len(chosen)] == chosen)
        truncated = len(text) > max_chars
        translations = self.store.translations(row["translation_group"]) if row.get("translation_group") else {}
        site = row.get("site") or site_of(row.get("kind"), row["id"])
        return DocumentResponse(
            content_id=row["id"], title=row.get("title") or "", url=row.get("url") or "", site=site,
            publisher=publisher_of(site), lang=row["lang"], updated_at=row.get("source_updated_at"),
            text=trim(text, max_chars) if truncated else text, truncated=truncated, sections=_unique(paths),
            kind=row.get("kind"), content_type=row.get("content_type"), published_at=row.get("published_at"),
            translation_group=row.get("translation_group"), translations=translations,
            section=" > ".join(chosen) if chosen else None)

    def _from_chunks(self, content_id: str, *, section: str | None, max_chars: int) -> DocumentResponse:
        """Documents (PDFs) are not pages: rebuild their text from their chunks."""
        chunks = self.store.chunks_of(content_id)
        if not chunks:
            raise DocumentNotFound(content_id)
        paths = _unique([" > ".join(c["heading_path"] or []) for c in chunks if c["heading_path"]])
        chosen = None
        if section:
            chosen = _find_section(section, [list(c["heading_path"] or []) for c in chunks])
            if chosen is None:
                raise SectionNotFound(section)
            chunks = [c for c in chunks if list(c["heading_path"] or [])[: len(chosen)] == chosen]
        text = "\n\n".join(c["text"] for c in chunks)
        truncated = len(text) > max_chars
        first = chunks[0]
        site = first.get("site") or site_of(first.get("kind"), content_id)
        return DocumentResponse(
            content_id=content_id, title=first.get("title") or "", url=first.get("url") or "", site=site,
            publisher=publisher_of(site), lang=first.get("lang") or "de", updated_at=None,
            text=trim(text, max_chars) if truncated else text, truncated=truncated, sections=paths,
            kind=first.get("kind"), section=" > ".join(chosen) if chosen else None)


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(i for i in items if i))


def _find_section(wanted: str, paths: list[list[str]]) -> list[str] | None:
    """Exact heading path, else a path that ends with the wanted parts, else one whose last heading equals it."""
    want = [fold(p.strip()) for p in wanted.split(">") if p.strip()]
    if not want:
        return None
    folded = [([fold(x) for x in p], p) for p in paths if p]
    for f, p in folded:
        if f == want:
            return p
    for f, p in folded:
        if len(f) >= len(want) and f[-len(want):] == want:
            return p[: len(f)]
    for f, p in folded:
        if want[-1] in f:
            return p[: f.index(want[-1]) + 1]
    return None
