"""The dashboard (private, through the SSH tunnel): what was collected, how often, how politely, what changed.

Read-only: it connects with BAGCORPUS_READ_DATABASE_URL when set.
"""

from __future__ import annotations

import difflib
import json
import re
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import psycopg
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from bag_corpus import __version__
from bag_corpus.application.retrieval import rrf_fuse
from bag_corpus.config import Settings
from bag_corpus.domain.model import SITES, site_of
from bag_corpus.infrastructure import postgres, queries
from bag_corpus.interfaces.web import control, exports

TEMPLATES = Path(__file__).parent / "templates"


def _site_of_url(url: str | None) -> str:
    return "css.ch" if urlsplit(url or "").hostname in ("www.css.ch", "css.ch") else "bag.admin.ch"


def _ago(value: datetime | None) -> str:
    if not value:
        return "never"
    seconds = (datetime.now(UTC) - value).total_seconds()
    for unit, size in (("d", 86400), ("h", 3600), ("min", 60)):
        if seconds >= size:
            return f"{int(seconds // size)} {unit} ago"
    return "just now"


def _bytes(n: int | None) -> str:
    n = n or 0
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def _highlight(text: str | None, limit: int = 450) -> Markup:
    """Escape the passage, then turn the full-text markers «…» into <mark>."""
    text = text or ""
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + " …"
    return Markup(str(escape(text)).replace("«", "<mark>").replace("»", "</mark>"))  # noqa: S704 - escaped above


def _duration(seconds: int | None) -> str:
    if seconds is None:
        return ""
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s" if m else f"{s}s"


PAGE_SIZE = 50
EXPORT_MAX_ITEMS = 10_000      # items in one whole-items download (built in memory)
EXPORT_SEMANTIC_HITS = 100    # passages the meaning search adds to a topic download (their pages, whole)
KEYWORD_MAX = 10_000          # keyword passages one search ranks (all of them, short of a very common word)
SEMANTIC_MAX = 300            # passages the meaning search returns: every chunk is similar to some degree
SEARCH_CACHE_SECONDS = 300    # a search's ranked results, kept while someone pages through them


class SemanticSearch:
    """The embedding model and Qdrant, loaded once in the background (the model takes ~2 GB and ~15 s)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.embedder = self.index = None
        self.error: str | None = None
        self.ready = threading.Event()
        self._lock = threading.Lock()

    def warm(self) -> None:
        threading.Thread(target=self.load, daemon=True).start()

    def load(self) -> None:
        with self._lock:
            if self.ready.is_set():
                return
            s = self.settings
            try:
                from bag_corpus.infrastructure.vectors import FastEmbedder, QdrantIndex

                self.embedder = FastEmbedder(s.embed_model, cache_dir=s.embed_cache_dir, batch_size=4, threads=2)
                self.index = QdrantIndex(s.qdrant_url, api_key=s.qdrant_api_key, collection=s.qdrant_collection)
                self.error = None
            except Exception as exc:  # noqa: BLE001 - shown on the search page
                self.error = f"{type(exc).__name__}: {exc}"[:300]
            self.ready.set()

    def search(self, q: str, *, lang: str | None, kind: str | None, limit: int,
               site: str | None = None) -> tuple[list[dict], float]:
        if not self.ready.wait(timeout=1):
            raise RuntimeError("the embedding model is still loading (a minute after a restart; the first time it "
                               "downloads ~2 GB) - keyword results only for now")
        if self.error or not self.embedder:
            raise RuntimeError(self.error or "semantic search is not configured")
        started = time.perf_counter()
        vector = self.embedder.embed_query(q)
        try:
            hits = self.index.search(vector, limit=limit, lang=lang, kind=kind, site=site)
        except Exception as exc:
            if "Not found" in str(exc) or "doesn't exist" in str(exc):
                raise RuntimeError("no vectors yet: run 'chunk & embed' first") from exc
            raise
        return hits, time.perf_counter() - started


def _filters(request: Request, *names: str) -> dict:
    return {n: (request.query_params.get(n) or "").strip() or None for n in names}


def _pager(request: Request, total: int) -> dict:
    """Current page, and a link builder that keeps every filter."""
    try:
        current = max(1, int(request.query_params.get("page") or 1))
    except ValueError:
        current = 1
    pages = max(1, -(-total // PAGE_SIZE))
    params = {k: v for k, v in request.query_params.items() if k != "page" and v}

    def link(n: int) -> str:
        return "?" + urlencode({**params, "page": n})
    return {"current": min(current, pages), "pages": pages, "total": total, "link": link,
            "offset": (min(current, pages) - 1) * PAGE_SIZE, "size": PAGE_SIZE}


def _live(run: dict) -> dict:
    """Progress of a running step from its live stats: share done, speed and time left."""
    stats = run.get("stats") or {}
    p = stats.get("progress") or {}
    done, total, seconds = p.get("done") or 0, p.get("total"), max(run.get("seconds") or 1, 1)
    if not p:                                    # a run without live progress: its requests so far
        done = run.get("requests") or 0
    run["phase"] = p.get("phase") or (f"{run['kind']} (requests so far)" if done else run["kind"])
    run["done"], run["total"] = done, total
    run["pct"] = round(100 * done / total, 1) if total else None
    run["per_min"] = round(done / seconds * 60, 1)
    run["eta"] = int((total - done) / (done / seconds)) if total and done else None
    run["counts"] = {k: v for k, v in stats.items() if k != "progress" and isinstance(v, int) and v}
    return run


def create_app(settings: Settings) -> Starlette:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape())
    env.filters.update(site=_site_of_url, ago=_ago, bytes=_bytes, duration=_duration, highlight=_highlight,
                       tojson_pretty=lambda v: json.dumps(v, indent=2, default=str, ensure_ascii=False))
    env.globals.update(version=__version__, settings=settings)

    def conn() -> psycopg.Connection:
        return postgres.connect(settings.dashboard_database_url)

    semantic = SemanticSearch(settings)
    if settings.qdrant_url and settings.embed_model:
        semantic.warm()

    def page(name: str, **ctx) -> HTMLResponse:
        return HTMLResponse(env.get_template(name).render(**ctx))

    async def health(_: Request) -> JSONResponse:
        try:
            with conn() as c:
                c.execute("SELECT 1 FROM corpus.schema_migration LIMIT 1")
            return JSONResponse({"ok": True})
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(exc)[:200]}, status_code=503)

    async def overview(_: Request) -> HTMLResponse:
        with conn() as c:
            runs = queries.recent_runs(c, 40)
            for r in runs:
                if r["kind"] != "pipeline" and r["requests"]:
                    r["rate"] = queries.request_rate(c, r["id"])
            last = {r["kind"]: r for r in queries.last_runs_by_kind(c)}
            jobs = [control.state(j) for j in settings.control_job_list]
            running = [_live(r) for r in runs if r["status"] == "running" and r["kind"] != "pipeline"]
            manual = control.manual_runs() if jobs else []
            return page("overview.html", nav="overview", totals=queries.totals(c), langs=queries.by_language(c),
                        coverage=queries.coverage(c), activity=queries.activity(c, 30),
                        runs=runs, last=last, days=queries.run_frequency(c, 14), jobs=jobs, manual=manual,
                        running=running, flash=_.query_params.get("msg"))

    def cross_site(request: Request) -> bool:
        """Browsers say where a form was posted from (Sec-Fetch-Site); Origin is the fallback."""
        fetch_site = request.headers.get("sec-fetch-site")
        if fetch_site:
            return fetch_site not in ("same-origin", "none")
        origin = request.headers.get("origin")
        host = request.headers.get("host")
        return bool(origin) and origin != "null" and origin.split("://", 1)[-1] != host

    async def control_run(request: Request) -> PlainTextResponse | RedirectResponse:
        if cross_site(request) or not settings.control_job_list:
            return PlainTextResponse("refused", status_code=403)
        form = await request.form()
        if form.get("stop"):
            ok, detail = control.stop_unit(str(form["stop"]))
            what = "stop"
        else:
            steps = [str(s) for s in form.getlist("step")]
            ok, detail = control.start_steps(steps)
            what = "run " + ", ".join(steps)
        msg = f"{what}: {'requested' if ok else 'failed'}" + (f" ({detail[:200]})" if detail and not ok else "")
        return RedirectResponse(f"/?msg={msg}", status_code=303)

    async def control_job(request: Request) -> PlainTextResponse | RedirectResponse:
        job, action = request.path_params["job"], request.path_params["action"]
        if cross_site(request):
            return PlainTextResponse("cross-site request refused", status_code=403)
        if job not in settings.control_job_list:
            return PlainTextResponse("unknown job", status_code=404)
        ok, detail = control.act(job, action)
        msg = f"{job}: {action} {'requested' if ok else 'failed'}" + (f" ({detail[:200]})" if detail and not ok else "")
        return RedirectResponse(f"/?msg={msg}", status_code=303)

    async def run_detail(request: Request) -> HTMLResponse:
        run_id = int(request.path_params["run_id"])
        with conn() as c:
            run = c.execute("SELECT * FROM corpus.crawl_run WHERE id=%s", (run_id,)).fetchone()
            children = c.execute("SELECT * FROM corpus.crawl_run WHERE parent_run_id=%s ORDER BY id",
                                 (run_id,)).fetchall()
            rate = queries.request_rate(c, run_id)
            changes = c.execute(
                """SELECT v.version_no, v.change, v.title, v.lang, v.url, p.id AS page_id, p.source
                   FROM corpus.page_version v JOIN corpus.page p ON p.id = v.page_id WHERE v.run_id = %s
                   ORDER BY v.id DESC LIMIT 200""", (run_id,)).fetchall()
            purposes = c.execute(
                """SELECT purpose, outcome, count(*) AS n, round(avg(elapsed_ms))::int AS avg_ms
                   FROM corpus.fetch_log WHERE run_id=%s GROUP BY 1, 2 ORDER BY 3 DESC""", (run_id,)).fetchall()
        return page("run.html", nav="overview", run=run, children=children, rate=rate, changes=changes,
                    purposes=purposes)

    async def changes(request: Request) -> HTMLResponse:
        kind = request.query_params.get("change") or None
        with conn() as c:
            return page("changes.html", nav="changes", rows=queries.recent_changes(c, 200, kind), kind=kind)

    async def page_history(request: Request) -> HTMLResponse:
        page_id = int(request.path_params["page_id"])
        with conn() as c:
            p, versions = queries.page_history(c, page_id)
        diffs = []
        for newer, older in zip(versions, versions[1:], strict=False):
            diff = difflib.unified_diff(older["markdown"].splitlines(), newer["markdown"].splitlines(),
                                        f"v{older['version_no']}", f"v{newer['version_no']}", lineterm="", n=2)
            diffs.append({"from": older["version_no"], "to": newer["version_no"], "lines": list(diff)[:400]})
        return page("page.html", nav="changes", p=p, versions=versions, diffs=diffs)

    async def documents(request: Request) -> HTMLResponse:
        f = _filters(request, "lang", "status", "mime", "q")
        with conn() as c:
            _, total = queries.documents(c, **f, limit=0)
            pg = _pager(request, total)
            rows, _ = queries.documents(c, **f, limit=pg["size"], offset=pg["offset"])
            return page("documents.html", nav="documents", rows=rows, f=f, pg=pg,
                        facets=queries.document_facets(c), stats=queries.document_stats(c),
                        extraction=queries.extraction_summary(c), skips=queries.skip_summary(c))

    async def browse(request: Request) -> HTMLResponse:
        f = _filters(request, "kind", "lang", "q", "state", "since", "sort")
        kind = f["kind"] if f["kind"] in ("page", "press_release", "css_page", "document") else "page"
        state = f["state"] if f["state"] in ("live", "removed", "all") else "live"
        since = int(f["since"]) if (f["since"] or "").isdigit() else None
        args = {"kind": kind, "lang": f["lang"], "q": f["q"], "state": state, "since_days": since,
                "sort": f["sort"] or "changed"}
        with conn() as c:
            _, total = queries.browse(c, **args, limit=0)
            pg = _pager(request, total)
            rows, _ = queries.browse(c, **args, limit=pg["size"], offset=pg["offset"])
        export_qs = urlencode({k: v for k, v in (("scope", "browse"), ("kind", kind), ("lang", f["lang"]),
                                                 ("q", f["q"]), ("state", state), ("since", since)) if v})
        return page("browse.html", nav="browse", rows=rows, f={**f, "kind": kind, "state": state}, pg=pg,
                    langs=settings.language_list, export_qs=export_qs)

    async def runs_page(request: Request) -> HTMLResponse:
        f = _filters(request, "kind", "status", "trigger")
        with conn() as c:
            _, total = queries.runs(c, **f, limit=0)
            pg = _pager(request, total)
            rows, _ = queries.runs(c, **f, limit=pg["size"], offset=pg["offset"])
            return page("runs.html", nav="runs", rows=rows, f=f, pg=pg, facets=queries.run_facets(c))

    async def errors(_: Request) -> HTMLResponse:
        with conn() as c:
            return page("errors.html", nav="errors", rows=queries.recent_errors(c, 100))

    cache: dict[tuple, tuple[float, dict]] = {}

    async def ranked(q: str, *, lang: str | None, kind: str | None, mode: str, site: str | None = None) -> dict:
        """Every result of a search, best first, without the keyword passages' text (``with_text`` adds it to the
        rows shown). Kept a few minutes, so turning pages neither searches nor embeds the query again."""
        key = (q, lang, kind, mode, site)
        hit = cache.get(key)
        if hit and time.monotonic() - hit[0] < SEARCH_CACHE_SECONDS:
            return hit[1]
        notes, timing = [], {}
        keyword: list[dict] = []
        matching = None
        if mode in ("hybrid", "keyword", "exact"):
            started = time.perf_counter()

            def keyword_search() -> tuple[list[dict], int]:
                with conn() as c:
                    hits = queries.search_hits(c, q, lang=lang, kind=kind, site=site, exact=mode == "exact",
                                               limit=KEYWORD_MAX)
                    n = queries.export_items(c, q=q, match="exact" if mode == "exact" else "keyword",
                                             kind=kind, lang=lang, site=site, count_only=True)
                return hits, n

            keyword, matching = await run_in_threadpool(keyword_search)
            timing["keyword"] = time.perf_counter() - started
            if len(keyword) >= KEYWORD_MAX:
                notes.append(f"Keyword search stops at the best {KEYWORD_MAX:,} passages; narrow the query or "
                             "filter by language or type to see the rest.")
        vector: list[dict] = []
        if mode in ("hybrid", "semantic"):
            try:
                vector, timing["semantic"] = await run_in_threadpool(
                    semantic.search, q, lang=lang, kind=kind, site=site, limit=SEMANTIC_MAX)
            except Exception as exc:  # noqa: BLE001 - the page says why and keeps the keyword results
                notes.append(f"Semantic search unavailable: {exc}")
        if mode == "hybrid":
            rows = rrf_fuse(keyword, vector, limit=len(keyword) + len(vector))
        elif mode == "semantic":
            rows = [{**h, "semantic_rank": i, "semantic_score": h.get("score")} for i, h in enumerate(vector, 1)]
        else:
            rows = [{**h, "keyword_rank": i} for i, h in enumerate(keyword, 1)]
        timing["found"] = {"keyword": len(keyword), "semantic": len(vector)}
        for r in rows:                              # the site a citation names
            r["site"] = site_of(r.get("owner_key") or "")
        result = {"rows": rows, "notes": notes, "timing": timing, "matching": matching}
        if not any(n.startswith("Semantic search unavailable") for n in notes):   # retried once the model loads
            if len(cache) >= 32:
                cache.pop(min(cache, key=lambda k: cache[k][0]))
            cache[key] = (time.monotonic(), result)
        return result

    def with_text(rows: list[dict], q: str, mode: str, *, full: bool = False) -> list[dict]:
        """Copies of ``rows`` with their passage: the keyword highlight for what keyword search found (or the
        whole chunk when ``full``), the indexed chunk for what only the meaning search found."""
        rows = [dict(r) for r in rows]
        need = [r for r in rows if r.get("keyword_rank")]
        texts: dict[str, str] = {}
        if need:
            with conn() as c:
                for i in range(0, len(need), 1000):
                    texts.update(queries.passages(c, q, need[i:i + 1000], exact=mode == "exact", full=full))
        for r in rows:
            if r["id"] in texts:
                r["text"] = texts[r["id"]]
        if mode == "exact" and not full:        # mark the matches like the full-text highlights
            pattern = re.compile(re.escape(q), re.IGNORECASE)
            for r in rows:
                r["text"] = pattern.sub(lambda m: f"«{m.group(0)}»", r.get("text") or "")
        return rows

    def search_filters(request: Request) -> tuple[str, str | None, str | None, str, str | None]:
        f = _filters(request, "q", "lang", "kind", "mode", "site")
        mode = f["mode"] if f["mode"] in ("hybrid", "semantic", "keyword", "exact") else "hybrid"
        kind = f["kind"] if f["kind"] in ("page", "press_release", "css_page", "document") else None
        site = f["site"] if f["site"] in SITES else None
        return f["q"] or "", f["lang"], kind, mode, site

    async def search(request: Request) -> HTMLResponse:
        q, lang, kind, mode, site = search_filters(request)
        rows, notes, timing, matching, pg = [], [], {}, None, None
        if q:
            result = await ranked(q, lang=lang, kind=kind, mode=mode, site=site)
            notes, timing, matching = result["notes"], result["timing"], result["matching"]
            pg = _pager(request, len(result["rows"]))
            shown = result["rows"][pg["offset"]:pg["offset"] + pg["size"]]
            rows = await run_in_threadpool(with_text, shown, q, mode)
        export_qs = urlencode({k: v for k, v in (("q", q), ("mode", mode), ("lang", lang), ("kind", kind),
                                                 ("site", site)) if v})
        return page("search.html", nav="search", q=q, lang=lang, kind=kind, site=site, mode=mode, rows=rows,
                    notes=notes,
                    timing=timing, model=settings.embed_model, semantic_ready=semantic.ready.is_set(),
                    semantic_error=semantic.error, matching=matching, export_qs=export_qs, pg=pg,
                    semantic_max=SEMANTIC_MAX)

    def download(body: bytes, name: str, media_type: str) -> Response:
        return Response(body, media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    async def export_results(request: Request) -> Response:
        """Every result of a search, ranked as on the search page, each with its whole passage."""
        q, lang, kind, mode, site = search_filters(request)
        if not q:
            return PlainTextResponse("a query (q) is needed", status_code=400)
        result = await ranked(q, lang=lang, kind=kind, mode=mode, site=site)
        rows = await run_in_threadpool(with_text, result["rows"], q, mode, full=True)
        if request.query_params.get("format") == "json":
            body = exports.results_json(rows, q=q, mode=mode, lang=lang, kind=kind, site=site)
            return download(body, exports.filename("results", q, "json"), "application/json")
        return download(exports.results_csv(rows), exports.filename("results", q, "csv"), "text/csv; charset=utf-8")

    async def export_items(request: Request) -> Response:
        """Whole pages, press releases and documents: those a search matches (``scope=search``), or those the
        browse filters keep (``scope=browse``)."""
        fmt = request.query_params.get("format") or "zip"
        if fmt not in ("zip", "jsonl", "csv"):
            return PlainTextResponse("format: zip, jsonl or csv", status_code=400)
        if request.query_params.get("scope") == "browse":
            f = _filters(request, "kind", "lang", "q", "state", "since")
            kind = f["kind"] if f["kind"] in ("page", "press_release", "css_page", "document") else "page"
            state = f["state"] if f["state"] in ("live", "removed", "all") else "live"
            args = {"q": f["q"], "match": "title", "kind": kind, "lang": f["lang"], "state": state,
                    "since_days": int(f["since"]) if (f["since"] or "").isdigit() else None}
            selection = {"type": kind, "title or URL contains": f["q"], "language": f["lang"], "state": state,
                         "changed in the last days": f["since"]}
            q = f["q"]
        else:
            q, lang, kind, mode, site = search_filters(request)
            if not q:
                return PlainTextResponse("a query (q) is needed", status_code=400)
            owners: list[str] = []
            if mode in ("hybrid", "semantic"):          # what the meaning search finds, keywords or not
                try:
                    hits, _ = await run_in_threadpool(semantic.search, q, lang=lang, kind=kind, site=site,
                                                      limit=EXPORT_SEMANTIC_HITS)
                    owners = sorted({h["owner_key"] for h in hits if h.get("owner_key")})
                except Exception:  # noqa: BLE001, S110 - keyword matches only, as on the search page
                    pass
            args = {"q": None if mode == "semantic" else q, "match": "exact" if mode == "exact" else "keyword",
                    "owner_keys": owners, "kind": kind, "lang": lang, "site": site}
            selection = {"query": q, "mode": mode, "language": lang, "type": kind, "site": site}

        def build() -> tuple[bytes, str, str]:
            rows: list[dict] = []
            if args.get("q") or args.get("owner_keys") or request.query_params.get("scope") == "browse":
                with conn() as c:             # (a semantic search that found nothing selects nothing, not all)
                    rows = queries.export_items(c, **args, limit=EXPORT_MAX_ITEMS)
            if fmt == "zip":
                return exports.items_zip(rows, settings, query=selection), "zip", "application/zip"
            if fmt == "jsonl":
                return exports.items_jsonl(rows, settings), "jsonl", "application/x-ndjson"
            return exports.items_csv(rows), "csv", "text/csv; charset=utf-8"

        body, ext, media_type = await run_in_threadpool(build)
        return download(body, exports.filename("items", q, ext), media_type)

    async def api_status(_: Request) -> JSONResponse:
        with conn() as c:
            body = {"totals": queries.totals(c), "by_language": queries.by_language(c),
                    "last_runs": queries.last_runs_by_kind(c)}
        return JSONResponse(json.loads(json.dumps(body, default=str)))

    return Starlette(routes=[
        Route("/", overview), Route("/health", health), Route("/runs/{run_id:int}", run_detail),
        Route("/changes", changes), Route("/pages/{page_id:int}", page_history),
        Route("/documents", documents), Route("/browse", browse), Route("/runs", runs_page),
        Route("/errors", errors), Route("/search", search), Route("/api/status", api_status),
        Route("/export/results", export_results), Route("/export/items", export_items),
        Route("/control/{job}/{action}", control_job, methods=["POST"]),
        Route("/control/run", control_run, methods=["POST"]),
    ])
