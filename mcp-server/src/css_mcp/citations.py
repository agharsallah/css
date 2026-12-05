"""Citations as an MCP client should show them: numbered 1..k in reading order, each [n] a link to its source
(deep-linked to the cited section where possible), and a source list under the answer.

answer-engine already guarantees that every [n] marker points at a passage it was given and that the citation list
is exactly the marked sources (`checks.check_citations`); this module keeps that true while renumbering, and reports
anything that would break it (`issues`) instead of hiding it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

MARKER = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\](?!\()")  # [2] or [1, 3]; never an existing markdown link
SECTION_SEP = " > "


@dataclass
class Cited:
    n: int  # the number shown in this answer (1..k)
    title: str
    url: str  # the page, as collected (in the answer's language when the corpus has that translation)
    link: str  # url, deep-linked to the cited section when the corpus gives one
    publisher: str = ""
    section: str = ""  # the cited passage's heading path in the page ("Page > Heading > Question")
    content_id: str = ""  # knowledge-api document id (GET /v1/documents/{content_id})
    chunk_id: str = ""  # knowledge-api passage id
    kind: str = "corpus"  # corpus (collected page) | fact_sheet (answer-engine's static fallback, Evals/facts.md)
    passage_url: str = ""  # the page the passage was taken from; `url` may be its translation


@dataclass
class Citations:
    text: str  # display text, markers renumbered 1..k
    markdown: str  # text with linked markers + the source list, ready to show
    sources: list[Cited] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


def markers(text: str) -> list[int]:
    out: list[int] = []
    for m in MARKER.finditer(text):
        out += [int(n) for n in re.split(r"\s*[,;]\s*", m.group(1))]
    return out


def section_link(url: str, title: str, section: str, passage_url: str = "") -> str:
    """The page URL with a text fragment (`#:~:text=`) on the cited heading, so the browser scrolls to it. Only when
    `url` is the page the passage was taken from (a translation in the answer's language has other headings) and the
    section names a heading below the page title; a URL that already has a fragment is kept. A heading the browser
    cannot find just opens the page, so the link is never worse than the URL."""
    if not url or "#" in url or not section or url != passage_url:
        return url
    heading = section.split(SECTION_SEP)[-1].strip()
    if not heading or heading == title.strip() or SECTION_SEP not in section or len(heading) > 150:
        return url
    return f"{url}#:~:text={quote(heading, safe='').replace('-', '%2D')}"


def build(display_text: str, citations: list[dict[str, Any]]) -> Citations:
    by_n = {int(c["n"]): c for c in citations if str(c.get("n", "")).isdigit() and c.get("url")}
    issues = [f"citation [{c.get('n')}] has no url" for c in citations if not c.get("url")]
    order: list[int] = []
    for n in markers(display_text):
        if n not in by_n:
            issues.append(f"marker [{n}] points at no source: removed")
        elif n not in order:
            order.append(n)
    unmarked = [n for n in by_n if n not in order]
    if unmarked:  # answer-engine never sends these; show them rather than drop a source silently
        issues.append(f"sources {unmarked} are not marked in the text: listed at the end")
        order += unmarked
    renumber = {old: new for new, old in enumerate(order, start=1)}
    sources = [_cited(renumber[old], by_n[old]) for old in order]
    links = {s.n: s.link for s in sources}

    def rewrite(m: re.Match, linked: bool) -> str:
        nums: list[int] = []
        for raw in re.split(r"\s*[,;]\s*", m.group(1)):
            new = renumber.get(int(raw))
            if new and new not in nums:
                nums.append(new)
        if not nums:
            return ""
        if linked:
            return "".join(f"[[{n}]]({links[n]})" for n in nums)
        return "[" + ", ".join(map(str, nums)) + "]"

    text = _tidy(MARKER.sub(lambda m: rewrite(m, False), display_text))
    body = _tidy(MARKER.sub(lambda m: rewrite(m, True), display_text))
    if sources:
        body += "\n\n---\n" + "\n".join(_line(s) for s in sources)
    return Citations(text=text, markdown=body, sources=sources, issues=issues)


def _cited(n: int, c: dict[str, Any]) -> Cited:
    title, url, section = c.get("title", "") or c["url"], c["url"], c.get("section", "") or ""
    passage_url, content_id = c.get("passage_url", "") or "", c.get("content_id", "") or ""
    return Cited(n=n, title=title, url=url, link=section_link(url, title, section, passage_url),
                 publisher=c.get("publisher", ""), section=section, content_id=content_id,
                 chunk_id=c.get("id", "") or "", kind="fact_sheet" if content_id.startswith("static:") else "corpus",
                 passage_url=passage_url)


def _line(s: Cited) -> str:
    heading = s.section.split(SECTION_SEP)[-1].strip() if SECTION_SEP in s.section else ""
    label = s.title + (f", {heading}" if heading and heading != s.title else "")
    return f"[{s.n}] [{_md(label)}]({s.link})" + (f" ({s.publisher})" if s.publisher else "")


def _md(text: str) -> str:
    return text.replace("[", "(").replace("]", ")")


def _tidy(text: str) -> str:
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", text)).strip()
