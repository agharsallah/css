#!/usr/bin/env python3
"""The hosted Qdrant's web UI with the API key already filled: a local proxy that adds the `api-key` header.

    python3 scripts/qdrant_ui.py              # http://127.0.0.1:8095/dashboard
    python3 scripts/qdrant_ui.py --port 9000

Why a proxy: Qdrant's dashboard takes its key only from the key dialog (stored in the browser's localStorage for
the Qdrant origin); no URL parameter can carry it. Here every request to 127.0.0.1:<port> goes to the Qdrant at
QDRANT_UI_URL with the key added, so the dashboard opens ready, the key never appears in a URL or the browser
history, and nothing is typed. It listens on 127.0.0.1 only; whoever can reach that port has the key's rights.

Settings (environment first, then the file named):
- QDRANT_UI_URL      the Qdrant to show (default https://qdrant.ionloft.com: the corpus server's Qdrant)
- QDRANT_UI_API_KEY  its key; else BAGCORPUS_QDRANT_API_KEY from scrapping-pipeline/.env.server (the server's)

Standard library only, like the other root scripts.
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev  # noqa: E402

DEFAULT_URL = "https://qdrant.ionloft.com"
DEFAULT_PORT = 8095
TIMEOUT_S = 300
# Hop-by-hop headers (RFC 9110 7.6.1) and those the proxy sets itself.
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
       "transfer-encoding", "upgrade", "host", "content-length", "api-key"}


def upstream_url() -> str:
    return dev.setting("QDRANT_UI_URL") or DEFAULT_URL


def api_key(root: Path | None = None) -> str:
    """The key (never printed): QDRANT_UI_API_KEY, else the corpus server's key in scrapping-pipeline/.env.server."""
    root = root or dev.ROOT
    return dev.setting("QDRANT_UI_API_KEY") or dev.setting(
        "BAGCORPUS_QDRANT_API_KEY", root / "scrapping-pipeline" / ".env.server")


def make_handler(upstream: str, key: str) -> type[BaseHTTPRequestHandler]:
    base = upstream.rstrip("/")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _forward(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            headers["api-key"] = key
            request = urllib.request.Request(base + self.path, data=body, headers=headers, method=self.command)
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_S) as resp:
                    self._reply(resp.status, resp.headers.items(), resp.read())
            except urllib.error.HTTPError as exc:  # Qdrant's own 4xx/5xx: pass it on as it is
                self._reply(exc.code, exc.headers.items(), exc.read())
            except (urllib.error.URLError, OSError) as exc:
                msg = f"qdrant-ui: {base} did not answer ({exc.__class__.__name__})\n".encode()
                self._reply(502, [("Content-Type", "text/plain; charset=utf-8")], msg)

        def _reply(self, status: int, headers, data: bytes) -> None:
            self.send_response(status)
            for k, v in headers:
                if k.lower() not in HOP:
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _forward

        def log_message(self, fmt: str, *args) -> None:  # one short line per request, no headers (the key)
            sys.stderr.write(f"qdrant-ui: {self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}\n")

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    key, upstream = api_key(), upstream_url()
    if not key:
        print("qdrant-ui: no QDRANT_UI_API_KEY (environment) or BAGCORPUS_QDRANT_API_KEY in "
              "scrapping-pipeline/.env.server", file=sys.stderr)
        return 1
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(upstream, key))
    print(f"qdrant-ui: http://127.0.0.1:{args.port}/dashboard -> {upstream} (api-key added)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
