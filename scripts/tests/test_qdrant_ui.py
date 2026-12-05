"""Offline tests of scripts/qdrant_ui.py (the Qdrant dashboard proxy that adds the API key).

    python3 -m unittest discover -s scripts/tests
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import dev  # noqa: E402
import qdrant_ui  # noqa: E402

KEY = "test-key-not-a-secret"


class FakeQdrant(BaseHTTPRequestHandler):
    """Echoes what it got; 401 without the right key, like Qdrant."""

    def _answer(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        ok = self.headers.get("api-key") == KEY
        data = json.dumps({"path": self.path, "method": self.command, "body": body.decode(),
                           "keys": self.headers.get_all("api-key")}).encode()
        self.send_response(200 if ok else 401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_DELETE = _answer

    def log_message(self, *args) -> None:
        pass


def serve(handler) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class ProxyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.upstream, _ = serve(FakeQdrant)
        self.addCleanup(self.upstream.shutdown)

    def proxy(self, key: str) -> str:
        server, url = serve(qdrant_ui.make_handler(self.upstream_url, key))
        self.addCleanup(server.shutdown)
        return url

    @property
    def upstream_url(self) -> str:
        return f"http://127.0.0.1:{self.upstream.server_address[1]}"

    def test_adds_the_key_and_forwards_path_method_and_body(self) -> None:
        url = self.proxy(KEY)
        req = urllib.request.Request(url + "/collections/x/points/scroll?limit=2", data=b'{"a":1}', method="POST",
                                     headers={"Content-Type": "application/json", "api-key": "wrong"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            got = json.load(resp)
        self.assertEqual(got, {"path": "/collections/x/points/scroll?limit=2", "method": "POST",
                               "body": '{"a":1}', "keys": [KEY]})  # the browser's own key is replaced

    def test_passes_qdrant_errors_on(self) -> None:
        url = self.proxy("wrong")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(url + "/collections", timeout=5)
        self.assertEqual(ctx.exception.code, 401)

    def test_unreachable_upstream_is_502(self) -> None:
        server, url = serve(qdrant_ui.make_handler("http://127.0.0.1:9", KEY))
        self.addCleanup(server.shutdown)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(url + "/healthz", timeout=5)
        self.assertEqual(ctx.exception.code, 502)
        self.assertNotIn(KEY, ctx.exception.read().decode())


class SettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        env = {k: v for k, v in os.environ.items() if k not in {"QDRANT_UI_API_KEY", "BAGCORPUS_QDRANT_API_KEY",
                                                                "QDRANT_UI_URL"}}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = Path(tempfile.mkdtemp())
        self.proc = next(p for p in dev.parse_procfile((ROOT / "Procfile").read_text()) if p.name == "qdrant_ui")

    def test_key_from_the_server_env_file_and_default_url(self) -> None:
        (self.root / "scrapping-pipeline").mkdir()
        (self.root / "scrapping-pipeline" / ".env.server").write_text(f"BAGCORPUS_QDRANT_API_KEY={KEY}\n")
        self.assertEqual(qdrant_ui.api_key(self.root), KEY)
        self.assertEqual(qdrant_ui.upstream_url(), "https://qdrant.ionloft.com")
        self.assertIsNone(dev.skip_reason(self.proc, self.root))

    def test_environment_wins(self) -> None:
        with mock.patch.dict(os.environ, {"QDRANT_UI_API_KEY": "env", "QDRANT_UI_URL": "http://q:6333"}):
            self.assertEqual(qdrant_ui.api_key(self.root), "env")
            self.assertEqual(qdrant_ui.upstream_url(), "http://q:6333")

    def test_no_key_skips_the_process_without_a_value(self) -> None:
        reason = dev.skip_reason(self.proc, self.root)
        self.assertIsNotNone(reason)
        self.assertIn("BAGCORPUS_QDRANT_API_KEY", reason)


if __name__ == "__main__":
    unittest.main()
