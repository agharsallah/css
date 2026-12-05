"""Offline tests of the new-laptop helpers: `make dev` skipping what cannot run, and `make doctor`.

    python3 -m unittest discover -s scripts/tests
"""

from __future__ import annotations

import io
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import dev  # noqa: E402
import doctor  # noqa: E402

KEYS = ("LLM_API_KEY", "LLM_BASE_URL", "ELEVENLABS_API_KEY", "TTS_ELEVENLABS_API_KEY", "KNOWLEDGE_API_URL",
        "KNOWLEDGE_API_KEY")
SECRET = "s3cr3t-value-never-printed"


def clean_env():
    """The tests' own environment: none of the real keys of the machine running them."""
    return mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k not in KEYS}, clear=True)


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Fake(BaseHTTPRequestHandler):
    """knowledge-api (/health, /v1/search with X-API-Key) and the Apertus gateway (/models with a Bearer key)."""

    key = SECRET

    def _json(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._json(200, {"status": "ok", "postgres": True, "qdrant": True})
        elif self.path == "/api/v1/models":
            ok = self.headers.get("Authorization") == f"Bearer {self.key}"
            self._json(200 if ok else 401, {"data": [{"id": "apertus-v1-5-8b"}]} if ok else {})
        else:
            self._json(404, {})

    def do_POST(self) -> None:  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.headers.get("X-API-Key") != self.key:
            self._json(401, {"title": "Unauthorized"})
        else:
            self._json(200, {"results": [{"id": "c1"}]})

    def log_message(self, *_args) -> None:
        pass


class SkipTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.knowledge = dev.Proc("knowledge", "true", "http://127.0.0.1:8030/health")
        self.speech = dev.Proc("speech_in", "true", "http://127.0.0.1:8001/health")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_knowledge_api_is_skipped_without_its_env_file(self) -> None:
        with clean_env():
            reason = dev.skip_reason(self.knowledge, self.root)
        self.assertIn("no knowledge-api/.env", reason)
        write(self.root, "knowledge-api/.env", "KNOWLEDGE_DATABASE_URL=x\n")
        with clean_env():
            self.assertIsNone(dev.skip_reason(self.knowledge, self.root))

    def test_knowledge_api_is_skipped_when_answer_engine_uses_another_one(self) -> None:
        write(self.root, "knowledge-api/.env", "KNOWLEDGE_DATABASE_URL=x\n")
        write(self.root, "answer-engine/.env", "KNOWLEDGE_API_URL=https://kb.example.org  # hosted\n"
                                               f"KNOWLEDGE_API_KEY={SECRET}\n")
        with clean_env():
            reason = dev.skip_reason(self.knowledge, self.root)
        self.assertIn("https://kb.example.org", reason)
        self.assertNotIn(SECRET, reason)
        write(self.root, "answer-engine/.env", "KNOWLEDGE_API_URL=http://localhost:8030\n")
        with clean_env():
            self.assertIsNone(dev.skip_reason(self.knowledge, self.root))

    def test_speech_in_needs_an_elevenlabs_key_from_one_of_its_files(self) -> None:
        write(self.root, "detection-transcription/.env", "ELEVENLABS_API_KEY=\nSTT_BACKEND=scribe-only\n")
        with clean_env():
            self.assertIn("ELEVENLABS_API_KEY", dev.skip_reason(self.speech, self.root))
        write(self.root, "tts-api/.env", f"ELEVENLABS_API_KEY='{SECRET}'\n")
        with clean_env():
            self.assertIsNone(dev.skip_reason(self.speech, self.root))
        self.assertIsNone(dev.skip_reason(dev.Proc("privacy", "true"), self.root))

    def test_a_skipped_process_is_not_started_and_says_why(self) -> None:
        log = io.StringIO()
        with clean_env(), mock.patch.object(dev, "ROOT", self.root), redirect_stdout(log):
            self.assertFalse(dev.start(dev.Proc("speech_in", "exit 1", "http://127.0.0.1:9/health"),
                                       dev.Log(10, color=False)))
        self.assertIn("not started: no ELEVENLABS_API_KEY", log.getvalue())

    def test_env_file_reading(self) -> None:
        write(self.root, "x.env", "# c\nexport A=1\nB = \"two words\" \nC=3 # note\nD=\nnot a line\n")
        self.assertEqual(dev.read_env_file(self.root / "x.env"), {"A": "1", "B": "two words", "C": "3", "D": ""})
        self.assertEqual(dev.read_env_file(self.root / "missing.env"), {})


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.free = free_port()  # the local knowledge-api's port in this Procfile (8030 may be in use here)
        write(self.root, "Procfile", f"#@ health http://127.0.0.1:{self.free}/health\nknowledge: true\n"
                                     f"#@ health {self.base}/health\nanswer: true\n")
        self.procs = dev.parse_procfile((self.root / "Procfile").read_text())

    def tearDown(self) -> None:
        self.server.shutdown()
        self.tmp.cleanup()

    def teammate(self, key: str = SECRET) -> None:
        write(self.root, "apertus-client/.env", f"LLM_API_KEY={key}\nLLM_BASE_URL={self.base}/api/v1\n")
        write(self.root, "tts-api/.env", f"ELEVENLABS_API_KEY={key}\n")
        write(self.root, "answer-engine/.env", f"KNOWLEDGE_API_URL={self.base}\nKNOWLEDGE_API_KEY={key}\n")

    def rows(self) -> dict[str, doctor.Row]:
        with clean_env():
            rows = doctor.check_keys(self.root, self.procs) + doctor.check_knowledge(self.root, self.procs, 5) \
                + doctor.check_apertus(self.root, 5) + doctor.check_ports(self.root, self.procs)
        return {r.check: r for r in rows}

    def test_a_ready_teammate_laptop_is_all_green_and_no_value_is_printed(self) -> None:
        self.teammate()
        rows = self.rows()
        self.assertTrue(all(r.status == doctor.OK for r in rows.values()), doctor.render(list(rows.values())))
        self.assertIn("1 result", rows["knowledge-api search"].detail)
        self.assertIn("1 model", rows["Apertus /models"].detail)
        self.assertIn("ours", rows[f"port {self.server.server_port} (answer)"].detail)
        self.assertIn("skip", rows[f"port {self.free} (knowledge)"].detail)  # hosted: no local knowledge-api
        self.assertNotIn(SECRET, doctor.render(list(rows.values())))

    def test_missing_and_wrong_keys_fail_with_a_fix(self) -> None:
        rows = self.rows()
        self.assertEqual(rows["key LLM_API_KEY"].status, doctor.FAIL)
        self.assertIn("apertus-client/.env", rows["key LLM_API_KEY"].fix)
        self.assertEqual(rows["key ELEVENLABS_API_KEY"].status, doctor.WARN)
        # answer-engine's default URL (:8030) is not this Procfile's local knowledge-api: it needs the hosted key
        self.assertEqual(rows["key KNOWLEDGE_API_KEY"].status, doctor.FAIL)
        write(self.root, "answer-engine/.env", f"KNOWLEDGE_API_URL=http://127.0.0.1:{self.free}\n")
        self.assertEqual(self.rows()["knowledge-api"].status, doctor.WARN)  # local, but no knowledge-api/.env
        self.teammate(key="wrong")
        Fake.key = SECRET
        rows = self.rows()
        self.assertEqual(rows["knowledge-api search"].status, doctor.FAIL)
        self.assertIn("401", rows["knowledge-api search"].detail)
        self.assertEqual(rows["Apertus /models"].status, doctor.FAIL)

    def test_unreachable_knowledge_api_fails(self) -> None:
        self.teammate()
        write(self.root, "answer-engine/.env", f"KNOWLEDGE_API_URL=http://127.0.0.1:9\nKNOWLEDGE_API_KEY={SECRET}\n")
        row = self.rows()["knowledge-api /health"]
        self.assertEqual(row.status, doctor.FAIL)
        self.assertTrue(row.fix)

    def test_a_port_taken_by_something_else_fails(self) -> None:
        other = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)  # listens, never answers a request
        try:
            write(self.root, "Procfile", f"#@ health http://127.0.0.1:{other.server_port}/health\nweb: true\n")
            self.procs = dev.parse_procfile((self.root / "Procfile").read_text())
            with clean_env():
                row = doctor.check_ports(self.root, self.procs)[0]
            self.assertEqual(row.status, doctor.FAIL)
            self.assertIn("lsof", row.fix)
        finally:
            other.server_close()

    def test_main_exit_code_and_table(self) -> None:
        out = io.StringIO()
        with clean_env(), mock.patch.object(doctor, "ROOT", self.root), redirect_stdout(out):
            code = doctor.main(["--procfile", str(self.root / "Procfile"), "--offline"])
        self.assertEqual(code, 1)  # no LLM key, no knowledge key
        self.assertIn("how to fix", out.getvalue())
        self.assertIn("failed", out.getvalue())


if __name__ == "__main__":
    unittest.main()
