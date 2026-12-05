"""devdash serve | demo-data <dir> | demo-append <dir>"""

from __future__ import annotations

import argparse
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="devdash", description="Read-only developer dashboard of the voicebot.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="run the backend (DEVDASH_PORT, default 8070)")
    serve.add_argument("--port", type=int)
    serve.add_argument("--host")
    demo = sub.add_parser("demo-data", help="write a small fake repo (traces, eval runs, logs, plan) to <dir>")
    demo.add_argument("dir", type=Path)
    app = sub.add_parser("demo-append", help="append one fresh trace to <dir>/orchestrator/traces (live test)")
    app.add_argument("dir", type=Path)
    app.add_argument("--trace-id", default="live-0001")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn

        from .app import create_app
        from .settings import Settings

        settings = Settings()
        uvicorn.run(create_app(settings), host=args.host or settings.host, port=args.port or settings.port,
                    log_level="warning")
    elif args.cmd == "demo-data":
        from .demo import write_repo

        out = write_repo(args.dir)
        print(f"demo repo written to {out['root']}")
    elif args.cmd == "demo-append":
        from .demo import append_live_trace

        rec = append_live_trace(args.dir / "orchestrator" / "traces", args.trace_id)
        print(rec["trace_id"])


if __name__ == "__main__":
    main()
