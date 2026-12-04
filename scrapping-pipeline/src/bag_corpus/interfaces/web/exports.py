"""Downloads from the dashboard: the search results as shown, or whole items (pages, press releases, documents)
selected by a topic, as a ZIP of Markdown files, JSON Lines or a CSV list.

The ZIP has the layout and front matter of the Markdown export (``bagcorpus run --steps export``), so a loader
reads either the same way.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections import Counter
from datetime import UTC, datetime

from bag_corpus.application.export import _safe, frontmatter, relative_path, render
from bag_corpus.config import Settings
from bag_corpus.domain.model import site_of

_MARKERS = re.compile("[«»]")


def filename(stem: str, q: str | None, ext: str) -> str:
    topic = _safe((q or "").lower(), 40) if q else "all"
    return f"bag-corpus_{stem}_{topic}_{datetime.now(UTC):%Y-%m-%d}.{ext}"


def _cell(value: object) -> str:
    """A CSV cell a spreadsheet will not run as a formula."""
    text = "" if value is None else " › ".join(value) if isinstance(value, list) else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows([_cell(v) for v in row] for row in rows)
    return ("﻿" + buf.getvalue()).encode()          # BOM: Excel then reads the umlauts right


# ---------------------------------------------------------------- the results as shown on the search page
def results_csv(rows: list[dict]) -> bytes:
    return _csv(["rank", "found_by", "keyword_rank", "semantic_rank", "semantic_score", "site", "kind", "lang",
                 "title", "section", "url", "id", "passage"],
                [[i, _found_by(r), r.get("keyword_rank"), r.get("semantic_rank"), _score(r), _site(r),
                  r.get("owner_kind"), r.get("lang"), r.get("title"), r.get("heading_path") or [], r.get("url"),
                  r.get("owner_key"),
                  _MARKERS.sub("", r.get("text") or "")] for i, r in enumerate(rows, 1)])


def results_json(rows: list[dict], *, q: str, mode: str, lang: str | None, kind: str | None,
                 site: str | None = None) -> bytes:
    body = {"query": q, "mode": mode, "lang": lang, "kind": kind, "site": site,
            "exported_at": datetime.now(UTC).isoformat(),
            "results": [{"rank": i, "found_by": _found_by(r), "keyword_rank": r.get("keyword_rank"),
                         "semantic_rank": r.get("semantic_rank"), "semantic_score": _score(r),
                         "site": _site(r), "kind": r.get("owner_kind"), "lang": r.get("lang"),
                         "title": r.get("title"),
                         "section": r.get("heading_path") or [], "url": r.get("url"), "id": r.get("owner_key"),
                         "passage": _MARKERS.sub("", r.get("text") or "")} for i, r in enumerate(rows, 1)]}
    return json.dumps(body, ensure_ascii=False, indent=2, default=str).encode()


def _site(r: dict) -> str:
    return r.get("site") or site_of(r.get("owner_key") or "")


def _found_by(r: dict) -> str:
    return "+".join(k for k in ("keyword", "semantic") if r.get(f"{k}_rank"))


def _score(r: dict) -> float | None:
    s = r.get("semantic_score")
    return round(s, 4) if isinstance(s, int | float) else None


# ---------------------------------------------------------------- whole items
def items_zip(rows: list[dict], settings: Settings, *, query: dict) -> bytes:
    buf = io.BytesIO()
    seen: set[str] = set()
    manifest, counts = [], Counter()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for row in rows:
            rel = relative_path(row)
            if rel.as_posix() in seen:
                rel = rel.with_name(f"{rel.stem}_{_safe(str(row.get('external_id') or row.get('media_id')))}.md")
            seen.add(rel.as_posix())
            fm = frontmatter(row, settings)
            z.writestr(rel.as_posix(), render(row, settings))
            counts[(fm["kind"], fm.get("lang") or "und")] += 1
            manifest.append(json.dumps({"path": rel.as_posix(), "id": fm["id"], "kind": fm["kind"],
                                        "lang": fm.get("lang"), "title": fm.get("title"), "url": fm.get("url"),
                                        "version": fm.get("version"), "score": _rank(row)}, ensure_ascii=False))
        z.writestr("manifest.jsonl", "\n".join(manifest) + "\n")
        z.writestr("README.md", _readme(counts, settings, query))
    return buf.getvalue()


def items_jsonl(rows: list[dict], settings: Settings) -> bytes:
    lines = []
    for row in rows:
        fm = frontmatter(row, settings)
        fm.pop("governance", None)
        lines.append(json.dumps({**fm, "score": _rank(row), "removed_at": row.get("removed_at"),
                                 "markdown": (row.get("markdown") or "").strip()}, ensure_ascii=False, default=str))
    return ("\n".join(lines) + "\n").encode() if lines else b""


def items_csv(rows: list[dict]) -> bytes:
    return _csv(["id", "site", "kind", "lang", "title", "url", "published_at", "source_updated_at", "fetched_at",
                 "version", "removed_at", "words", "score"],
                [[r["owner_key"], site_of(r["owner_key"]), r.get("source") or "document", r.get("lang"),
                  r.get("title") or r.get("filename"),
                  r.get("url"), r.get("published_at") or r.get("document_date"), r.get("source_updated_at"),
                  r.get("fetched_at"), r.get("version_no"), r.get("removed_at"),
                  len((r.get("markdown") or "").split()), _rank(r)] for r in rows])


def _rank(row: dict) -> float | None:
    return round(float(row["rank"]), 4) if row.get("rank") else None


def _readme(counts: Counter, settings: Settings, query: dict) -> str:
    kinds = sorted({k for k, _ in counts})
    langs = sorted({lang for _, lang in counts})
    selection = ", ".join(f"{k}: `{v}`" for k, v in query.items() if v) or "everything"
    lines = ["# bag.admin.ch corpus (selection)", "",
             f"Exported from the bag-corpus dashboard on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. "
             f"Selection: {selection}.", "",
             f"Source: {settings.publisher}, {settings.base_url} (terms: {settings.terms_url}). Every file starts "
             "with YAML front matter: id, language, source URL, translation group, version and content hash.", ""]
    if counts:
        lines += ["| kind | " + " | ".join(langs) + " | total |", "|---|" + "---|" * (len(langs) + 1)]
        for k in kinds:
            row = [counts[(k, lang)] for lang in langs]
            lines.append(f"| {k} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    else:
        lines.append("Nothing matched.")
    lines += ["", "`manifest.jsonl` lists every file, best match first.", ""]
    return "\n".join(lines)
