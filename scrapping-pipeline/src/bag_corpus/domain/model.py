"""The corpus' vocabulary: what is collected, how it is identified, and how a version is told apart.

Pure: no I/O, no clock, no framework. Everything here is a value object or a small aggregate.

Identity rules (they make re-runs idempotent and keep history across renames):
- A *page* is identified by its source and the site's own id (``ld_10585`` for a CMS page, the news service id
  for a press release), never by its URL: a slug can be renamed, the id stays.
- A *document* (PDF, …) is identified by its media id (``CkcFRCoWGOeP``); each upload of a new file under
  that id gets a new asset key, which is the document's version marker.
- A *version* exists only when the normalised content changes: its fingerprint is the SHA-256 of the
  rendered Markdown and the governance-relevant metadata, so cosmetic payload churn makes no new version.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Language(StrEnum):
    DE = "de"
    FR = "fr"
    IT = "it"
    EN = "en"

    @classmethod
    def parse(cls, value: str) -> Language:
        try:
            return cls(value.strip().lower())
        except ValueError as exc:
            raise ValueError(f"unsupported language {value!r}; expected one of {[x.value for x in cls]}") from exc


class SourceKind(StrEnum):
    PAGE = "page"                      # CMS page (collector API)
    PRESS_RELEASE = "press_release"    # federal news service, BAG as publisher
    CSS_PAGE = "css_page"              # www.css.ch (CSS health insurance), found through its sitemaps


# the website a piece of content comes from: what a citation names
SITES = ("bag.admin.ch", "css.ch")


def site_of(owner_key: str) -> str:
    """``css_page:…`` and css.ch's files (``document:css_…``) are css.ch; everything else is bag.admin.ch."""
    return "css.ch" if owner_key.startswith(("css_page:", "document:css_")) else "bag.admin.ch"


class ChangeKind(StrEnum):
    NEW = "new"
    CHANGED = "changed"
    UNCHANGED = "unchanged"


class FetchOutcome(StrEnum):
    OK = "ok"
    NOT_MODIFIED = "not_modified"
    NOT_FOUND = "not_found"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class PageKey:
    source: SourceKind
    external_id: str

    def __str__(self) -> str:
        return f"{self.source}:{self.external_id}"


@dataclass(frozen=True, slots=True)
class PageLocator:
    """A page found during discovery: enough to fetch it, not yet its identity."""

    source: SourceKind
    lang: Language
    slug: str
    url: str
    hint_id: str | None = None          # the external id when discovery already knows it (press releases)
    hint_updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DocumentRef:
    """A downloadable file referenced by a page."""

    media_id: str
    asset_key: str
    download_url: str                    # the file service URL (supports ETag / Last-Modified)
    public_url: str                      # the /dam/… link readers see
    filename: str
    mime_type: str
    size_bytes: int | None
    title: str
    description: str
    lang: Language | None                # language the link was published under
    source_updated_at: datetime | None
    document_date: datetime | None       # the date the site displays for it


@dataclass(frozen=True, slots=True)
class Translation:
    lang: Language
    url: str


@dataclass(slots=True)
class PageSnapshot:
    """One page, fetched and normalised: the unit a version is made from."""

    key: PageKey
    lang: Language
    url: str
    slug: str
    title: str
    description: str
    content_type: str
    group_id: str | None                  # translation group: same id across languages
    translations: list[Translation]
    published_at: datetime | None
    source_updated_at: datetime | None
    markdown: str
    documents: list[DocumentRef]
    metadata: dict = field(default_factory=dict)   # topics, contact, keywords, …
    raw: bytes = b""                                # the payload as received (kept as the raw layer)
    raw_format: str = "json"

    def fingerprint(self) -> str:
        return content_fingerprint(
            title=self.title,
            description=self.description,
            markdown=self.markdown,
            documents=[d.asset_key for d in self.documents],
        )


@dataclass(frozen=True, slots=True)
class FetchedFile:
    ref: DocumentRef
    outcome: FetchOutcome
    content: bytes | None = None
    sha256: str | None = None
    etag: str | None = None
    last_modified: str | None = None


def content_fingerprint(*, title: str, description: str, markdown: str, documents: list[str]) -> str:
    payload = json.dumps(
        {"t": title.strip(), "d": description.strip(), "m": normalise_text(markdown), "docs": sorted(documents)},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalise_text(text: str) -> str:
    """Whitespace-insensitive form used for fingerprints: trailing spaces and blank-line runs don't count."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    out: list[str] = []
    for line in lines:
        if line == "" and (not out or out[-1] == ""):
            continue
        out.append(line)
    return "\n".join(out).strip()


def classify_change(previous_fingerprint: str | None, current_fingerprint: str) -> ChangeKind:
    if previous_fingerprint is None:
        return ChangeKind.NEW
    if previous_fingerprint == current_fingerprint:
        return ChangeKind.UNCHANGED
    return ChangeKind.CHANGED
