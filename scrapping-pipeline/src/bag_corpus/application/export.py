"""Use case: write the current corpus as a Markdown tree with governance front matter.

The tree is a projection of Postgres, rebuilt incrementally: a file is rewritten only when its bytes change,
and files of removed pages are deleted. ``manifest.jsonl`` lists every file with its id, version and hash, which
is what a loader (Qdrant, another vector store, an LLM context pack) should read.

    export/
      README.md                       counts and how the tree is organised
      manifest.jsonl                  one line per file
      de/pages/<slug>.md
      de/press-releases/2026/2026-12-03_bag_24833.md
      documents/de/<media id>_<file name>.md
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

from bag_corpus import __version__
from bag_corpus.application.context import Context, StepResult
from bag_corpus.config import Settings
from bag_corpus.domain.model import sha256_bytes
from bag_corpus.domain.ports import ExportRepository

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe(name: str, max_len: int = 120) -> str:
    return _UNSAFE.sub("-", name).strip("-.")[:max_len] or "untitled"


def _iso(value) -> str | None:  # noqa: ANN001
    return value.isoformat() if isinstance(value, datetime) else value


def relative_path(row: dict) -> Path:
    if row["row_kind"] == "document":
        stem = Path(row["filename"]).stem
        return Path("documents") / (row.get("lang") or "und") / f"{_safe(row['media_id'])}_{_safe(stem, 80)}.md"
    lang = row["lang"]
    if row["source"] == "css_page":
        return Path("css") / lang / f"{_safe(row['slug'].replace('/', '__'), 160)}.md"
    if row["source"] == "press_release":
        published = row.get("published_at")
        year = str(published.year) if isinstance(published, datetime) else "undated"
        day = published.date().isoformat() if isinstance(published, datetime) else "undated"
        return Path(lang) / "press-releases" / year / f"{day}_{_safe(row['external_id'])}.md"
    return Path(lang) / "pages" / f"{_safe(row['slug'].replace('/', '__'), 160)}.md"


def _is_css(row: dict) -> bool:
    if row["row_kind"] == "document":
        return str(row.get("media_id") or "").startswith("css_")
    return row.get("source") == "css_page"


def frontmatter(row: dict, s: Settings) -> dict:
    publisher, terms, site = ((s.css_publisher, s.css_terms_url, s.css_base_url) if _is_css(row)
                              else (s.publisher, s.terms_url, s.base_url))
    governance = {
        "publisher": publisher,
        "terms_url": terms,
        "attribution": f"Source: {publisher}, {site}",
        "collected_by": f"bag-corpus {__version__}" + (f" ({s.code_revision})" if s.code_revision else ""),
    }
    if row["row_kind"] == "document":
        return {
            "id": f"document:{row['media_id']}",
            "kind": "document",
            "site": "css.ch" if _is_css(row) else "bag.admin.ch",
            "title": row.get("title") or row["filename"],
            "lang": row.get("lang"),
            "url": row["public_url"],
            "filename": row["filename"],
            "mime_type": row["mime_type"],
            "size_bytes": row["size_bytes"],
            "pages": row.get("page_count"),
            "document_date": _iso(row.get("document_date")),
            "source_updated_at": _iso(row.get("source_updated_at")),
            "version": row["version_no"],
            "asset_key": row["asset_key"],
            "sha256": row["sha256"],
            "first_seen_at": _iso(row.get("first_seen_at")),
            "fetched_at": _iso(row.get("fetched_at")),
            "linked_from": row.get("linked_from") or [],
            "governance": governance,
        }
    meta = row.get("metadata") or {}
    translations = {t["lang"]: t["url"] for t in (row.get("translations") or []) if isinstance(t, dict)}
    fm = {
        "id": f"{row['source']}:{row['external_id']}",
        "kind": row["source"],
        "site": "css.ch" if _is_css(row) else "bag.admin.ch",
        "title": row["title"],
        "description": row.get("description") or None,
        "lang": row["lang"],
        "url": row["url"],
        "content_type": row.get("content_type"),
        "translation_group": row.get("group_id"),
        "translations": translations or None,
        "published_at": _iso(row.get("published_at")),
        "source_updated_at": _iso(row.get("source_updated_at")),
        "version": row["version_no"],
        "content_sha256": row["fingerprint"],
        "first_seen_at": _iso(row.get("first_seen_at")),
        "fetched_at": _iso(row.get("fetched_at")),
        "run_id": row.get("run_id"),
        "keywords": meta.get("keywords") or None,
        "documents": row.get("documents") or None,
        "related": meta.get("related") or None,
        "contact": meta.get("contact") or None,
        "breadcrumb": meta.get("breadcrumb") or None,
        "author": meta.get("author") or None,
        "governance": governance,
    }
    return {k: v for k, v in fm.items() if v is not None}


def render(row: dict, s: Settings) -> str:
    head = yaml.safe_dump(frontmatter(row, s), allow_unicode=True, sort_keys=False, width=200)
    body = row["markdown"].strip()
    return f"---\n{head}---\n\n{body}\n"


def export_markdown(ctx: Context, repo: ExportRepository, *, out_dir: Path | None = None) -> StepResult:
    out = out_dir or ctx.settings.export_dir
    out.mkdir(parents=True, exist_ok=True)
    result = StepResult(status="succeeded")
    keep: set[Path] = set()
    counts: Counter = Counter()
    manifest_lines = []
    for row in repo.export_rows():
        rel = relative_path(row)
        if rel in keep:                       # two pages normalising to one file name: keep both, disambiguated
            rel = rel.with_name(f"{rel.stem}_{_safe(str(row.get('external_id') or row.get('media_id')))}.md")
        keep.add(rel)
        text = render(row, ctx.settings)
        data = text.encode()
        path = out / rel
        if path.exists() and path.read_bytes() == data:
            result.stats["unchanged"] += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            result.stats["written"] += 1
        fm = frontmatter(row, ctx.settings)
        counts[(fm["kind"], fm.get("lang") or "und")] += 1
        manifest_lines.append(json.dumps({
            "path": rel.as_posix(), "id": fm["id"], "kind": fm["kind"], "lang": fm.get("lang"),
            "title": fm.get("title"), "url": fm.get("url"), "version": fm.get("version"),
            "sha256": sha256_bytes(data), "translation_group": fm.get("translation_group"),
        }, ensure_ascii=False))
    for path in out.rglob("*.md"):
        rel = path.relative_to(out)
        if rel.as_posix() == "README.md" or rel in keep:
            continue
        path.unlink()
        result.stats["deleted"] += 1
    (out / "manifest.jsonl").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    (out / "README.md").write_text(_readme(counts, ctx), encoding="utf-8")
    result.stats["files"] = len(keep)
    return result


def _readme(counts: Counter, ctx: Context) -> str:
    kinds = sorted({k for k, _ in counts})
    langs = sorted({lang for _, lang in counts})
    lines = ["# bag.admin.ch + css.ch corpus (Markdown export)", "",
             f"Generated by bag-corpus from {ctx.settings.base_url} and {ctx.settings.css_base_url}. "
             "Every file starts with YAML front matter: "
             "its id, language, source URL, translation group, version, content hash and governance fields.", "",
             "| kind | " + " | ".join(langs) + " | total |", "|---|" + "---|" * (len(langs) + 1)]
    for k in kinds:
        row = [counts[(k, lang)] for lang in langs]
        lines.append(f"| {k} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    lines += ["", "Layout: `<lang>/pages/<slug>.md`, `<lang>/press-releases/<year>/<date>_<id>.md`, "
              "`css/<lang>/<path>.md` (css.ch), "
              "`documents/<lang>/<media id>_<file>.md`. `manifest.jsonl` lists every file.", ""]
    return "\n".join(lines)
