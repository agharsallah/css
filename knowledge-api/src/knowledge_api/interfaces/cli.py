"""Command line: ``knowledge-api serve | search | eval``."""

from __future__ import annotations

import argparse
import logging
import sys

from ..settings import PROJECT_ROOT, get_settings


def _logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    s = get_settings()
    _logging(s.log_level)
    uvicorn.run("knowledge_api.interfaces.api:create_app", factory=True, host=args.host or s.host,
                port=args.port or s.port, reload=args.reload, log_level=s.log_level.lower(), access_log=False)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    from ..application.container import build
    from ..domain.models import SearchRequest

    s = get_settings()
    _logging("WARNING" if not args.verbose else "INFO")
    container = build(s, with_reranker=args.rerank, stats_in_background=False)
    try:
        req = SearchRequest(query=args.query, lang=args.lang, top_k=args.top_k, mode=args.mode,
                            max_chars=args.max_chars, sites=args.site or None,
                            insurance_focus=not args.no_focus, rerank=True if args.rerank else None)
        resp = container.search.search(req)
        resp.warnings += container.startup_warnings
    finally:
        container.close()
    if args.json:
        print(resp.model_dump_json(indent=2))
        return 0
    a = resp.analysis
    print(f"{len(resp.results)} results in {resp.took_ms} ms  (query lang {a.query_lang if a else '?'}, "
          f"concepts {', '.join(a.concepts) if a else ''})")
    for w in resp.warnings:
        print(f"  ! {w}")
    for i, r in enumerate(resp.results, 1):
        sig = r.signals
        print(f"\n{i}. [{r.score:.3f}] {r.publisher} {r.lang} {r.title}" + (f" > {r.section}" if r.section else ""))
        print(f"   {r.url_in_lang}")
        print(f"   sem#{sig.semantic_rank} kw#{sig.keyword_rank} exact={sig.exact} boost={sig.domain_boost}"
              f" id={r.id}")
        text = " ".join(r.text.split())
        print(f"   {text[:args.preview]}{'…' if len(text) > args.preview else ''}")
    return 0


def cmd_eval(rest: list[str]) -> int:
    """Runs ``eval/run_eval.py`` (kept next to its results, outside the package) with the remaining arguments."""
    import runpy

    script = PROJECT_ROOT / "eval" / "run_eval.py"
    if not script.exists():
        print(f"eval script not found: {script}", file=sys.stderr)
        return 2
    _logging("WARNING")
    module = runpy.run_path(str(script), run_name="knowledge_api_eval")
    return int(module["main"](rest) or 0)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="knowledge-api", description="Retrieval tool of the CSS voicebot.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("serve", help="run the HTTP API (default 127.0.0.1:8030)")
    sp.add_argument("--host")
    sp.add_argument("--port", type=int)
    sp.add_argument("--reload", action="store_true")
    sp.set_defaults(fn=cmd_serve)

    sp = sub.add_parser("search", help="one search from the terminal (no server needed)")
    sp.add_argument("query")
    sp.add_argument("--lang", choices=["de", "fr", "it", "en"])
    sp.add_argument("--top-k", type=int, default=5)
    sp.add_argument("--max-chars", type=int, default=6000)
    sp.add_argument("--mode", choices=["hybrid", "semantic", "keyword", "exact"], default="hybrid")
    sp.add_argument("--site", action="append", choices=["css.ch", "bag.admin.ch"])
    sp.add_argument("--no-focus", action="store_true", help="insurance_focus=false")
    sp.add_argument("--rerank", action="store_true", help="enable the cross-encoder for this query")
    sp.add_argument("--json", action="store_true", help="print the full API response")
    sp.add_argument("--preview", type=int, default=300)
    sp.add_argument("-v", "--verbose", action="store_true")
    sp.set_defaults(fn=cmd_search)

    sub.add_parser("eval", help="retrieval eval on ../Evals; `knowledge-api eval --help` for its options",
                   add_help=False)

    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "eval":  # everything after "eval" belongs to eval/run_eval.py
        return cmd_eval(argv[1:])
    args = p.parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())

