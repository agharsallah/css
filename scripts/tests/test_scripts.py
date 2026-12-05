"""Offline tests of the root scripts (`make dev`, `make check`, `make health`). Standard library only:

    python3 -m unittest discover -s scripts/tests
"""

from __future__ import annotations

import io
import json
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import check  # noqa: E402
import dev  # noqa: E402
import health  # noqa: E402

PORTS = {"tts": 8000, "speech_in": 8001, "privacy": 8010, "guardrails": 8020, "knowledge": 8030, "answer": 8040,
         "sign": 8050, "orchestrator": 8060, "mcp": 8090, "web": 5180, "devdash": 8070, "devdash_web": 5190, "guard_eval": 8765,
         "sign_web": 5173, "qdrant_ui": 8095, "visual": 8045,
         "visual_web": 5185}


class _Health(BaseHTTPRequestHandler):
    status = 200
    body = b'{"status": "ok"}'

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *_args) -> None:
        pass


def serve(handler: type[BaseHTTPRequestHandler]) -> HTTPServer:
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Captured(dev.Log):
    def __init__(self) -> None:
        super().__init__(12, color=False)
        self.lines: list[tuple[str, str]] = []

    def line(self, proc, text: str) -> None:
        self.lines.append((proc.name if proc else "dev", text))

    def of(self, name: str) -> list[str]:
        return [t for n, t in self.lines if n == name]


class ProcfileTest(unittest.TestCase):
    def test_every_service_on_its_default_port_with_a_health_url(self) -> None:
        procs = dev.parse_procfile((ROOT / "Procfile").read_text(encoding="utf-8"))
        self.assertEqual({p.name for p in procs}, set(PORTS))
        for p in procs:
            self.assertIsNotNone(p.health, p.name)
            self.assertIn(f":{PORTS[p.name]}/", p.health, p.name)

    def test_speech_in_runs_scribe_only_and_reads_no_key_into_a_file(self) -> None:
        script = (ROOT / "scripts" / "speech-in.sh").read_text(encoding="utf-8")
        self.assertIn('STT_BACKEND="${STT_BACKEND:-scribe-only}"', script)
        self.assertNotIn(">", script.split("ELEVENLABS_API_KEY=$(")[1].split("export")[0])  # never written out

    def test_parse_reads_health_lines_and_refuses_garbage(self) -> None:
        procs = dev.parse_procfile("# c\n#@ health http://x:1/h\na: run a\nb: run b\n")
        self.assertEqual([(p.name, p.command, p.health) for p in procs],
                         [("a", "run a", "http://x:1/h"), ("b", "run b", None)])
        with self.assertRaises(ValueError):
            dev.parse_procfile("not a process line\n")


class DevRunnerTest(unittest.TestCase):
    def test_a_process_whose_health_answers_is_left_alone(self) -> None:
        server = serve(_Health)
        try:
            url = f"http://127.0.0.1:{server.server_port}/health"
            log = Captured()
            proc = dev.Proc("knowledge", "exit 1", url)
            self.assertFalse(dev.start(proc, log))
            self.assertIsNone(proc.popen)
            self.assertIn("already running", log.of("knowledge")[0])
        finally:
            server.shutdown()

    def test_one_process_exiting_does_not_stop_the_others_and_stop_ends_only_ours(self) -> None:
        log = Captured()
        procs = [dev.Proc("crash", "echo bye; exit 3"), dev.Proc("stays", "echo up; exec sleep 30")]
        stopping = threading.Event()
        result: list[int] = []
        runner = threading.Thread(target=lambda: result.append(dev.run(procs, log, stopping)))
        runner.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any("exited with code 3" in t for t in log.of("crash")):
            time.sleep(0.05)
        self.assertTrue(any("exited with code 3" in t for t in log.of("crash")), log.lines)
        self.assertIsNone(procs[1].popen.poll())  # still running
        self.assertIn("bye", log.of("crash"))
        stopping.set()
        runner.join(15)
        self.assertEqual(result, [0])
        self.assertIsNotNone(procs[1].popen.poll())  # stopped by us


class HealthTest(unittest.TestCase):
    def test_table_and_exit_code(self) -> None:
        report = {"status": "degraded", "services": {
            "privacy": {"status": "ok", "ms": 3, "detail": {}, "breaker": {"state": "closed", "failures": 0}},
            "tts": {"status": "down", "ms": 1, "detail": {}, "breaker": {"state": "open", "failures": 3,
                                                                          "retry_in_s": 12}}}}
        _Health.body = json.dumps(report).encode()
        server = serve(_Health)
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                code = health.main(["--url", f"http://127.0.0.1:{server.server_port}"])
            self.assertEqual(code, 0)
            text = out.getvalue()
            self.assertIn("orchestrator: degraded", text)
            self.assertIn("open (3 failures, retry in 12 s)", text)
        finally:
            server.shutdown()
        self.assertEqual(health.main(["--url", "http://127.0.0.1:9", "--timeout", "0.5"]), 1)


class CheckTest(unittest.TestCase):
    def test_every_module_has_a_job(self) -> None:
        names = {j.name for j in check.JOBS}
        for module in ("config", "tts-api", "privacy-filter", "guardrails", "guardrails-eval", "knowledge-api",
                       "answer-engine", "orchestrator", "sign-api", "speech-in", "evals", "web", "sign-frontend",
                       "scripts", "devdash", "devdash-web", "extra-generation", "extra-generation-web"):
            self.assertIn(module, names)
        for job in check.JOBS:
            self.assertTrue((ROOT / job.cwd).is_dir(), job.cwd)

    def test_a_failing_command_fails_the_job(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            ok = check.run_job(check.Job("ok", ".", ("true",)), Path(tmp))
            bad = check.run_job(check.Job("bad", ".", ("true", "false", "echo never")), Path(tmp))
            self.assertTrue(ok.ok)
            self.assertFalse(bad.ok)
            self.assertEqual(bad.failed_command, "false")
            self.assertNotIn("never", bad.log.read_text())


if __name__ == "__main__":
    unittest.main()
