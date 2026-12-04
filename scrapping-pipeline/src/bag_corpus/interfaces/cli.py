"""``bagcorpus``: run the pipeline or one of its steps, migrate, check, serve the dashboard."""

from __future__ import annotations

import contextlib
import json
import re
import signal
import sys
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from bag_corpus.application.pipeline import STEPS
from bag_corpus.config import Settings
from bag_corpus.domain.model import Language

ALL_STEPS = ",".join(STEPS)
app = typer.Typer(no_args_is_help=True, add_completion=False,
                  help="Versioned Markdown corpus of bag.admin.ch, for RAG (Postgres + Qdrant).")


def _settings() -> Settings:
    from bag_corpus.interfaces.container import configure_logging

    s = Settings()
    configure_logging(s)
    return s


def _app(settings: Settings):  # noqa: ANN202
    from bag_corpus.interfaces.container import App

    return App(settings)


def _langs(value: str | None, settings: Settings) -> list[Language]:
    return [Language.parse(x) for x in value.split(",")] if value else settings.language_list


Steps = Annotated[str, typer.Option(help=f"Steps separated by ',' or '-': {', '.join(STEPS)}")]
Langs = Annotated[str | None, typer.Option(help="Comma-separated languages (default: BAGCORPUS_LANGUAGES)")]
Limit = Annotated[int | None, typer.Option(help="At most N pages / press releases per language (a sample run)")]


@app.command()
def run(
    steps: Steps = ALL_STEPS,
    langs: Langs = None,
    limit: Limit = None,
    force: Annotated[bool, typer.Option(help="Sweep pages even when the site published nothing")] = False,
    since: Annotated[str | None, typer.Option(help="Press releases since this date (YYYY-MM-DD)")] = None,
    vectors: Annotated[bool, typer.Option(help="Embed into Qdrant (off: chunks in Postgres only)")] = True,
    trigger: Annotated[str, typer.Option(help="manual | timer (recorded on the run)")] = "manual",
) -> None:
    """Run the pipeline: pages -> press_releases -> css_pages -> documents -> export -> index."""
    s = _settings()
    a = _app(s)
    # stdout carries only the JSON summary: anything a library prints goes to stderr (the journal)
    # systemctl stop (the dashboard's Stop button) sends SIGTERM: leave through the normal path, so the run is
    # recorded as aborted and its lock released, instead of dying mid-write
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        with contextlib.redirect_stdout(sys.stderr):
            summary = a.run(steps=[x for x in re.split(r"[,\-\s]+", steps) if x], trigger=trigger,
                            langs=_langs(langs, s), limit=limit, force=force,
                            since=datetime.fromisoformat(since).astimezone() if since else None, vectors=vectors)
    finally:
        a.close()
    typer.echo(json.dumps(summary, indent=2, default=str, ensure_ascii=False))
    if any(v["status"] in ("failed", "aborted") for v in summary.values()):
        raise typer.Exit(1)


@app.command()
def index(
    rebuild: Annotated[bool, typer.Option(help="Drop the collection and re-embed everything")] = False,
    vectors: Annotated[bool, typer.Option(help="Embed into Qdrant (off: chunks in Postgres only)")] = True,
) -> None:
    """Chunk and embed what changed (or everything with --rebuild)."""
    s = _settings()
    a = _app(s)
    try:
        summary = a.run(steps=["index"], trigger="manual", langs=s.language_list, vectors=vectors, rebuild=rebuild)
    finally:
        a.close()
    typer.echo(json.dumps(summary, indent=2, default=str))


@app.command()
def migrate() -> None:
    """Create or update the database schema. Prints 'applied …' only when something changed."""
    from bag_corpus.infrastructure import postgres

    s = _settings()
    with postgres.connect(s.database_url) as conn:
        applied = postgres.migrate(conn)
    typer.echo(f"applied {', '.join(applied)}" if applied else "schema up to date")


@app.command()
def status(
    out: Annotated[Path | None, typer.Option(help="Also write the JSON to this file")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead of a table")] = False,
) -> None:
    """What the corpus holds and how the last runs went."""
    s = _settings()
    a = _app(s)
    try:
        st = a.status()
    finally:
        a.close()
    if out:
        out.write_text(json.dumps(st, default=str, indent=2), encoding="utf-8")
    if as_json:
        typer.echo(json.dumps(st, default=str, indent=2))
        return
    t = st["totals"]
    typer.echo(f"status: {st['status']}   pages {t.get('pages')}  press releases {t.get('press_releases')}  "
               f"documents {t.get('documents')}  chunks {t.get('chunks')}  qdrant points {st['qdrant_points']}")
    for c in st["checks"]:
        typer.echo(f"  [{'ok' if c['ok'] else '!!'}] {c['name']}: {c['detail']}")
    for kind, r in sorted(st["last_runs"].items()):
        typer.echo(f"  {kind:<15} #{r['id']:<6} {r['status']:<10} {r['trigger']:<7} {r['started_at']:%Y-%m-%d %H:%M}")


@app.command()
def doctor() -> None:
    """Check that Postgres, Qdrant and the site answer. Exit 1 when one does not."""
    import httpx

    from bag_corpus.infrastructure import postgres

    s = _settings()
    results = []
    try:
        with postgres.connect(s.database_url) as conn:
            n = conn.execute("SELECT count(*) AS n FROM corpus.schema_migration").fetchone()["n"]
        results.append(("postgres", True, f"{n} migrations applied"))
    except Exception as exc:  # noqa: BLE001
        results.append(("postgres", False, str(exc)[:200]))
    if s.qdrant_url:
        try:
            r = httpx.get(f"{s.qdrant_url.rstrip('/')}/readyz", timeout=10,
                          headers={"api-key": s.qdrant_api_key} if s.qdrant_api_key else None)
            results.append(("qdrant", r.status_code == 200, f"HTTP {r.status_code}"))
        except Exception as exc:  # noqa: BLE001
            results.append(("qdrant", False, str(exc)[:200]))
    try:
        r = httpx.get(f"{s.base_url}/api/collector/lastPublish.json", timeout=20, headers={"User-Agent": s.user_agent})
        marker = r.json().get("lastPublish") if r.status_code == 200 else None
        results.append(("site", r.status_code == 200, f"HTTP {r.status_code}, lastPublish {marker}"))
    except Exception as exc:  # noqa: BLE001
        results.append(("site", False, str(exc)[:200]))
    for name, ok, detail in results:
        typer.echo(f"[{'ok' if ok else 'FAIL'}] {name}: {detail}")
    if not all(ok for _, ok, _ in results):
        raise typer.Exit(1)


@app.command()
def search(
    query: str,
    lang: Annotated[str | None, typer.Option(help="Only this language")] = None,
    mode: Annotated[str, typer.Option(help="fts (Postgres full text) | exact (substring) | vector (Qdrant)")] = "fts",
    limit: int = 8,
) -> None:
    """Query the corpus the way a RAG retriever would."""
    s = _settings()
    a = _app(s)
    try:
        if mode == "vector":
            embedder, vectors = a.vector_adapters()
            if not vectors:
                raise typer.BadParameter("BAGCORPUS_QDRANT_URL is not set")
            hits = vectors.search(embedder.embed_query(query), limit=limit, lang=lang)
            rows = [{"score": round(h["score"], 3), "title": h["title"], "url": h["url"],
                     "section": " > ".join(h.get("heading_path") or []), "text": h["text"][:300]} for h in hits]
        else:
            from bag_corpus.infrastructure import queries

            rows = [{"rank": round(float(r["rank"]), 3), "title": r["title"], "url": r["url"],
                     "section": " > ".join(r["heading_path"] or []), "text": r["text"][:300]}
                    for r in queries.search(a.conn, query, lang=lang, exact=mode == "exact", limit=limit)]
    finally:
        a.close()
    typer.echo(json.dumps(rows, indent=2, ensure_ascii=False))


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 4300,
) -> None:
    """The dashboard: runs, freshness, request rate, changes, versions, search."""
    import uvicorn

    from bag_corpus.interfaces.web.app import create_app

    s = _settings()
    uvicorn.run(create_app(s), host=host, port=port, log_level="warning", access_log=False)


def main() -> None:  # pragma: no cover
    sys.exit(app())
