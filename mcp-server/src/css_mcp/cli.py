"""`css-mcp` (stdio, for Claude Desktop / Claude Code), `css-mcp http` (Streamable HTTP on :8090/mcp, GET /health),
`css-mcp verify` (live citation check against the corpus)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from css_mcp.server import build_server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="css-mcp", description=__doc__)
    parser.add_argument("transport", nargs="?", choices=["stdio", "http", "verify"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--case", action="append", help="verify: only these case ids (repeatable)")
    parser.add_argument("--no-http", action="store_true", help="verify: do not open the source links")
    parser.add_argument("--orchestrator", help="verify: orchestrator URL (default ORCHESTRATOR_URL or :8060)")
    args = parser.parse_args(argv)
    if args.transport == "verify":
        from css_mcp.verify import verify

        logging.basicConfig(level=logging.WARNING)
        sys.exit(asyncio.run(verify(args.case, not args.no_http, args.orchestrator)))
    # stdout is the JSON-RPC channel on stdio: logs go to stderr only.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    server = build_server()
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port, streamable_http_path="/mcp")


if __name__ == "__main__":
    main()
