"""Split a Markdown document into retrieval chunks that keep their place in the document.

Each chunk carries the heading path it sits under ("Chikungunya > Pathology"), so a retrieved chunk can be
cited precisely and a query can be matched against section titles. Chunks never cut through a table or a list
item when it fits; a block longer than the limit is split at sentence boundaries.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass

# Fixed namespace: chunk ids are stable across runs and machines (Qdrant point ids).
CHUNK_NAMESPACE = uuid.UUID("6f1c2d0e-7a51-4c55-9a3e-2b8c0e4b9d11")
# bump when chunk boundaries or text change: every owner is then re-chunked and re-embedded on the next run
CHUNKER_VERSION = 3

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
# inline markup the PDF layout parser leaves around words (highlights, strike-through artefacts, emphasis)
_MARKUP = re.compile(r"</?(?:mark|u|sup|sub|span|b|i|em|strong)\b[^>]*>|~~[^~\n]{0,12}~~")
_EMPHASIS = re.compile(r"\*\*|__")
_WORD = re.compile(r"^[^\W\d_]{2,}[.,;:!?)»”\"']*$")
_NUMBER = re.compile(r"^[(«“\"']?[\d'’.,%:/+-]+[)»”\"'.,;:]*$")
MIN_TEXT_QUALITY = 0.45     # share of tokens that are words or numbers; below: OCR / scanned-table garbage


def clean_text(text: str) -> str:
    """Drop the layout parser's inline artefacts; keep Markdown structure (tables, lists, links)."""
    return re.sub(r"[ \t]{2,}", " ", _MARKUP.sub("", text)).strip()


def clean_heading(title: str) -> str:
    return " ".join(_EMPHASIS.sub("", clean_text(title)).split()).strip(" #*_-–—:")


def text_quality(text: str) -> float:
    """Share of tokens that read as words or numbers: real prose and number tables score high, the garbage
    of scanned tables (``**Cl)**<br>**(/j**``) low."""
    tokens = [t.strip("|*_()[]") for t in re.sub(r"<br\s*/?>", " ", _EMPHASIS.sub(" ", text)).split()]
    tokens = [t for t in tokens if t]
    if not tokens:
        return 0.0
    return sum(1 for t in tokens if _WORD.match(t) or _NUMBER.match(t)) / len(tokens)


_SENTENCE = re.compile(r"(?<=[.!?;:])\s+(?=[A-ZÀ-ÖØ-Þ0-9«\"(])")


@dataclass(frozen=True, slots=True)
class Chunk:
    ordinal: int
    heading_path: tuple[str, ...]
    text: str            # the chunk body as Markdown
    char_start: int

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()

    def embedding_text(self, title: str) -> str:
        """What is embedded: the page title and section path give a short passage its context."""
        path = " > ".join(p for p in self.heading_path if p and p != title)
        head = f"{title} — {path}" if path else title
        return f"{head}\n\n{self.text}" if head else self.text


def chunk_id(owner: str, ordinal: int) -> str:
    """Stable id for chunk ``ordinal`` of ``owner`` (e.g. ``page:ld_10585``): the Qdrant point id."""
    return str(uuid.uuid5(CHUNK_NAMESPACE, f"{owner}#{ordinal}"))


def split_blocks(markdown: str) -> list[tuple[int, str]]:
    """Blocks separated by blank lines, with their offset; a heading is always its own block."""
    blocks: list[tuple[int, str]] = []
    offset = 0
    current: list[str] = []
    start = 0
    for line in markdown.split("\n"):
        if _HEADING.match(line):
            if current:
                blocks.append((start, "\n".join(current)))
                current = []
            blocks.append((offset, line))
        elif line.strip() == "":
            if current:
                blocks.append((start, "\n".join(current)))
                current = []
        else:
            if not current:
                start = offset
            current.append(line)
        offset += len(line) + 1
    if current:
        blocks.append((start, "\n".join(current)))
    return blocks


def _split_long(block: str, limit: int) -> list[str]:
    if len(block) <= limit:
        return [block]
    lines = block.split("\n")
    # tables and lists: split between lines, repeating a table's header on each part
    if len(lines) > 1:
        header: list[str] = []
        if lines[0].startswith("|") and len(lines) > 2 and set(lines[1].replace("|", "").strip()) <= {"-", " ", ":"}:
            header, lines = lines[:2], lines[2:]
        parts, cur = [], list(header)
        for line in lines:
            if len("\n".join(cur + [line])) > limit and len(cur) > len(header):
                parts.append("\n".join(cur))
                cur = list(header)
            cur.append(line)
        if len(cur) > len(header):
            parts.append("\n".join(cur))
        out: list[str] = []
        for part in parts:
            if len(part) <= limit:
                out.append(part)
                continue
            # one line longer than the limit (a huge table row): wrap the line, the header kept on each piece
            body = part.split("\n")[len(header):] if header else [part]
            room = max(limit - len("\n".join(header)) - 1, limit // 2)
            for line in body:
                for piece in _split_long(line, room) if "\n" not in line else [line]:
                    out.append("\n".join([*header, piece]) if header else piece)
        return out
    sentences = _SENTENCE.split(block)
    parts, cur = [], ""
    for s in sentences:
        if cur and len(cur) + 1 + len(s) > limit:
            parts.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        parts.append(cur)
    # a single sentence longer than the limit: hard wrap at a space
    out = []
    for p in parts:
        while len(p) > limit:
            cut = p.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def chunk_markdown(markdown: str, *, max_chars: int = 1500, min_chars: int = 200) -> list[Chunk]:
    """Heading-aware chunks of at most ``max_chars`` (about 350-400 tokens); small sections are merged forward."""
    path: list[str] = []
    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_start = 0
    buf_path: tuple[str, ...] = ()

    def flush() -> None:
        nonlocal buf
        text = "\n\n".join(buf).strip()
        if text and text_quality(text) >= MIN_TEXT_QUALITY:
            chunks.append(Chunk(len(chunks), buf_path, text, buf_start))
        buf = []

    for offset, block in split_blocks(markdown):
        m = _HEADING.match(block)
        if m:
            level, title = len(m.group(1)), clean_heading(m.group(2))
            if not title:
                continue
            # a new section starts a new chunk unless what we hold is too small to stand alone
            if buf and len("\n\n".join(buf)) >= min_chars:
                flush()
            path[:] = path[: level - 1] + [""] * max(0, level - 1 - len(path))
            path[level - 1: level] = [title]
            del path[level:]
            if not buf:
                buf_start, buf_path = offset, tuple(p for p in path if p)
            else:
                buf.append(block)        # merged into the previous section: keep the title in the text
            continue
        block = clean_text(block)
        if not block:
            continue
        for piece in _split_long(block, max_chars):
            if buf and len("\n\n".join(buf)) + 2 + len(piece) > max_chars:
                flush()
            if not buf:
                buf_start, buf_path = offset, tuple(p for p in path if p)
            buf.append(piece)
    flush()
    return chunks
