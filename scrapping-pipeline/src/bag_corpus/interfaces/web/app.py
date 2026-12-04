"""The dashboard (private, through the SSH tunnel): what was collected, how often, how politely, what changed.

Read-only: it connects with BAGCORPUS_READ_DATABASE_URL when set.
"""

from __future__ import annotations

import difflib
import json
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route

from bag_corpus import __version__
from bag_corpus.config import Settings
from bag_corpus.infrastructure import postgres, queries
from bag_corpus.interfaces.web import control

TEMPLATES = Path(__file__).parent / "templates"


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


def _duration(seconds: int | None) -> str:
    if seconds is None:
        return ""
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s" if m else f"{s}s"


def _live(run: dict) -> dict:
    """Progress of a running step from its live stats: share done, speed and time left."""
    stats = run.get("stats") or {}
    p = stats.get("progress") or {}
    done, total, seconds = p.get("done") or 0, p.get("total"), max(run.get("seconds") or 1, 1)
    run["phase"] = p.get("phase") or run["kind"]
    run["done"], run["total"] = done, total
    run["pct"] = round(100 * done / total, 1) if total else None
    run["per_min"] = round(done / seconds * 60, 1)
    run["eta"] = int((total - done) / (done / seconds)) if total and done else None
    run["counts"] = {k: v for k, v in stats.items() if k != "progress" and isinstance(v, int) and v}
    return run


def create_app(settings: Settings) -> Starlette:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape())
    env.filters.update(ago=_ago, bytes=_bytes, duration=_duration,
                       tojson_pretty=lambda v: json.dumps(v, indent=2, default=str, ensure_ascii=False))
    env.globals.update(version=__version__, settings=settings)

    def conn() -> psycopg.Connection:
        return postgres.connect(settings.dashboard_database_url)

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
                        runs=runs, last=last, days=queries.run_frequency(c, 14), jobs=jobs, manual=manual, running=running,
                        flash=_.query_params.get("msg"))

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

    async def documents(_: Request) -> HTMLResponse:
        with conn() as c:
            return page("documents.html", nav="documents", rows=queries.recent_documents(c, 60),
                        extraction=queries.extraction_summary(c), skips=queries.skip_summary(c),
                        totals=queries.totals(c))

    async def errors(_: Request) -> HTMLResponse:
        with conn() as c:
            return page("errors.html", nav="errors", rows=queries.recent_errors(c, 100))

    async def search(request: Request) -> HTMLResponse:
        q = (request.query_params.get("q") or "").strip()
        lang = request.query_params.get("lang") or None
        mode = request.query_params.get("mode") or "fts"
        rows = []
        if q:
            with conn() as c:
                rows = queries.search(c, q, lang=lang, exact=mode == "exact", limit=30)
        return page("search.html", nav="search", q=q, lang=lang, mode=mode, rows=rows)

    async def api_status(_: Request) -> JSONResponse:
        with conn() as c:
            body = {"totals": queries.totals(c), "by_language": queries.by_language(c),
                    "last_runs": queries.last_runs_by_kind(c)}
        return JSONResponse(json.loads(json.dumps(body, default=str)))

    return Starlette(routes=[
        Route("/", overview), Route("/health", health), Route("/runs/{run_id:int}", run_detail),
        Route("/changes", changes), Route("/pages/{page_id:int}", page_history),
        Route("/documents", documents),
        Route("/errors", errors), Route("/search", search), Route("/api/status", api_status),
        Route("/control/{job}/{action}", control_job, methods=["POST"]),
        Route("/control/run", control_run, methods=["POST"]),
    ])
